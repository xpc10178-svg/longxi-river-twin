# -*- coding: utf-8 -*-
"""
龙溪河 MSN 未来 72 小时逐小时气象实时抓取与入库模块 (model/weather_fetcher.py)
- 并发抓取龙溪河上、中、下游及入江口 4 个控制点（约 1 秒完成）
- 自动在 api.msn.cn 与 api.msn.com 之间回退，兼容国内外网络与 Render 云端
- 使用北京时间 (UTC+8) 记录 fetch_time，单事务原子替换 weather_forecasts，避免新旧预报混杂
"""

from __future__ import annotations

import csv
import datetime as dt
import os
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

CST = dt.timezone(dt.timedelta(hours=8))
RIVER_ID_DEFAULT = "F4B00000000L"

MSN_ENDPOINTS = (
    "https://api.msn.cn/weather/overview",
    "https://api.msn.com/weather/overview",
)
API_KEY = "j5i4gDqHL6nGYwx5wi5kRhXjtf2c5qgFX9fzfk0TOo"
ACTIVITY_ID = "E7E715D6-87C8-4255-B0CC-2B291BC449BE"

STATION_WEIGHTS = {
    "CQ_LX_HL": 0.25,
    "CQ_LX_PSRH": 0.35,
    "CQ_LX_DD": 0.25,
    "LX_OUTLET": 0.15,
}

DEFAULT_POINTS = [
    {"station_id": "CQ_LX_HL",   "name": "和林(梁平上游)",     "district": "梁平区", "lon": 107.666862, "lat": 30.569977, "weight": 0.25},
    {"station_id": "CQ_LX_PSRH", "name": "普顺仁合(垫江中游)", "district": "垫江县", "lon": 107.601581, "lat": 30.467125, "weight": 0.35},
    {"station_id": "CQ_LX_DD",   "name": "但渡(长寿下游)",     "district": "长寿区", "lon": 107.162244, "lat": 29.848361, "weight": 0.25},
    {"station_id": "LX_OUTLET",  "name": "龙溪河入江口",       "district": "长寿区", "lon": 107.096739, "lat": 29.759290, "weight": 0.15},
]

_REFRESH_LOCK = threading.Lock()


def now_cst() -> dt.datetime:
    return dt.datetime.now(CST)


def clean_time(s: str) -> str:
    return s.replace("T", " ").split("+")[0].rstrip("Z")[:19]


def fetch_station_hourly(lat: float, lon: float, hours: int = 72, timeout: float = 12.0) -> Tuple[List[Dict[str, Any]], str]:
    params = {
        "apikey": API_KEY,
        "activityId": ACTIVITY_ID,
        "ocid": "msftweather",
        "cm": "zh-cn",
        "units": "c",
        "appId": "9e21380c-ff19-4c78-b4ea-19558e93a5d3",
        "wrapodata": "false",
        "cuthour": "true",
        "days": "5",
        "hours": str(max(hours, 96)),
        "source": "weather_csr",
        "region": "cn",
        "market": "zh-cn",
        "locale": "zh-cn",
        "lat": f"{lat:.6f}",
        "lon": f"{lon:.6f}",
    }
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0"}
    last_err: Optional[Exception] = None
    for url in MSN_ENDPOINTS:
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=timeout, verify=False)
            resp.raise_for_status()
            payload = resp.json()
            days = payload["responses"][0]["weather"][0]["forecast"]["days"]
            hourly = [h for day in days for h in day.get("hourly", [])]
            if hourly:
                return hourly[:hours], url
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"MSN 气象接口请求失败：{last_err}")


def get_latest_fetch_time(db_path: str, river_id: str = RIVER_ID_DEFAULT) -> Optional[str]:
    if not os.path.exists(db_path):
        return None
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT MAX(fetch_time) FROM weather_forecasts WHERE river_id = ?",
            (river_id,),
        ).fetchone()
        return str(row[0]) if row and row[0] else None
    finally:
        conn.close()


def is_weather_stale(
    db_path: str,
    river_id: str = RIVER_ID_DEFAULT,
    max_age_minutes: int = 30,
) -> Tuple[bool, Optional[str]]:
    latest = get_latest_fetch_time(db_path, river_id=river_id)
    if not latest:
        return True, None
    try:
        parsed = dt.datetime.strptime(latest[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=CST)
    except ValueError:
        return True, latest
    age_seconds = (now_cst() - parsed).total_seconds()
    return age_seconds >= max(1, max_age_minutes) * 60, latest


def _export_csv_if_writable(detail_rows: List[Dict[str, Any]], basin_rows: List[Dict[str, Any]], base_dir: str) -> None:
    data_dir = os.path.join(base_dir, "data")
    if not os.path.isdir(data_dir):
        return
    try:
        detail_csv = os.path.join(data_dir, "msn_forecast_龙溪河.csv")
        with open(detail_csv, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(detail_rows[0].keys()))
            writer.writeheader()
            writer.writerows(detail_rows)

        basin_csv = os.path.join(data_dir, "msn_forecast_basin_72h.csv")
        with open(basin_csv, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(basin_rows[0].keys()))
            writer.writeheader()
            writer.writerows(basin_rows)
    except OSError:
        pass


def fetch_and_save_msn_weather(
    db_path: str,
    river_id: str = RIVER_ID_DEFAULT,
    hours: int = 72,
    timeout: float = 12.0,
    min_interval_seconds: int = 0,
    export_csv: bool = False,
) -> Dict[str, Any]:
    """并发拉取最新 MSN 72h 气象预报并单事务原子写入 SQLite。"""
    with _REFRESH_LOCK:
        if min_interval_seconds > 0:
            stale, latest = is_weather_stale(db_path, river_id=river_id, max_age_minutes=max(1, min_interval_seconds // 60))
            if not stale and latest:
                return {
                    "refreshed": False,
                    "skipped_reason": "fresh",
                    "fetch_time": latest,
                    "river_id": river_id,
                }

        fetch_time = now_cst().strftime("%Y-%m-%d %H:%M:%S")
        with ThreadPoolExecutor(max_workers=len(DEFAULT_POINTS)) as pool:
            futures = {
                pool.submit(fetch_station_hourly, pt["lat"], pt["lon"], hours, timeout): pt
                for pt in DEFAULT_POINTS
            }
            station_results: List[Tuple[Dict[str, Any], List[Dict[str, Any]], str]] = []
            for fut, pt in futures.items():
                hourly, endpoint = fut.result()
                station_results.append((pt, hourly, endpoint))

        # 保持站点顺序一致
        order = {pt["station_id"]: i for i, pt in enumerate(DEFAULT_POINTS)}
        station_results.sort(key=lambda item: order.get(item[0]["station_id"], 99))

        detail_rows: List[Dict[str, Any]] = []
        db_tuples: List[Tuple[Any, ...]] = []
        basin_agg: Dict[int, Dict[str, Any]] = {}
        seen_keys = set()
        endpoint_used = MSN_ENDPOINTS[0]

        for pt, hourly, endpoint in station_results:
            endpoint_used = endpoint
            for idx, h in enumerate(hourly, start=1):
                ftime = clean_time(str(h.get("valid", "")))
                if not ftime:
                    continue
                key = (pt["station_id"], ftime)
                if key in seen_keys:
                    continue
                seen_keys.add(key)

                rain = max(0.0, float(h.get("rainAmount", 0.0) or 0.0))
                precip_prob = min(100.0, max(0.0, float(h.get("precip", 0.0) or 0.0)))
                temp = float(h.get("temp", 0.0) or 0.0)
                rh = min(100.0, max(0.0, float(h.get("rh", 0.0) or 0.0)))
                wind = max(0.0, float(h.get("windSpd", 0.0) or 0.0))
                desc = str(h.get("cap") or "").strip()

                detail_rows.append({
                    "river_id": river_id,
                    "river_name": "龙溪河",
                    "station_id": pt["station_id"],
                    "station_name": pt["name"],
                    "district": pt["district"],
                    "fetch_time": fetch_time,
                    "forecast_time": ftime,
                    "lead_hour": idx,
                    "rain_mm": round(rain, 3),
                    "precip_prob_pct": round(precip_prob, 1),
                    "temp_c": round(temp, 2),
                    "humidity_pct": round(rh, 1),
                    "wind_spd_kmh": round(wind, 2),
                    "weather_desc": desc,
                })
                db_tuples.append((
                    river_id,
                    pt["station_id"],
                    fetch_time,
                    ftime,
                    idx,
                    round(rain, 3),
                    round(precip_prob, 1),
                    round(temp, 2),
                    round(rh, 1),
                    round(wind, 2),
                    desc,
                    "MSN Weather API (Realtime)",
                ))

                w = pt["weight"]
                b = basin_agg.setdefault(idx, {"lead_hour": idx, "forecast_time": ftime, "rain": 0.0, "temp": 0.0, "rh": 0.0, "w": 0.0})
                b["rain"] += rain * w
                b["temp"] += temp * w
                b["rh"] += rh * w
                b["w"] += w

        if not db_tuples:
            raise RuntimeError("MSN 接口未返回有效的逐小时气象记录")

        conn = sqlite3.connect(db_path, timeout=15)
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute("DELETE FROM weather_forecasts WHERE river_id = ?", (river_id,))
            conn.executemany(
                """
                INSERT INTO weather_forecasts (
                    river_id, station_id, fetch_time, forecast_time, lead_hour,
                    rain_mm, precip_prob_pct, temp_c, humidity_pct, wind_spd_kmh,
                    weather_desc, data_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                db_tuples,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        basin_rows = [
            {
                "river_id": river_id,
                "fetch_time": fetch_time,
                "lead_hour": idx,
                "forecast_time": basin_agg[idx]["forecast_time"],
                "basin_rain_mm": round(basin_agg[idx]["rain"] / basin_agg[idx]["w"], 3),
                "basin_temp_c": round(basin_agg[idx]["temp"] / basin_agg[idx]["w"], 2),
                "basin_humidity_pct": round(basin_agg[idx]["rh"] / basin_agg[idx]["w"], 1),
            }
            for idx in sorted(basin_agg)
        ]

        if export_csv:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            _export_csv_if_writable(detail_rows, basin_rows, base_dir)

        return {
            "refreshed": True,
            "river_id": river_id,
            "fetch_time": fetch_time,
            "rows_saved": len(db_tuples),
            "station_count": len(station_results),
            "first_time": basin_rows[0]["forecast_time"],
            "last_time": basin_rows[-1]["forecast_time"],
            "total_basin_rain_mm": round(sum(r["basin_rain_mm"] for r in basin_rows), 2),
            "endpoint": endpoint_used,
        }
