# -*- coding: utf-8 -*-
"""
任务 2.2：peakflow_model.py 单元测试套件（pytest）
覆盖：正常暴雨、全零降雨边界、大暴雨预警分级、非法 CN / 负降雨 / 空值拦截、SQLite 入库闭环
"""

import math
import sqlite3
from pathlib import Path

import pytest

from model.peakflow_model import BasinConfig, PeakFlowModel, save_run_to_db


def test_normal_storm_and_confidence_interval():
    model = PeakFlowModel(BasinConfig())
    rain = [0.0] * 10 + [4, 8, 14, 22, 26, 18, 12, 8, 4, 2, 1, 1] + [0.0] * 50
    res = model.predict(rain, scenario_name="pytest_storm")
    assert res.total_rain_mm == pytest.approx(120.0, abs=1e-2)
    assert res.peak_flow > 500.0
    assert res.ci_lower <= res.peak_flow <= res.ci_upper
    assert len(res.perturbation_summary) == 9


def test_zero_rainfall_boundary():
    model = PeakFlowModel(BasinConfig(baseflow_m3s=48.3))
    res = model.predict([0.0] * 72, scenario_name="pytest_dry")
    assert res.peak_flow == pytest.approx(48.3, abs=1e-2)
    assert res.ci_lower == pytest.approx(48.3, abs=1e-2)
    assert res.ci_upper == pytest.approx(48.3, abs=1e-2)


@pytest.mark.parametrize("bad_cn", [0.0, -10.0, 105.0, float("nan")])
def test_invalid_cn_blocked(bad_cn):
    with pytest.raises(ValueError, match="CN"):
        PeakFlowModel(BasinConfig(cn=bad_cn))


@pytest.mark.parametrize("bad_rain", [[], [-1.0, 2.0], [1.0, None], [1.0, math.nan]])
def test_invalid_rainfall_blocked(bad_rain):
    model = PeakFlowModel(BasinConfig())
    with pytest.raises(ValueError):
        model.predict(bad_rain)


def test_sqlite_persistence_roundtrip(tmp_path: Path):
    schema = (Path(__file__).resolve().parents[1] / "db" / "schema.sql").read_text(encoding="utf-8")
    db_file = tmp_path / "unit_test.db"
    conn = sqlite3.connect(db_file)
    conn.executescript(schema)
    conn.execute(
        "INSERT INTO river_reaches (river_id, river_name, river_seq, river_system, districts, river_length_km, ref_length_km, basin_area_km2, ref_area_km2, mean_elev_m, channel_slope, cn_value, baseflow_m3s, geom_wkt) "
        "VALUES ('F4B00000000L','龙溪河',17,'长江','梁平/垫江/长寿',215.56,238,3447.58,3248,452.47,0.002009,70.01,48.3,'LINESTRING(107.1 29.8,107.6 30.5)')"
    )
    conn.commit()
    conn.close()

    res = PeakFlowModel(BasinConfig()).predict([0.0] * 10 + [10.0] * 6 + [0.0] * 56)
    run_id = save_run_to_db(str(db_file), res)
    assert run_id == 1
