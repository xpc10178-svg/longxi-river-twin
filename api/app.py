# -*- coding: utf-8 -*-
"""
阶段三：龙溪河洪峰流量数字孪生系统 · FastAPI 服务层 (api/app.py)
启动命令：uvicorn api.app:app --host 127.0.0.1 --port 8088 --reload
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import datetime as dt
import json
import os
import sqlite3
import threading
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from model.peakflow_model import (
    BasinConfig,
    PeakFlowModel,
    classify_flow_level,
    load_basin_config_from_db,
    load_latest_msn_rainfall,
    save_run_to_db,
)
from model.weather_fetcher import (
    CST,
    RIVER_ID_DEFAULT,
    fetch_and_save_msn_weather,
    get_latest_fetch_time,
    is_weather_stale,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "db", "longxi_twin.db")
WEATHER_TTL_MINUTES = max(5, int(os.environ.get("LONGXI_WEATHER_TTL_MIN", "30")))


def auto_weather_enabled() -> bool:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return False
    return os.environ.get("LONGXI_DISABLE_AUTO_WEATHER", "0") != "1"


def _weather_refresh_worker(stop_event: threading.Event) -> None:
    interval = WEATHER_TTL_MINUTES * 60
    while not stop_event.is_set():
        try:
            db_path = get_db_path()
            stale, _ = is_weather_stale(db_path, river_id=RIVER_ID_DEFAULT, max_age_minutes=WEATHER_TTL_MINUTES)
            if stale:
                fetch_and_save_msn_weather(db_path, river_id=RIVER_ID_DEFAULT, hours=72, timeout=10.0)
        except Exception:
            pass
        if stop_event.wait(interval):
            break


@asynccontextmanager
async def lifespan(_app: FastAPI):
    stop_event = threading.Event()
    if auto_weather_enabled():
        threading.Thread(target=_weather_refresh_worker, args=(stop_event,), daemon=True, name="msn-weather-sync").start()
    try:
        yield
    finally:
        stop_event.set()


def get_db_path() -> str:
    return os.environ.get("LONGXI_DB_PATH", DEFAULT_DB_PATH)


def get_conn() -> sqlite3.Connection:
    db_path = get_db_path()
    if not os.path.exists(db_path):
        raise RuntimeError(f"数据库文件不存在：{db_path}")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


PRESET_SCENARIOS: Dict[str, Dict[str, Any]] = {
    "era5_202407_flood": {
        "cn": 76.0,
        "baseflow_m3s": 52.0,
        "rainfall_mm": [0.0] * 6 + [1.2, 2.5, 4.8, 6.4, 9.2, 11.5, 10.8, 8.6, 6.9, 5.1, 3.8, 2.4, 1.78] + [0.0] * 53,
    },
    "design_storm_100mm": {
        "cn": 75.0,
        "baseflow_m3s": 54.0,
        "rainfall_mm": [0.0] * 8 + [2, 4, 7, 11, 16, 18, 14, 10, 7, 5, 3, 2, 1] + [0.0] * 51,
    },
    "double_peak_storm": {
        "cn": 77.5,
        "baseflow_m3s": 56.0,
        "rainfall_mm": [0.0] * 4 + [3, 6, 11, 15, 12, 7, 4, 2, 1, 1, 2, 5, 10, 17, 21, 15, 9, 5, 3, 1] + [0.0] * 48,
    },
    "extreme_storm_180mm": {
        "cn": 80.0,
        "baseflow_m3s": 60.0,
        "rainfall_mm": [0.0] * 6 + [5, 10, 18, 26, 34, 30, 22, 15, 10, 6, 4] + [0.0] * 55,
    },
}


class SensitivityRequest(BaseModel):
    river_id: str = Field(default="F4B00000000L", description="河流编码")
    scenario_name: str = Field(default="design_storm_100mm", description="降雨情景")
    rainfall_mm: Optional[List[float]] = Field(default=None, description="可选：自定义逐小时降雨")
    cn_center: Optional[float] = Field(default=None, description="中心 CN 值")
    lag_k_center: Optional[float] = Field(default=None, description="中心滞时 K")
    baseflow_m3s: Optional[float] = Field(default=None, description="基流")


class PeakFlowRequest(BaseModel):
    river_id: str = Field(default="F4B00000000L", description="河流编码（龙溪河：F4B00000000L）")
    scenario_name: str = Field(default="msn_72h_realtime", description="情景：msn_72h_realtime / design_storm_100mm / extreme_storm_180mm")
    rainfall_mm: Optional[List[float]] = Field(default=None, description="可选：自定义逐小时降雨 (mm)")
    timestamps: Optional[List[str]] = Field(default=None, description="可选：时间戳列表")
    cn: Optional[float] = Field(default=None, description="可选：覆盖 CN 值 (0, 100]")
    lag_k_hours: Optional[float] = Field(default=None, description="可选：覆盖单级滞时 K (>0)")
    baseflow_m3s: Optional[float] = Field(default=None, description="可选：覆盖基流 (>=0)")


app = FastAPI(
    title="龙溪河洪峰流量数字孪生系统 API",
    description="重庆龙溪河（F4B00000000L）数据—模型—服务接口",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def disable_static_cache(request: Request, call_next):
    response = await call_next(request)
    p = request.url.path.lower()
    if p in ("/", "/v2", "/v2/") or p.endswith((".html", ".css", ".js")) or p.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_req: Request, exc: RequestValidationError):
    return JSONResponse(status_code=400, content={"error": "Bad Request", "message": "请求参数校验失败", "details": exc.errors()})


@app.exception_handler(Exception)
async def server_error_handler(_req: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"error": "Internal Server Error", "message": str(exc)})


@app.get("/api/health", summary="服务健康检查")
def health_check():
    conn = get_conn()
    try:
        rivers = conn.execute("SELECT COUNT(*) FROM river_reaches").fetchone()[0]
        runs = conn.execute("SELECT COUNT(*) FROM forecast_runs").fetchone()[0]
        weather_updated_at = get_latest_fetch_time(get_db_path(), river_id=RIVER_ID_DEFAULT)
        return {
            "status": "online",
            "db_connected": True,
            "river_count": rivers,
            "forecast_run_count": runs,
            "weather_updated_at": weather_updated_at,
            "weather_ttl_minutes": WEATHER_TTL_MINUTES,
            "server_time": dt.datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S"),
        }
    finally:
        conn.close()


@app.get("/api/rivers", summary="获取河流列表与最新洪峰预报")
def list_rivers():
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM river_reaches ORDER BY river_seq ASC").fetchall()
        rivers = []
        for r in rows:
            rid = r["river_id"]
            latest = conn.execute("SELECT * FROM forecast_runs WHERE river_id = ? ORDER BY run_id DESC LIMIT 1", (rid,)).fetchone()
            stations = conn.execute("SELECT * FROM stations WHERE river_id = ? ORDER BY latitude DESC", (rid,)).fetchall()
            latest_fc = None
            if latest:
                pf = float(latest["peak_flow"])
                latest_fc = {
                    "run_id": latest["run_id"],
                    "run_time": latest["run_time"],
                    "peak_flow": pf,
                    "peak_time": latest["peak_time"],
                    "ci_lower": float(latest["ci_lower"]),
                    "ci_upper": float(latest["ci_upper"]),
                    "cn_used": float(latest["cn_used"]),
                    "lag_k_hours": float(latest["lag_k_hours"]),
                    "total_rain_mm": float(latest["total_rain_mm"]),
                    "scenario_name": latest["scenario_name"],
                    "model_version": latest["model_version"],
                    "flow_level": classify_flow_level(pf),
                    "hydrograph": json.loads(latest["hydrograph_json"]) if latest["hydrograph_json"] else [],
                }
            rivers.append({
                **dict(r),
                "latest_forecast": latest_fc,
                "stations": [dict(s) for s in stations],
            })
        return {"count": len(rivers), "rivers": rivers}
    finally:
        conn.close()


@app.get("/api/rivers/{river_id}/history", summary="查询指定河流历史洪峰与重庆水文实测")
def get_river_history(river_id: str, limit: int = 20):
    if limit <= 0 or limit > 200:
        raise HTTPException(status_code=400, detail="limit 必须在 1–200 之间")
    conn = get_conn()
    try:
        river = conn.execute("SELECT river_id, river_name FROM river_reaches WHERE river_id = ?", (river_id,)).fetchone()
        if river is None:
            raise HTTPException(status_code=404, detail=f"未找到河流：{river_id}")

        run_rows = conn.execute(
            "SELECT * FROM forecast_runs WHERE river_id = ? ORDER BY run_id DESC LIMIT ?", (river_id, limit)
        ).fetchall()
        obs_rows = conn.execute(
            """
            SELECT o.*, s.station_name, s.district
            FROM flow_observations o
            JOIN stations s ON o.station_id = s.station_id
            WHERE o.river_id = ?
            ORDER BY o.obs_time DESC
            LIMIT ?
            """,
            (river_id, limit),
        ).fetchall()

        runs = []
        for row in run_rows:
            pf = float(row["peak_flow"])
            runs.append({
                "run_id": row["run_id"],
                "run_time": row["run_time"],
                "peak_flow": pf,
                "peak_time": row["peak_time"],
                "ci_lower": float(row["ci_lower"]),
                "ci_upper": float(row["ci_upper"]),
                "cn_used": float(row["cn_used"]),
                "lag_k_hours": float(row["lag_k_hours"]),
                "total_rain_mm": float(row["total_rain_mm"]),
                "scenario_name": row["scenario_name"],
                "model_version": row["model_version"],
                "flow_level": classify_flow_level(pf),
                "hydrograph": json.loads(row["hydrograph_json"]) if row["hydrograph_json"] else [],
            })

        return {
            "river_id": river["river_id"],
            "river_name": river["river_name"],
            "forecast_runs_count": len(runs),
            "forecast_runs": runs,
            "observations_count": len(obs_rows),
            "flow_observations": [dict(o) for o in obs_rows],
        }
    finally:
        conn.close()


@app.post("/api/peakflow", summary="触发洪峰流量实时/情景计算并入库")
def trigger_peakflow(req: PeakFlowRequest):
    db_path = get_db_path()
    try:
        cfg = load_basin_config_from_db(db_path, river_id=req.river_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"未找到河流：{req.river_id}")

    scenario = req.scenario_name.strip() or "msn_72h_realtime"
    cn_use, bf_use, ts_list = req.cn, req.baseflow_m3s, req.timestamps

    if req.rainfall_mm is not None:
        rain_series = req.rainfall_mm
        if scenario == "msn_72h_realtime":
            scenario = "custom_rainfall"
    elif scenario == "msn_72h_realtime":
        try:
            ts_list, rain_series = load_latest_msn_rainfall(db_path, river_id=req.river_id, limit_hours=72)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    elif scenario in PRESET_SCENARIOS:
        p = PRESET_SCENARIOS[scenario]
        rain_series = p["rainfall_mm"]
        if cn_use is None:
            cn_use = p["cn"]
        if bf_use is None:
            bf_use = p["baseflow_m3s"]
        if ts_list is None:
            try:
                ts_list, _ = load_latest_msn_rainfall(db_path, river_id=req.river_id, limit_hours=len(rain_series))
            except Exception:
                ts_list = None
    else:
        raise HTTPException(status_code=400, detail=f"未知情景：{scenario}")

    try:
        model = PeakFlowModel(cfg)
        result = model.predict(
            rainfall_mm=rain_series,
            timestamps=ts_list,
            cn=cn_use,
            lag_k_hours=req.lag_k_hours,
            baseflow_m3s=bf_use,
            scenario_name=scenario,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    run_id = save_run_to_db(db_path, result)
    return {
        "run_id": run_id,
        "river_id": result.river_id,
        "river_name": cfg.river_name,
        "run_time": result.run_time,
        "scenario_name": result.scenario_name,
        "model_version": result.model_version,
        "peak_flow": result.peak_flow,
        "peak_time": result.peak_time,
        "ci_lower": result.ci_lower,
        "ci_upper": result.ci_upper,
        "flow_level": result.flow_level,
        "cn_used": result.cn_used,
        "lag_k_hours": result.lag_k_hours,
        "total_rain_mm": result.total_rain_mm,
        "total_runoff_mm": result.total_runoff_mm,
        "perturbation_summary": result.perturbation_summary,
        "hydrograph": result.hydrograph_records(),
    }


def _build_weather_response(
    river_id: str,
    limit_hours: int,
    refreshed: bool = False,
    refresh_error: Optional[str] = None,
) -> Dict[str, Any]:
    conn = get_conn()
    try:
        river = conn.execute("SELECT river_id, river_name FROM river_reaches WHERE river_id = ?", (river_id,)).fetchone()
        if river is None:
            raise HTTPException(status_code=404, detail=f"未找到河流：{river_id}")

        rows = conn.execute(
            """
            SELECT w.station_id, s.station_name, s.district, s.elevation_m,
                   w.fetch_time, w.forecast_time, w.lead_hour, w.rain_mm, w.precip_prob_pct,
                   w.temp_c, w.humidity_pct, w.wind_spd_kmh, w.weather_desc
            FROM weather_forecasts w
            LEFT JOIN stations s ON w.station_id = s.station_id
            WHERE w.river_id = ?
            ORDER BY w.forecast_time ASC, w.station_id ASC
            """,
            (river_id,),
        ).fetchall()

        latest_fetch: Optional[str] = None
        by_station: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            ft = str(r["fetch_time"]) if r["fetch_time"] else None
            if ft and (latest_fetch is None or ft > latest_fetch):
                latest_fetch = ft
            sid = r["station_id"]
            if sid not in by_station:
                by_station[sid] = {
                    "station_id": sid,
                    "station_name": r["station_name"] or sid,
                    "district": r["district"] or "",
                    "elevation_m": r["elevation_m"],
                    "total_rain_mm": 0.0,
                    "max_rain_mm": 0.0,
                    "max_precip_prob_pct": 0.0,
                    "avg_temp_c": 0.0,
                    "avg_humidity_pct": 0.0,
                    "records": [],
                }
            st = by_station[sid]
            if len(st["records"]) < limit_hours:
                rain = float(r["rain_mm"] or 0.0)
                prob = float(r["precip_prob_pct"] or 0.0)
                st["total_rain_mm"] += rain
                st["max_rain_mm"] = max(st["max_rain_mm"], rain)
                st["max_precip_prob_pct"] = max(st["max_precip_prob_pct"], prob)
                st["records"].append({
                    "time": r["forecast_time"],
                    "lead_hour": r["lead_hour"],
                    "rain_mm": round(rain, 3),
                    "precip_prob_pct": round(prob, 1),
                    "temp_c": r["temp_c"],
                    "humidity_pct": r["humidity_pct"],
                    "wind_spd_kmh": r["wind_spd_kmh"],
                    "weather_desc": r["weather_desc"] or "",
                })

        stations_out = []
        for st in by_station.values():
            recs = st["records"]
            temps = [x["temp_c"] for x in recs if x["temp_c"] is not None]
            hums = [x["humidity_pct"] for x in recs if x["humidity_pct"] is not None]
            st["total_rain_mm"] = round(st["total_rain_mm"], 2)
            st["max_rain_mm"] = round(st["max_rain_mm"], 2)
            st["max_precip_prob_pct"] = round(st["max_precip_prob_pct"], 1)
            st["avg_temp_c"] = round(sum(temps) / len(temps), 1) if temps else None
            st["avg_humidity_pct"] = round(sum(hums) / len(hums), 1) if hums else None
            stations_out.append(st)

        stale, _ = is_weather_stale(get_db_path(), river_id=river_id, max_age_minutes=WEATHER_TTL_MINUTES)
        out: Dict[str, Any] = {
            "river_id": river["river_id"],
            "river_name": river["river_name"],
            "fetch_time": latest_fetch,
            "refreshed": refreshed,
            "is_stale": stale,
            "ttl_minutes": WEATHER_TTL_MINUTES,
            "source": "MSN Weather API",
            "station_count": len(stations_out),
            "stations": stations_out,
        }
        if refresh_error:
            out["refresh_error"] = refresh_error
        return out
    finally:
        conn.close()


@app.get("/api/rivers/{river_id}/weather", summary="获取各监测站 72 小时 MSN 气象预报矩阵（支持自动实时更新）")
def get_river_weather(river_id: str, limit_hours: int = 72, refresh: bool = False, auto_refresh: bool = True):
    if limit_hours <= 0 or limit_hours > 240:
        raise HTTPException(status_code=400, detail="limit_hours 必须在 1–240 之间")

    db_path = get_db_path()
    refreshed = False
    refresh_error: Optional[str] = None
    should_refresh = refresh
    if not should_refresh and auto_refresh and auto_weather_enabled():
        stale, _ = is_weather_stale(db_path, river_id=river_id, max_age_minutes=WEATHER_TTL_MINUTES)
        should_refresh = stale

    if should_refresh:
        try:
            # 确认河流存在后再抓外部接口，避免对不存在河流发起无效外网请求
            load_basin_config_from_db(db_path, river_id=river_id)
            res = fetch_and_save_msn_weather(db_path, river_id=river_id, hours=max(72, limit_hours), timeout=10.0)
            refreshed = bool(res.get("refreshed"))
        except KeyError:
            raise HTTPException(status_code=404, detail=f"未找到河流：{river_id}")
        except Exception as exc:
            refresh_error = str(exc)

    return _build_weather_response(river_id, limit_hours=limit_hours, refreshed=refreshed, refresh_error=refresh_error)


@app.post("/api/rivers/{river_id}/weather/refresh", summary="立即从 MSN 实时抓取并更新 72 小时气象预报")
def refresh_river_weather(river_id: str, limit_hours: int = 72, recompute: bool = False):
    if limit_hours <= 0 or limit_hours > 240:
        raise HTTPException(status_code=400, detail="limit_hours 必须在 1–240 之间")
    db_path = get_db_path()
    try:
        cfg = load_basin_config_from_db(db_path, river_id=river_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"未找到河流：{river_id}")

    try:
        fetch_and_save_msn_weather(db_path, river_id=river_id, hours=max(72, limit_hours), timeout=12.0, export_csv=True)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MSN 实时气象刷新失败：{exc}")

    payload = _build_weather_response(river_id, limit_hours=limit_hours, refreshed=True)
    if recompute:
        ts_list, rain_series = load_latest_msn_rainfall(db_path, river_id=river_id, limit_hours=72)
        result = PeakFlowModel(cfg).predict(rainfall_mm=rain_series, timestamps=ts_list, scenario_name="msn_72h_realtime")
        run_id = save_run_to_db(db_path, result)
        payload["latest_run"] = {
            "run_id": run_id,
            "run_time": result.run_time,
            "peak_flow": result.peak_flow,
            "peak_time": result.peak_time,
            "ci_lower": result.ci_lower,
            "ci_upper": result.ci_upper,
            "total_rain_mm": result.total_rain_mm,
            "scenario_name": result.scenario_name,
            "hydrograph": result.hydrograph_records(),
        }
    return payload


@app.post("/api/sensitivity", summary="计算 SCS-CN 与汇流滞时 K 的 5×5 参数敏感性曲面")
def compute_sensitivity(req: SensitivityRequest):
    db_path = get_db_path()
    try:
        cfg = load_basin_config_from_db(db_path, river_id=req.river_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"未找到河流：{req.river_id}")

    scenario = req.scenario_name.strip() or "design_storm_100mm"
    cn_base = cfg.cn if req.cn_center is None else float(req.cn_center)
    k_base = cfg.lag_k_hours if req.lag_k_center is None else float(req.lag_k_center)
    bf_use = cfg.baseflow_m3s if req.baseflow_m3s is None else float(req.baseflow_m3s)

    if req.rainfall_mm is not None:
        rain_series = req.rainfall_mm
    elif scenario == "msn_72h_realtime":
        try:
            _, rain_series = load_latest_msn_rainfall(db_path, river_id=req.river_id, limit_hours=72)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    elif scenario in PRESET_SCENARIOS:
        p = PRESET_SCENARIOS[scenario]
        rain_series = p["rainfall_mm"]
        if req.cn_center is None:
            cn_base = p["cn"]
        if req.baseflow_m3s is None:
            bf_use = p["baseflow_m3s"]
    else:
        raise HTTPException(status_code=400, detail=f"未知情景：{scenario}")

    try:
        model = PeakFlowModel(cfg)
        rain_clean, _ = model.validate_rainfall(rain_series)
        if not (0.0 < cn_base <= 100.0) or k_base <= 0.0 or bf_use < 0.0:
            raise ValueError("敏感性分析基准参数超出有效范围")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    factors = [0.85, 0.925, 1.0, 1.075, 1.15]
    cn_values = [round(min(98.0, max(35.0, cn_base * f)), 2) for f in factors]
    k_values = [round(max(2.0, k_base * f), 2) for f in factors]

    matrix = []
    peaks = []
    base_peak = 0.0
    for yi, k_val in enumerate(k_values):
        for xi, cn_val in enumerate(cn_values):
            _, q = model.simulate_single(rain_clean, cn_val, k_val, bf_use)
            pk = round(max(q), 2)
            peaks.append(pk)
            if xi == 2 and yi == 2:
                base_peak = pk
            matrix.append({"cn_idx": xi, "k_idx": yi, "cn": cn_val, "lag_k": k_val, "peak_flow": pk})

    return {
        "river_id": cfg.river_id,
        "scenario_name": scenario,
        "total_rain_mm": round(sum(rain_clean), 2),
        "cn_values": cn_values,
        "lag_k_values": k_values,
        "base_peak": base_peak,
        "min_peak": min(peaks),
        "max_peak": max(peaks),
        "matrix": matrix,
    }


# 预留前端目录挂载（同时提供 /v2 全新无缓存路径与根路径 /）
WEB_DIR = os.path.join(BASE_DIR, "web")
if os.path.isdir(WEB_DIR):
    app.mount("/v2", StaticFiles(directory=WEB_DIR, html=True), name="web_v2")
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
