-- ============================================================================
-- 任务 1.3：龙溪河洪峰流量数字孪生系统 · SQLite 五表建库脚本 (schema.sql)
-- ============================================================================

PRAGMA foreign_keys = ON;

-- 1. 河流与流域参数表 (river_reaches)
CREATE TABLE IF NOT EXISTS river_reaches (
    river_id        TEXT PRIMARY KEY,
    river_name      TEXT NOT NULL,
    river_seq       INTEGER NOT NULL,
    river_system    TEXT NOT NULL,
    districts       TEXT NOT NULL,
    river_length_km REAL NOT NULL CHECK (river_length_km > 0),
    ref_length_km   REAL NOT NULL CHECK (ref_length_km > 0),
    basin_area_km2  REAL NOT NULL CHECK (basin_area_km2 > 0),
    ref_area_km2    REAL NOT NULL CHECK (ref_area_km2 > 0),
    mean_elev_m     REAL NOT NULL,
    channel_slope   REAL NOT NULL CHECK (channel_slope > 0),
    cn_value        REAL NOT NULL CHECK (cn_value > 0 AND cn_value <= 100),
    baseflow_m3s    REAL NOT NULL DEFAULT 48.3 CHECK (baseflow_m3s >= 0),
    geom_wkt        TEXT NOT NULL,
    updated_at      TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 2. 监测与预报站点表 (stations)
CREATE TABLE IF NOT EXISTS stations (
    station_id        TEXT PRIMARY KEY,
    station_name      TEXT NOT NULL,
    longitude         REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    latitude          REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    elevation_m       REAL,
    river_id          TEXT NOT NULL,
    station_type      TEXT NOT NULL CHECK (
                          station_type IN ('河道水文站', '河道水位站', '流域出口控制站', '气象预报代表站')
                      ),
    district          TEXT,
    warning_level_m   REAL,
    guarantee_level_m REAL,
    FOREIGN KEY (river_id) REFERENCES river_reaches(river_id) ON UPDATE CASCADE ON DELETE RESTRICT
);

-- 3. 重庆水文实测流量表 (flow_observations)
CREATE TABLE IF NOT EXISTS flow_observations (
    obs_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    station_id       TEXT NOT NULL,
    river_id         TEXT NOT NULL,
    obs_time         TEXT NOT NULL,
    water_level_m    REAL,
    flow_m3s         REAL CHECK (flow_m3s IS NULL OR flow_m3s >= 0),
    water_trend      TEXT,
    over_warning_m   REAL,
    over_guarantee_m REAL,
    data_source      TEXT NOT NULL DEFAULT '重庆水文实时水情平台',
    UNIQUE (station_id, obs_time),
    FOREIGN KEY (station_id) REFERENCES stations(station_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    FOREIGN KEY (river_id)   REFERENCES river_reaches(river_id) ON UPDATE CASCADE ON DELETE RESTRICT
);

-- 4. MSN 72小时天气预报数据表 (weather_forecasts)
CREATE TABLE IF NOT EXISTS weather_forecasts (
    forecast_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    river_id      TEXT NOT NULL,
    station_id    TEXT NOT NULL,
    fetch_time    TEXT NOT NULL,
    forecast_time TEXT NOT NULL,
    lead_hour       INTEGER NOT NULL CHECK (lead_hour BETWEEN 1 AND 240),
    rain_mm         REAL NOT NULL CHECK (rain_mm >= 0),
    precip_prob_pct REAL DEFAULT 0 CHECK (precip_prob_pct >= 0 AND precip_prob_pct <= 100),
    temp_c          REAL,
    humidity_pct  REAL CHECK (humidity_pct IS NULL OR (humidity_pct >= 0 AND humidity_pct <= 100)),
    wind_spd_kmh  REAL CHECK (wind_spd_kmh IS NULL OR wind_spd_kmh >= 0),
    weather_desc  TEXT,
    data_source   TEXT NOT NULL DEFAULT 'MSN Weather API',
    UNIQUE (station_id, forecast_time),
    FOREIGN KEY (river_id)   REFERENCES river_reaches(river_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    FOREIGN KEY (station_id) REFERENCES stations(station_id) ON UPDATE CASCADE ON DELETE RESTRICT
);

-- 5. 洪峰流量孪生计算运行记录表 (forecast_runs)
CREATE TABLE IF NOT EXISTS forecast_runs (
    run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    river_id        TEXT NOT NULL,
    run_time        TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    peak_flow       REAL NOT NULL CHECK (peak_flow >= 0),
    peak_time       TEXT NOT NULL,
    ci_lower        REAL NOT NULL CHECK (ci_lower >= 0),
    ci_upper        REAL NOT NULL CHECK (ci_upper >= ci_lower),
    cn_used         REAL NOT NULL CHECK (cn_used > 0 AND cn_used <= 100),
    lag_k_hours     REAL NOT NULL CHECK (lag_k_hours > 0),
    total_rain_mm   REAL NOT NULL CHECK (total_rain_mm >= 0),
    scenario_name   TEXT NOT NULL DEFAULT 'msn_72h_realtime',
    model_version   TEXT NOT NULL DEFAULT 'v1.0.0-scs-nash',
    hydrograph_json TEXT,
    FOREIGN KEY (river_id) REFERENCES river_reaches(river_id) ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_obs_river_time ON flow_observations(river_id, obs_time DESC);
CREATE INDEX IF NOT EXISTS idx_wf_river_time  ON weather_forecasts(river_id, forecast_time);
CREATE INDEX IF NOT EXISTS idx_run_river_time ON forecast_runs(river_id, run_time DESC);
