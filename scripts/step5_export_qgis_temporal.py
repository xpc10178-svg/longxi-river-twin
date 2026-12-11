# -*- coding: utf-8 -*-
"""
任务 4.1（学生自运行脚本）：
把你自己的 SAGA 流域边界/主干流/河网 + SQLite 数据库里的测站与 72h 预报过程线
合并导出为：
  1. qgis/longxi_qgis_layers.gpkg（供你在 QGIS 里亲手配分级设色、标注与 Temporal Controller）
  2. data/longxi_web_layers.json （WGS84 GeoJSON，供后面阶段四高颜值前端网页直接加载）
"""

import datetime as dt
import json
import os
import sqlite3

from osgeo import ogr, osr

ogr.UseExceptions()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "db", "longxi_twin.db")
WS_SHP = os.path.join(BASE_DIR, "longxi_saga_final_params.shp")
MS_SHP = os.path.join(BASE_DIR, "longxi_saga_mainstem.shp")
CH_SHP = os.path.join(BASE_DIR, "longxi_saga_channels.shp")

QGIS_DIR = os.path.join(BASE_DIR, "qgis")
os.makedirs(QGIS_DIR, exist_ok=True)
GPKG_OUT = os.path.join(QGIS_DIR, "longxi_qgis_layers.gpkg")
WEB_JSON_OUT = os.path.join(BASE_DIR, "data", "longxi_web_layers.json")


def make_utm_to_wgs():
    src = osr.SpatialReference()
    src.ImportFromEPSG(32648)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst = osr.SpatialReference()
    dst.ImportFromEPSG(4326)
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return osr.CoordinateTransformation(src, dst)


def round_coords(obj, ndigits=5):
    if isinstance(obj, list):
        if obj and isinstance(obj[0], (int, float)):
            return [round(x, ndigits) for x in obj]
        return [round_coords(i, ndigits) for i in obj]
    return obj


def read_shp_as_wgs84_geoms(shp_path, tx, simplify_tol=0.0):
    ds = ogr.Open(shp_path)
    lyr = ds.GetLayer(0)
    geoms = []
    for f in lyr:
        g = f.GetGeometryRef().Clone()
        g.Transform(tx)
        if simplify_tol > 0:
            g = g.SimplifyPreserveTopology(simplify_tol)
        geoms.append((g, {lyr.GetLayerDefn().GetFieldDefn(i).GetName(): f[i] for i in range(lyr.GetLayerDefn().GetFieldCount())}))
    ds = None
    return geoms


def main():
    print("=" * 64)
    print("任务 4.1：导出 QGIS 时空图层包 (.gpkg) 与前端空间数据 (.json)")
    print("=" * 64)

    tx = make_utm_to_wgs()
    ws_list = read_shp_as_wgs84_geoms(WS_SHP, tx, simplify_tol=0.0004)
    ms_list = read_shp_as_wgs84_geoms(MS_SHP, tx, simplify_tol=0.0003)
    # 河网保留阶数 >= 2 的清晰支流，网页和地图都不卡顿
    ch_all = read_shp_as_wgs84_geoms(CH_SHP, tx, simplify_tol=0.0005)
    ch_list = [(g, a) for g, a in ch_all if int(a.get("ORDER", 1)) >= 2]

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    river = dict(conn.execute("SELECT * FROM river_reaches WHERE river_id='F4B00000000L'").fetchone())
    stations = [dict(r) for r in conn.execute("SELECT * FROM stations WHERE river_id='F4B00000000L' ORDER BY latitude DESC").fetchall()]
    latest_run = dict(conn.execute("SELECT * FROM forecast_runs WHERE river_id='F4B00000000L' ORDER BY run_id DESC LIMIT 1").fetchone())
    storm_row = conn.execute(
        "SELECT * FROM forecast_runs WHERE river_id='F4B00000000L' AND scenario_name='design_storm_100mm' ORDER BY run_id DESC LIMIT 1"
    ).fetchone()
    storm_run = dict(storm_row) if storm_row else latest_run

    obs_map = {}
    for st in stations:
        o = conn.execute(
            "SELECT obs_time, water_level_m, flow_m3s, water_trend FROM flow_observations WHERE station_id=? ORDER BY obs_time DESC LIMIT 1",
            (st["station_id"],),
        ).fetchone()
        obs_map[st["station_id"]] = dict(o) if o else {}
    conn.close()

    # 1. 创建 GeoPackage (EPSG:4326)
    drv = ogr.GetDriverByName("GPKG")
    if os.path.exists(GPKG_OUT):
        drv.DeleteDataSource(GPKG_OUT)
    gpkg = drv.CreateDataSource(GPKG_OUT)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

    # 图层 1：龙溪河流域边界
    l_ws = gpkg.CreateLayer("longxi_watershed", srs, ogr.wkbMultiPolygon)
    for fn, ft in [("river_name", ogr.OFTString), ("area_km2", ogr.OFTReal), ("elev_mean", ogr.OFTReal), ("cn_value", ogr.OFTReal)]:
        l_ws.CreateField(ogr.FieldDefn(fn, ft))
    ws_geom = ws_list[0][0]
    f = ogr.Feature(l_ws.GetLayerDefn())
    f.SetGeometry(ws_geom)
    f.SetField("river_name", "龙溪河")
    f.SetField("area_km2", float(river["basin_area_km2"]))
    f.SetField("elev_mean", float(river["mean_elev_m"]))
    f.SetField("cn_value", float(river["cn_value"]))
    l_ws.CreateFeature(f)

    # 图层 2：龙溪河支流水系 (ORDER >= 2)
    l_ch = gpkg.CreateLayer("longxi_tributaries", srs, ogr.wkbMultiLineString)
    l_ch.CreateField(ogr.FieldDefn("order", ogr.OFTInteger))
    for g, a in ch_list:
        fc = ogr.Feature(l_ch.GetLayerDefn())
        fc.SetGeometry(g)
        fc.SetField("order", int(a.get("ORDER", 2)))
        l_ch.CreateFeature(fc)

    # 图层 3：龙溪河主干流（带最新洪峰字段 peak_flow，方便做静态分级设色）
    l_ms = gpkg.CreateLayer("longxi_mainstem", srs, ogr.wkbMultiLineString)
    for fn, ft in [("river_name", ogr.OFTString), ("len_km", ogr.OFTReal), ("peak_flow", ogr.OFTReal), ("ci_lower", ogr.OFTReal), ("ci_upper", ogr.OFTReal)]:
        l_ms.CreateField(ogr.FieldDefn(fn, ft))
    ms_geom = ms_list[0][0]
    fm = ogr.Feature(l_ms.GetLayerDefn())
    fm.SetGeometry(ms_geom)
    fm.SetField("river_name", "龙溪河")
    fm.SetField("len_km", float(river["river_length_km"]))
    fm.SetField("peak_flow", float(latest_run["peak_flow"]))
    fm.SetField("ci_lower", float(latest_run["ci_lower"]))
    fm.SetField("ci_upper", float(latest_run["ci_upper"]))
    l_ms.CreateFeature(fm)

    # 图层 4：重庆水文监测站
    l_st = gpkg.CreateLayer("longxi_stations", srs, ogr.wkbPoint)
    for fn, ft in [
        ("station_id", ogr.OFTString), ("station_name", ogr.OFTString), ("district", ogr.OFTString),
        ("station_type", ogr.OFTString), ("water_level", ogr.OFTReal), ("flow_m3s", ogr.OFTReal),
        ("warn_level", ogr.OFTReal),
    ]:
        l_st.CreateField(ogr.FieldDefn(fn, ft))
    st_features_gj = []
    for st in stations:
        o = obs_map.get(st["station_id"], {})
        pt = ogr.Geometry(ogr.wkbPoint)
        pt.AddPoint(float(st["longitude"]), float(st["latitude"]))
        fs = ogr.Feature(l_st.GetLayerDefn())
        fs.SetGeometry(pt)
        fs.SetField("station_id", st["station_id"])
        fs.SetField("station_name", st["station_name"])
        fs.SetField("district", st["district"] or "")
        fs.SetField("station_type", st["station_type"])
        if o.get("water_level_m") is not None:
            fs.SetField("water_level", float(o["water_level_m"]))
        if o.get("flow_m3s") is not None:
            fs.SetField("flow_m3s", float(o["flow_m3s"]))
        if st.get("warning_level_m") is not None:
            fs.SetField("warn_level", float(st["warning_level_m"]))
        l_st.CreateFeature(fs)
        st_features_gj.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [round(float(st["longitude"]), 5), round(float(st["latitude"]), 5)]},
            "properties": {
                "station_id": st["station_id"], "station_name": st["station_name"],
                "district": st["district"] or "", "station_type": st["station_type"],
                "warning_level_m": st["warning_level_m"], "guarantee_level_m": st["guarantee_level_m"],
                "latest_time": o.get("obs_time", ""), "water_level_m": o.get("water_level_m"),
                "flow_m3s": o.get("flow_m3s"), "water_trend": o.get("water_trend", ""),
            },
        })

    # 图层 5：72h 时空动态河道（100mm 暴雨情景，供 QGIS Temporal Controller 播放由浅蓝->深蓝渐变！）
    l_tm = gpkg.CreateLayer("longxi_temporal_72h", srs, ogr.wkbMultiLineString)
    for fn, ft in [
        ("river_name", ogr.OFTString), ("step_hour", ogr.OFTInteger),
        ("start_time", ogr.OFTString), ("end_time", ogr.OFTString),
        ("rain_mm", ogr.OFTReal), ("peak_flow", ogr.OFTReal),
    ]:
        l_tm.CreateField(ogr.FieldDefn(fn, ft))
    hydro = json.loads(storm_run["hydrograph_json"])
    for idx, row in enumerate(hydro, start=1):
        t0 = dt.datetime.strptime(row["time"][:19], "%Y-%m-%d %H:%M:%S")
        t1 = t0 + dt.timedelta(hours=1)
        ftm = ogr.Feature(l_tm.GetLayerDefn())
        ftm.SetGeometry(ms_geom)
        ftm.SetField("river_name", "龙溪河")
        ftm.SetField("step_hour", idx)
        ftm.SetField("start_time", t0.strftime("%Y-%m-%dT%H:%M:%S"))
        ftm.SetField("end_time", t1.strftime("%Y-%m-%dT%H:%M:%S"))
        ftm.SetField("rain_mm", float(row["rain_mm"]))
        ftm.SetField("peak_flow", float(row["flow_m3s"]))
        l_tm.CreateFeature(ftm)

    gpkg = None

    # 2. 导出前端网页用的轻量 WGS84 GeoJSON 集合
    def geom_to_gj(g):
        d = json.loads(g.ExportToJson())
        d["coordinates"] = round_coords(d["coordinates"], 5)
        return d

    web_bundle = {
        "watershed": {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": geom_to_gj(ws_geom), "properties": {"river_name": "龙溪河", "area_km2": river["basin_area_km2"], "cn_value": river["cn_value"]}}]},
        "mainstem": {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": geom_to_gj(ms_geom), "properties": {"river_id": river["river_id"], "river_name": "龙溪河", "len_km": river["river_length_km"], "peak_flow": latest_run["peak_flow"]}}]},
        "tributaries": {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": geom_to_gj(g), "properties": {"order": int(a.get("ORDER", 2))}} for g, a in ch_list]},
        "stations": {"type": "FeatureCollection", "features": st_features_gj},
        "offline_snapshot": {
            "river_id": river["river_id"], "river_name": river["river_name"],
            "basin_area_km2": river["basin_area_km2"], "river_length_km": river["river_length_km"],
            "mean_elev_m": river["mean_elev_m"], "cn_value": river["cn_value"],
            "peak_flow": latest_run["peak_flow"], "ci_lower": latest_run["ci_lower"],
            "ci_upper": latest_run["ci_upper"], "peak_time": latest_run["peak_time"],
            "scenario_name": latest_run["scenario_name"],
            "hydrograph": json.loads(latest_run["hydrograph_json"]),
        },
    }
    with open(WEB_JSON_OUT, "w", encoding="utf-8") as f:
        json.dump(web_bundle, f, ensure_ascii=False, separators=(",", ":"))

    print(f"[1/2] QGIS 时空图层包已导出：{GPKG_OUT}（共 5 个图层）")
    print(f"[2/2] 前端 GeoJSON 已导出：{WEB_JSON_OUT} ({os.path.getsize(WEB_JSON_OUT)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
