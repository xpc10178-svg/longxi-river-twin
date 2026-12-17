# -*- coding: utf-8 -*-
"""
任务 3.2：FastAPI 接口自动化测试（覆盖 200 / 400 / 404 状态码）
"""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.app import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    src_db = Path(__file__).resolve().parents[1] / "db" / "longxi_twin.db"
    test_db = tmp_path / "api_test.db"
    shutil.copy2(src_db, test_db)
    monkeypatch.setenv("LONGXI_DB_PATH", str(test_db))
    return TestClient(app)


def test_health_and_rivers(client: TestClient):
    h = client.get("/api/health")
    assert h.status_code == 200 and h.json()["status"] == "online"

    r = client.get("/api/rivers")
    assert r.status_code == 200
    assert r.json()["rivers"][0]["river_name"] == "龙溪河"


def test_history_ok_and_404(client: TestClient):
    assert client.get("/api/rivers/F4B00000000L/history").status_code == 200
    assert client.get("/api/rivers/NOT_EXISTS/history").status_code == 404


def test_post_peakflow_ok_400_and_404(client: TestClient):
    ok = client.post("/api/peakflow", json={"river_id": "F4B00000000L", "scenario_name": "design_storm_100mm"})
    assert ok.status_code == 200
    assert ok.json()["peak_flow"] > 500.0

    # 参数校验异常 -> 400
    assert client.post("/api/peakflow", json={"river_id": "F4B00000000L", "cn": 150}).status_code == 400
    assert client.post("/api/peakflow", json={"river_id": "F4B00000000L", "rainfall_mm": [-2.0]}).status_code == 400

    # 河流不存在 -> 404
    assert client.post("/api/peakflow", json={"river_id": "NO_RIVER"}).status_code == 404


def test_weather_and_refresh_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    w = client.get("/api/rivers/F4B00000000L/weather")
    assert w.status_code == 200
    body = w.json()
    assert body["station_count"] == 4
    assert body["fetch_time"]
    assert client.get("/api/rivers/NO_RIVER/weather").status_code == 404

    called = {"count": 0}

    def fake_fetch(db_path: str, river_id: str = "F4B00000000L", **_kwargs):
        called["count"] += 1
        return {"refreshed": True, "river_id": river_id, "fetch_time": "2026-12-17 17:40:00"}

    import api.app as app_mod

    monkeypatch.setattr(app_mod, "fetch_and_save_msn_weather", fake_fetch)
    rf = client.post("/api/rivers/F4B00000000L/weather/refresh")
    assert rf.status_code == 200
    assert rf.json()["refreshed"] is True
    assert called["count"] == 1
    assert client.post("/api/rivers/NO_RIVER/weather/refresh").status_code == 404
