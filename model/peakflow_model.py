# -*- coding: utf-8 -*-
"""
任务 2.1 & 2.2：龙溪河洪峰流量孪生计算核心模型 (peakflow_model.py)
- 产流：SCS-CN 累计径流深差分法 (CN=70.01, ia_ratio=0.05)
- 汇流：纳什 3 级线性水库串联法 (严格水量守恒)
- 不确定性：CN 与滞时 K 双参数 ±10% 扰动 (3×3=9 组) 输出 [ci_lower, ci_upper]
- 输入校验：拦截越界 CN、负降雨、空降雨、None/NaN 及长度不匹配
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sqlite3
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Sequence, Tuple

MODEL_VERSION = "v1.0.0-scs-nash"


@dataclass(frozen=True)
class BasinConfig:
    river_id: str = "F4B00000000L"
    river_name: str = "龙溪河"
    area_km2: float = 3447.58      # 你亲手用 SAGA 提取的龙溪河面积
    cn: float = 70.01              # 你计算的龙溪河面积加权 SCS-CN
    lag_k_hours: float = 10.5      # 率定后的全流域单级滞时 K (小时)
    n_reservoirs: int = 3          # 纳什线性水库级数
    baseflow_m3s: float = 48.3     # 重庆水文但渡站实测基流 (m³/s)
    ia_ratio: float = 0.05         # 湿润亚热带流域初损比
    dt_hours: float = 1.0


@dataclass
class ForecastResult:
    river_id: str
    run_time: str
    peak_flow: float
    peak_time: str
    ci_lower: float
    ci_upper: float
    cn_used: float
    lag_k_hours: float
    n_reservoirs: int
    baseflow_m3s: float
    total_rain_mm: float
    total_runoff_mm: float
    flow_level: str
    scenario_name: str
    model_version: str
    timestamps: List[str]
    rainfall_mm: List[float]
    net_rain_mm: List[float]
    discharge_m3s: List[float]
    perturbation_summary: List[Dict[str, float]]

    def to_dict(self) -> Dict:
        return asdict(self)

    def hydrograph_records(self) -> List[Dict]:
        return [
            {"time": t, "rain_mm": round(r, 3), "net_rain_mm": round(nr, 4), "flow_m3s": round(q, 2)}
            for t, r, nr, q in zip(self.timestamps, self.rainfall_mm, self.net_rain_mm, self.discharge_m3s)
        ]


def classify_flow_level(peak_flow: float) -> str:
    if peak_flow < 500.0:
        return "常态低水 (<500 m³/s)"
    if peak_flow <= 2000.0:
        return "中常洪水 (500–2000 m³/s)"
    return "高危大洪水 (>2000 m³/s)"


class PeakFlowModel:
    def __init__(self, config: Optional[BasinConfig] = None):
        self.config = config or BasinConfig()
        self._validate_config(self.config)

    @staticmethod
    def _validate_config(cfg: BasinConfig) -> None:
        if not math.isfinite(cfg.area_km2) or cfg.area_km2 <= 0:
            raise ValueError(f"流域面积必须大于 0，收到：{cfg.area_km2}")
        if not math.isfinite(cfg.cn) or not (0.0 < cfg.cn <= 100.0):
            raise ValueError(f"SCS-CN 必须在 (0, 100] 范围内，收到：{cfg.cn}")
        if not math.isfinite(cfg.lag_k_hours) or cfg.lag_k_hours <= 0:
            raise ValueError(f"汇流滞时 K 必须大于 0，收到：{cfg.lag_k_hours}")
        if not isinstance(cfg.n_reservoirs, int) or not (1 <= cfg.n_reservoirs <= 20):
            raise ValueError(f"线性水库级数必须为 1–20 的整数，收到：{cfg.n_reservoirs}")
        if not math.isfinite(cfg.baseflow_m3s) or cfg.baseflow_m3s < 0:
            raise ValueError(f"基流不能为负数，收到：{cfg.baseflow_m3s}")

    @staticmethod
    def validate_rainfall(rainfall_mm: Sequence[float], timestamps: Optional[Sequence[str]] = None) -> Tuple[List[float], List[str]]:
        if rainfall_mm is None or len(rainfall_mm) == 0:
            raise ValueError("降雨序列 rainfall_mm 不能为空")
        cleaned = []
        for idx, val in enumerate(rainfall_mm):
            if val is None or isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"降雨序列第 {idx} 项存在空值或非数值：{val}")
            fv = float(val)
            if not math.isfinite(fv) or fv < 0.0:
                raise ValueError(f"降雨序列第 {idx} 项非法（必须为非负有限值）：{val}")
            cleaned.append(fv)

        if timestamps is not None:
            if len(timestamps) != len(cleaned):
                raise ValueError(f"时间戳长度 ({len(timestamps)}) 与降雨序列长度 ({len(cleaned)}) 不一致")
            ts_list = [str(t) for t in timestamps]
        else:
            start = dt.datetime.now().replace(minute=0, second=0, microsecond=0)
            ts_list = [(start + dt.timedelta(hours=i)).strftime("%Y-%m-%d %H:%M:%S") for i in range(len(cleaned))]
        return cleaned, ts_list

    @staticmethod
    def scs_cn_net_rain(rainfall_mm: Sequence[float], cn: float, ia_ratio: float = 0.05) -> List[float]:
        """SCS-CN 产流：逐时段计算净雨 (mm)。"""
        if cn >= 100.0:
            return [float(r) for r in rainfall_mm]
        s_max = 25400.0 / cn - 254.0
        ia = ia_ratio * s_max
        cum_p, prev_q = 0.0, 0.0
        net = []
        for r in rainfall_mm:
            cum_p += r
            cum_q = 0.0 if cum_p <= ia else ((cum_p - ia) ** 2) / (cum_p - ia + s_max)
            net.append(max(0.0, cum_q - prev_q))
            prev_q = cum_q
        return net

    @staticmethod
    def nash_routing(
        net_rain_mm: Sequence[float],
        area_km2: float,
        lag_k_hours: float,
        n_reservoirs: int = 3,
        dt_hours: float = 1.0,
        baseflow_m3s: float = 0.0,
    ) -> List[float]:
        """纳什 n 级线性水库汇流：严格水量守恒解析递推。"""
        conv = area_km2 / (3.6 * dt_hours)
        alpha = math.exp(-dt_hours / lag_k_hours)
        beta = 1.0 - alpha

        flow = [r * conv for r in net_rain_mm]
        for _ in range(n_reservoirs):
            nxt, prev_o = [], 0.0
            for inp in flow:
                o_t = prev_o * alpha + inp * beta
                nxt.append(o_t)
                prev_o = o_t
            flow = nxt
        return [baseflow_m3s + q for q in flow]

    def simulate_single(self, rainfall_mm: Sequence[float], cn: float, lag_k_hours: float, baseflow_m3s: float):
        net_rain = self.scs_cn_net_rain(rainfall_mm, cn=cn, ia_ratio=self.config.ia_ratio)
        discharge = self.nash_routing(
            net_rain, self.config.area_km2, lag_k_hours, self.config.n_reservoirs, self.config.dt_hours, baseflow_m3s
        )
        return net_rain, discharge

    def predict(
        self,
        rainfall_mm: Sequence[float],
        timestamps: Optional[Sequence[str]] = None,
        cn: Optional[float] = None,
        lag_k_hours: Optional[float] = None,
        baseflow_m3s: Optional[float] = None,
        scenario_name: str = "msn_72h_realtime",
        perturb_ratio: float = 0.10,
    ) -> ForecastResult:
        rain_clean, ts_list = self.validate_rainfall(rainfall_mm, timestamps)
        cn_use = self.config.cn if cn is None else float(cn)
        k_use = self.config.lag_k_hours if lag_k_hours is None else float(lag_k_hours)
        bf_use = self.config.baseflow_m3s if baseflow_m3s is None else float(baseflow_m3s)

        if not math.isfinite(cn_use) or not (0.0 < cn_use <= 100.0):
            raise ValueError(f"CN 值必须在 (0, 100] 范围内，收到：{cn_use}")
        if not math.isfinite(k_use) or k_use <= 0.0:
            raise ValueError(f"滞时 K 必须大于 0，收到：{k_use}")
        if not math.isfinite(bf_use) or bf_use < 0.0:
            raise ValueError(f"基流不能为负数，收到：{bf_use}")

        net_rain, discharge = self.simulate_single(rain_clean, cn_use, k_use, bf_use)
        peak_idx = max(range(len(discharge)), key=lambda i: discharge[i])
        peak_flow, peak_time = discharge[peak_idx], ts_list[peak_idx]

        # CN 与 K 双参数 ±10% 扰动（3×3 = 9 组）
        peaks, summary = [], []
        for cf in (1.0 - perturb_ratio, 1.0, 1.0 + perturb_ratio):
            cn_p = min(100.0, max(1.0, cn_use * cf))
            for kf in (1.0 - perturb_ratio, 1.0, 1.0 + perturb_ratio):
                k_p = max(0.5, k_use * kf)
                _, q_p = self.simulate_single(rain_clean, cn_p, k_p, bf_use)
                pk = max(q_p)
                peaks.append(pk)
                summary.append({"cn": round(cn_p, 2), "lag_k": round(k_p, 2), "peak_flow": round(pk, 2)})

        return ForecastResult(
            river_id=self.config.river_id,
            run_time=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            peak_flow=round(peak_flow, 2),
            peak_time=peak_time,
            ci_lower=round(min(min(peaks), peak_flow), 2),
            ci_upper=round(max(max(peaks), peak_flow), 2),
            cn_used=round(cn_use, 2),
            lag_k_hours=round(k_use, 2),
            n_reservoirs=self.config.n_reservoirs,
            baseflow_m3s=round(bf_use, 2),
            total_rain_mm=round(sum(rain_clean), 2),
            total_runoff_mm=round(sum(net_rain), 3),
            flow_level=classify_flow_level(peak_flow),
            scenario_name=scenario_name,
            model_version=MODEL_VERSION,
            timestamps=ts_list,
            rainfall_mm=[round(r, 3) for r in rain_clean],
            net_rain_mm=[round(nr, 4) for nr in net_rain],
            discharge_m3s=[round(q, 2) for q in discharge],
            perturbation_summary=summary,
        )


def load_basin_config_from_db(db_path: str, river_id: str = "F4B00000000L") -> BasinConfig:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT river_id, river_name, basin_area_km2, cn_value, baseflow_m3s FROM river_reaches WHERE river_id = ?",
        (river_id,),
    ).fetchone()
    conn.close()
    if row is None:
        raise KeyError(f"数据库中未找到河流编码：{river_id}")
    return BasinConfig(
        river_id=row["river_id"],
        river_name=row["river_name"],
        area_km2=float(row["basin_area_km2"]),
        cn=float(row["cn_value"]),
        baseflow_m3s=float(row["baseflow_m3s"]),
    )


def load_latest_msn_rainfall(db_path: str, river_id: str = "F4B00000000L", limit_hours: int = 72) -> Tuple[List[str], List[float]]:
    weights = {"CQ_LX_HL": 0.25, "CQ_LX_PSRH": 0.35, "CQ_LX_DD": 0.25, "LX_OUTLET": 0.15}
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT forecast_time, station_id, rain_mm FROM weather_forecasts WHERE river_id = ? ORDER BY forecast_time ASC",
        (river_id,),
    ).fetchall()
    conn.close()
    if not rows:
        raise ValueError(f"数据库中暂无河流 {river_id} 的 MSN 降雨预报")

    by_time: Dict[str, Tuple[float, float]] = {}
    for r in rows:
        t = r["forecast_time"]
        w = weights.get(r["station_id"], 0.25)
        wsum, wtot = by_time.get(t, (0.0, 0.0))
        by_time[t] = (wsum + float(r["rain_mm"]) * w, wtot + w)

    times = sorted(by_time.keys())[:limit_hours]
    rains = [round(by_time[t][0] / (by_time[t][1] or 1.0), 3) for t in times]
    return times, rains


def save_run_to_db(db_path: str, result: ForecastResult) -> int:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    cur = conn.execute(
        """
        INSERT INTO forecast_runs (
            river_id, run_time, peak_flow, peak_time, ci_lower, ci_upper,
            cn_used, lag_k_hours, total_rain_mm, scenario_name, model_version, hydrograph_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            result.river_id, result.run_time, result.peak_flow, result.peak_time,
            result.ci_lower, result.ci_upper, result.cn_used, result.lag_k_hours,
            result.total_rain_mm, result.scenario_name, result.model_version,
            json.dumps(result.hydrograph_records(), ensure_ascii=False),
        ),
    )
    run_id = int(cur.lastrowid)
    conn.commit()
    conn.close()
    return run_id
