# -*- coding: utf-8 -*-
"""
任务 1.3（学生自运行脚本）：初始化 SQLite 五表数据库并导入你的全部阶段一数据
- 建表：执行 db/schema.sql
- 导入 river_reaches（你用 SAGA 算出的龙溪河面积 3447.58 km²、河长 215.56 km、高程 452.47 m、比降 2.009‰、CN 70.01）
- 导入 stations（4 个重庆水文真实站 + 龙溪河入江口总出口）
- 导入 flow_observations（data/cq_hydrology_observations.csv）
- 导入 weather_forecasts（data/msn_forecast_龙溪河.csv）
"""

import csv
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_SQL = os.path.join(BASE_DIR, "db", "schema.sql")
DB_PATH = os.path.join(BASE_DIR, "db", "longxi_twin.db")
HYDRO_CSV = os.path.join(BASE_DIR, "data", "cq_hydrology_observations.csv")
MSN_CSV = os.path.join(BASE_DIR, "data", "msn_forecast_龙溪河.csv")

RIVER_ID = "F4B00000000L"

# 你的 5 个站点（4 个重庆水文真实监测站 + 1 个入江口总出口）
STATIONS = [
    ("CQ_LX_HL",   "和林",         107.666862, 30.569977, 428.0, RIVER_ID, "河道水文站",   "梁平区", 432.00, 432.50),
    ("CQ_LX_PSRH", "普顺仁合",     107.601581, 30.467125, 410.0, RIVER_ID, "河道水位站",   "垫江县", 411.93, 412.70),
    ("CQ_LX_PSXQ", "普顺（新桥）", 107.602220, 30.467654, 409.0, RIVER_ID, "河道水位站",   "垫江县", 412.15, 412.94),
    ("CQ_LX_DD",   "但渡",         107.162244, 29.848361, 216.0, RIVER_ID, "河道水文站",   "长寿区", 220.62, 220.92),
    ("LX_OUTLET",  "龙溪河入江口", 107.096739, 29.759290, 142.0, RIVER_ID, "流域出口控制站", "长寿区", None,   None),
]


def main():
    print("=" * 62)
    print("任务 1.3：初始化 SQLite 五表数据库并导入龙溪河数据")
    print("=" * 62)

    with open(SCHEMA_SQL, "r", encoding="utf-8") as f:
        schema = f.read()

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(schema)

    # 1. 写入 river_reaches（采用你亲手用 SAGA 提取的参数）
    mainstem_wkt = (
        "LINESTRING(107.666862 30.569977, 107.601581 30.467125, "
        "107.478895 30.346665, 107.318960 30.126341, "
        "107.280661 29.935948, 107.162244 29.848361, 107.096739 29.759290)"
    )
    conn.execute(
        """
        INSERT INTO river_reaches (
            river_id, river_name, river_seq, river_system, districts,
            river_length_km, ref_length_km, basin_area_km2, ref_area_km2,
            mean_elev_m, channel_slope, cn_value, baseflow_m3s, geom_wkt
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(river_id) DO UPDATE SET
            river_length_km = excluded.river_length_km,
            basin_area_km2  = excluded.basin_area_km2,
            mean_elev_m     = excluded.mean_elev_m,
            channel_slope   = excluded.channel_slope,
            cn_value        = excluded.cn_value
        """,
        (
            RIVER_ID, "龙溪河", 17, "长江（左岸一级支流）", "梁平区、垫江县、长寿区",
            215.56, 238.0, 3447.58, 3248.0,
            452.47, 0.002009, 70.01, 48.3, mainstem_wkt,
        ),
    )

    # 2. 写入 stations
    conn.executemany(
        """
        INSERT INTO stations (
            station_id, station_name, longitude, latitude, elevation_m,
            river_id, station_type, district, warning_level_m, guarantee_level_m
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(station_id) DO NOTHING
        """,
        STATIONS,
    )

    # 3. 写入 flow_observations
    with open(HYDRO_CSV, "r", encoding="utf-8-sig") as f:
        obs_rows = []
        for r in csv.DictReader(f):
            obs_rows.append((
                r["station_id"], r["river_id"], r["obs_time"],
                float(r["water_level_m"]) if r["water_level_m"] else None,
                float(r["flow_m3s"]) if r["flow_m3s"] else None,
                r["water_trend"],
                float(r["over_warning_m"]) if r["over_warning_m"] else None,
                float(r["over_guarantee_m"]) if r["over_guarantee_m"] else None,
                r["data_source"],
            ))
    conn.executemany(
        """
        INSERT INTO flow_observations (
            station_id, river_id, obs_time, water_level_m, flow_m3s,
            water_trend, over_warning_m, over_guarantee_m, data_source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(station_id, obs_time) DO NOTHING
        """,
        obs_rows,
    )

    # 兼容已有库平滑补充 precip_prob_pct 字段
    cols = [r[1] for r in conn.execute("PRAGMA table_info(weather_forecasts)").fetchall()]
    if "precip_prob_pct" not in cols:
        conn.execute("ALTER TABLE weather_forecasts ADD COLUMN precip_prob_pct REAL DEFAULT 0")

    # 4. 写入 weather_forecasts
    with open(MSN_CSV, "r", encoding="utf-8-sig") as f:
        wf_rows = [
            (
                r["river_id"], r["station_id"], r["fetch_time"], r["forecast_time"],
                int(r["lead_hour"]), float(r["rain_mm"]), float(r.get("precip_prob_pct", 0) or 0),
                float(r["temp_c"]), float(r["humidity_pct"]), float(r["wind_spd_kmh"]), r["weather_desc"],
            )
            for r in csv.DictReader(f)
        ]
    conn.executemany(
        """
        INSERT INTO weather_forecasts (
            river_id, station_id, fetch_time, forecast_time, lead_hour,
            rain_mm, precip_prob_pct, temp_c, humidity_pct, wind_spd_kmh, weather_desc
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(station_id, forecast_time) DO UPDATE SET
            rain_mm = excluded.rain_mm,
            precip_prob_pct = excluded.precip_prob_pct,
            temp_c  = excluded.temp_c,
            humidity_pct = excluded.humidity_pct
        """,
        wf_rows,
    )

    conn.commit()
    print(f"数据库已生成：{DB_PATH}\n")
    print("五表数据量核验：")
    for tbl in ["river_reaches", "stations", "flow_observations", "weather_forecasts", "forecast_runs"]:
        cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"  - {tbl:<20s}: {cnt:>5d} 条")
    conn.close()


if __name__ == "__main__":
    main()
