-- 任务 2.2：查询验证 SQLite 五表与 forecast_runs 入库结果（可直接复制到 Navicat 新建查询运行）

-- 1. 五表记录数总览
SELECT 'river_reaches' AS table_name, COUNT(*) AS row_count FROM river_reaches
UNION ALL SELECT 'stations', COUNT(*) FROM stations
UNION ALL SELECT 'flow_observations', COUNT(*) FROM flow_observations
UNION ALL SELECT 'weather_forecasts', COUNT(*) FROM weather_forecasts
UNION ALL SELECT 'forecast_runs', COUNT(*) FROM forecast_runs;

-- 2. 联表查看龙溪河洪峰计算结果与置信区间
SELECT
    f.run_id,
    r.river_name,
    f.scenario_name,
    f.total_rain_mm,
    f.peak_flow,
    f.ci_lower,
    f.ci_upper,
    f.peak_time,
    f.model_version
FROM forecast_runs f
JOIN river_reaches r ON f.river_id = r.river_id
ORDER BY f.run_id DESC;

-- 3. 异常区间自检（正常应为 0）
SELECT COUNT(*) AS invalid_rows
FROM forecast_runs
WHERE ci_lower > peak_flow OR ci_upper < peak_flow OR peak_flow < 0;
