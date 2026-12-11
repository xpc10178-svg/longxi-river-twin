# -*- coding: utf-8 -*-
"""
任务 1.2（学生自运行脚本）：龙溪河 MSN 未来 72 小时逐小时天气预报爬虫
输出：
  1. data/msn_forecast_龙溪河.csv          (4 个代表站 × 72 小时 = 288 条明细)
  2. data/msn_forecast_basin_72h.csv      (龙溪河流域面积加权面平均 72 小时降雨序列)
"""

import csv
import datetime as dt
import os
import time

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(OUT_DIR, exist_ok=True)

RIVER_ID = "F4B00000000L"
MSN_URL = "https://api.msn.cn/weather/overview"
API_KEY = "j5i4gDqHL6nGYwx5wi5kRhXjtf2c5qgFX9fzfk0TOo"
ACTIVITY_ID = "E7E715D6-87C8-4255-B0CC-2B291BC449BE"

# 龙溪河上中下游及入江口 4 个代表控制点（权重按上/中/下游集水面积比例分配）
LONGXI_POINTS = [
    {"station_id": "CQ_LX_HL",   "name": "和林(梁平上游)",   "district": "梁平区", "lon": 107.666862, "lat": 30.569977, "weight": 0.25},
    {"station_id": "CQ_LX_PSRH", "name": "普顺仁合(垫江中游)", "district": "垫江县", "lon": 107.601581, "lat": 30.467125, "weight": 0.35},
    {"station_id": "CQ_LX_DD",   "name": "但渡(长寿下游)",   "district": "长寿区", "lon": 107.162244, "lat": 29.848361, "weight": 0.25},
    {"station_id": "LX_OUTLET",  "name": "龙溪河入江口",     "district": "长寿区", "lon": 107.096739, "lat": 29.759290, "weight": 0.15},
]


def fetch_72h(lat: float, lon: float, hours: int = 72):
    """请求 MSN 天气 JSON 接口，返回未来 72 小时逐小时字典列表。"""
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
        "hours": "96",
        "source": "weather_csr",
        "region": "cn",
        "market": "zh-cn",
        "locale": "zh-cn",
        "lat": f"{lat:.6f}",
        "lon": f"{lon:.6f}",
    }
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0"}
    resp = requests.get(MSN_URL, params=params, headers=headers, timeout=15, verify=False)
    resp.raise_for_status()
    days = resp.json()["responses"][0]["weather"][0]["forecast"]["days"]
    hourly = [h for d in days for h in d.get("hourly", [])]
    return hourly[:hours]


def clean_time(s: str) -> str:
    return s.replace("T", " ").split("+")[0].rstrip("Z")[:19]


def main():
    print("=" * 62)
    print("任务 1.2：抓取龙溪河 MSN 未来 72 小时逐小时天气预报")
    print("=" * 62)
    fetch_time = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    detail_rows = []
    basin_agg = {}

    for pt in LONGXI_POINTS:
        print(f"正在抓取 {pt['name']} ({pt['lon']:.4f}°E, {pt['lat']:.4f}°N)...")
        hourly = fetch_72h(pt["lat"], pt["lon"], hours=72)
        for idx, h in enumerate(hourly, start=1):
            rain = max(0.0, float(h.get("rainAmount", 0.0) or 0.0))
            precip_prob = min(100.0, max(0.0, float(h.get("precip", 0.0) or 0.0)))
            temp = float(h.get("temp", 0.0) or 0.0)
            rh = min(100.0, max(0.0, float(h.get("rh", 0.0) or 0.0)))
            wind = max(0.0, float(h.get("windSpd", 0.0) or 0.0))
            desc = str(h.get("cap") or "").strip()
            ftime = clean_time(str(h.get("valid", "")))

            detail_rows.append({
                "river_id": RIVER_ID,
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

            w = pt["weight"]
            b = basin_agg.setdefault(idx, {"lead_hour": idx, "forecast_time": ftime, "rain": 0.0, "temp": 0.0, "rh": 0.0, "w": 0.0})
            b["rain"] += rain * w
            b["temp"] += temp * w
            b["rh"] += rh * w
            b["w"] += w
        time.sleep(0.3)

    # 1. 保存逐站明细 CSV（任务书规定文件名）
    detail_csv = os.path.join(OUT_DIR, "msn_forecast_龙溪河.csv")
    with open(detail_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(detail_rows[0].keys()))
        writer.writeheader()
        writer.writerows(detail_rows)

    # 2. 保存流域加权面平均 72h CSV
    basin_rows = []
    for idx in sorted(basin_agg):
        b = basin_agg[idx]
        basin_rows.append({
            "river_id": RIVER_ID,
            "fetch_time": fetch_time,
            "lead_hour": idx,
            "forecast_time": b["forecast_time"],
            "basin_rain_mm": round(b["rain"] / b["w"], 3),
            "basin_temp_c": round(b["temp"] / b["w"], 2),
            "basin_humidity_pct": round(b["rh"] / b["w"], 1),
        })
    basin_csv = os.path.join(OUT_DIR, "msn_forecast_basin_72h.csv")
    with open(basin_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(basin_rows[0].keys()))
        writer.writeheader()
        writer.writerows(basin_rows)

    total_rain = sum(r["basin_rain_mm"] for r in basin_rows)
    max_rain = max(r["basin_rain_mm"] for r in basin_rows)
    print("-" * 62)
    print(f"抓取成功！共 {len(detail_rows)} 条站点记录（4 站 × 72 小时）")
    print(f"未来 72h 流域面平均累计降雨 = {total_rain:.2f} mm，最大小时雨强 = {max_rain:.2f} mm/h")
    print(f"已保存：{detail_csv}")
    print(f"已保存：{basin_csv}")


if __name__ == "__main__":
    main()
