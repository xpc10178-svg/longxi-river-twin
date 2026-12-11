# -*- coding: utf-8 -*-
"""
任务 1.1（学生自运行脚本）：
基于你在 QGIS 里亲手用 SAGA 提取的：
  1. longxi_saga_final_params.shp （龙溪河流域边界 + 面积 + 平均高程）
  2. longxi_saga_channels.shp     （裁剪后的龙溪河流域内部河网）
计算并输出：
  - 最长汇流路径长度 (km) 及与附件2参考值 (238 km) 的误差 (%)
  - 河道总落差 (m)、首尾平均比降与加权平均比降 (‰)
  - 导出龙溪河主干流矢量：longxi_saga_mainstem.shp（可拖进 QGIS 查看）
  - 叠置土地利用 × 土壤水文组，计算面积加权 SCS-CN 值（AMC-II / I / III）
"""

import os
from collections import defaultdict

import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS_SHP = os.path.join(BASE_DIR, "longxi_saga_final_params.shp")
CH_SHP = os.path.join(BASE_DIR, "longxi_saga_channels.shp")
MAIN_SHP = os.path.join(BASE_DIR, "longxi_saga_mainstem.shp")

DEM_TIF = r"C:\longxihe\test\Watershed\Rasters\DEM\longxihe1.tif"
LANDUSE_TIF = r"C:\longxihe\hru_inputs\landuse_utm48n.tif"
SOIL_TIF = r"C:\longxihe\hru_inputs\soil_utm48n.tif"

REF_AREA_KM2 = 3248.0
REF_LENGTH_KM = 238.0

# USDA TR-55 SCS-CN 查表（AMC-II）
LANDUSE_MAP = {10: "林地(FRST)", 30: "草地(RNGE)", 40: "耕地(AGRL)", 50: "城镇(URMD)", 60: "裸地(BSVG)", 80: "水体(WATR)", 90: "湿地(WETL)"}
SOIL_GROUP = {4: "C", 5: "C", 7: "B"}  # 4/5 粘壤土 -> 组C，7 壤土 -> 组B
CN_TABLE = {
    10: {"B": 60, "C": 73},
    30: {"B": 69, "C": 79},
    40: {"B": 78, "C": 85},
    50: {"B": 85, "C": 90},
    60: {"B": 86, "C": 91},
    80: {"B": 98, "C": 98},
    90: {"B": 95, "C": 95},
}


def flatten_lines(geom):
    """兼容 LineString / LineString25D / MultiLineString，返回所有子线段列表。"""
    if geom.GetGeometryCount() == 0:
        return [geom]
    parts = []
    for i in range(geom.GetGeometryCount()):
        parts.extend(flatten_lines(geom.GetGeometryRef(i)))
    return parts


def sample_elev(dem_arr, gt, x, y):
    col = int((x - gt[0]) / gt[1])
    row = int((y - gt[3]) / gt[5])
    if 0 <= row < dem_arr.shape[0] and 0 <= col < dem_arr.shape[1]:
        return float(dem_arr[row, col])
    return np.nan


def main():
    print("=" * 64)
    print("任务 1.1：基于 SAGA 成果计算最长汇流路径、河道比降与 CN 值")
    print("=" * 64)

    # 1. 读取你在 QGIS 算好的面积与平均高程
    ws_ds = ogr.Open(WS_SHP)
    ws_feat = ws_ds.GetLayer(0).GetNextFeature()
    ws_geom = ws_feat.GetGeometryRef().Clone()
    area_km2 = float(ws_feat["area_km2"])
    elev_mean = float(ws_feat["elev_mean"])
    area_err = (area_km2 - REF_AREA_KM2) / REF_AREA_KM2 * 100.0
    ws_ds = None
    print(f"[1/3] 读取你的 QGIS 流域参数：")
    print(f"      流域面积 = {area_km2:.2f} km² (附件2参考 {REF_AREA_KM2} km²，偏差 {area_err:+.2f}%)")
    print(f"      平均高程 = {elev_mean:.2f} m")

    # 2. 沿 SAGA 河网拓扑 (NODE_A -> NODE_B) 向上游搜索最长汇流路径
    ch_ds = ogr.Open(CH_SHP)
    ch_lyr = ch_ds.GetLayer(0)
    incoming = defaultdict(list)
    outgoing_nodes = set()
    candidates = []

    for f in ch_lyr:
        na = int(f["NODE_A"])
        nb = int(f["NODE_B"])
        seg_len = float(f.GetGeometryRef().Length())
        order = int(f["ORDER"])
        geom = f.GetGeometryRef().Clone()
        incoming[nb].append((na, seg_len, geom, int(f["SEGMENT_ID"]), order))
        outgoing_nodes.add(na)
        candidates.append((order, nb))
    ch_ds = None

    # 找到阶数最高且没有继续向下游流出的总出口节点
    outlet_candidates = [nb for order, nb in sorted(candidates, reverse=True) if nb not in outgoing_nodes]
    outlet_node = outlet_candidates[0]

    memo = {}

    def longest_up(node):
        if node in memo:
            return memo[node]
        best_len = 0.0
        best_edges = []
        for na, seg_len, geom, sid, order in incoming.get(node, []):
            sub_len, sub_edges = longest_up(na)
            if seg_len + sub_len > best_len:
                best_len = seg_len + sub_len
                best_edges = sub_edges + [(sid, seg_len, geom)]
        memo[node] = (best_len, best_edges)
        return memo[node]

    total_len_m, path_edges = longest_up(outlet_node)
    length_km = total_len_m / 1000.0
    len_err = (length_km - REF_LENGTH_KM) / REF_LENGTH_KM * 100.0

    # 读取 DEM 计算主干流首尾高程与加权平均比降
    dem_ds = gdal.Open(DEM_TIF)
    dem_arr = dem_ds.GetRasterBand(1).ReadAsArray().astype(np.float64)
    gt = dem_ds.GetGeoTransform()

    elevs_along = []
    main_line = ogr.Geometry(ogr.wkbMultiLineString)
    weighted_num = 0.0

    # 先拿到出口点高程（兼容 MultiLineString）
    last_parts = flatten_lines(path_edges[-1][2])
    last_seg = last_parts[-1]
    h_outlet = sample_elev(dem_arr, gt, last_seg.GetX(last_seg.GetPointCount() - 1), last_seg.GetY(last_seg.GetPointCount() - 1))

    for sid, seg_len, g in path_edges:
        parts = flatten_lines(g)
        for p in parts:
            main_line.AddGeometry(p)
        p_first, p_last = parts[0], parts[-1]
        h1 = sample_elev(dem_arr, gt, p_first.GetX(0), p_first.GetY(0))
        h2 = sample_elev(dem_arr, gt, p_last.GetX(p_last.GetPointCount() - 1), p_last.GetY(p_last.GetPointCount() - 1))
        elevs_along.extend([h1, h2])
        if np.isfinite(h1) and np.isfinite(h2) and np.isfinite(h_outlet):
            weighted_num += (h1 + h2 - 2.0 * h_outlet) * seg_len

    h_head = elevs_along[0]
    drop_m = h_head - h_outlet
    slope_simple = drop_m / total_len_m
    slope_weighted = weighted_num / (total_len_m ** 2)

    # 导出主干流 Shapefile，方便你拖回 QGIS 里高亮检查
    drv = ogr.GetDriverByName("ESRI Shapefile")
    if os.path.exists(MAIN_SHP):
        drv.DeleteDataSource(MAIN_SHP)
    out_ds = drv.CreateDataSource(MAIN_SHP)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32648)
    out_lyr = out_ds.CreateLayer("mainstem", srs, ogr.wkbMultiLineString, options=["ENCODING=UTF-8"])
    for fn, ft in [("river_name", ogr.OFTString), ("len_km", ogr.OFTReal), ("drop_m", ogr.OFTReal), ("slope_pm", ogr.OFTReal)]:
        out_lyr.CreateField(ogr.FieldDefn(fn, ft))
    feat = ogr.Feature(out_lyr.GetLayerDefn())
    feat.SetGeometry(main_line)
    feat.SetField("river_name", "龙溪河")
    feat.SetField("len_km", round(length_km, 2))
    feat.SetField("drop_m", round(drop_m, 2))
    feat.SetField("slope_pm", round(slope_weighted * 1000.0, 3))
    out_lyr.CreateFeature(feat)
    out_ds = None

    print(f"[2/3] 最长汇流路径与河道比降计算完成（共串联 {len(path_edges)} 条主干河段）：")
    print(f"      最长汇流路径 = {length_km:.2f} km (附件2参考 {REF_LENGTH_KM} km，偏差 {len_err:+.2f}%)")
    print(f"      源头高程 = {h_head:.1f} m -> 出口高程 = {h_outlet:.1f} m，总落差 = {drop_m:.1f} m")
    print(f"      首尾平均比降 = {slope_simple*1000:.3f}‰ | 加权平均比降 = {slope_weighted*1000:.3f}‰")
    print(f"      已导出主干流矢量：{MAIN_SHP}")

    # 3. 在你的 SAGA 流域边界内，逐像元叠置土地利用与土壤计算面积加权 CN 值
    mem_v = ogr.GetDriverByName("MEM").CreateDataSource("ws")
    vlyr = mem_v.CreateLayer("ws", srs, ogr.wkbPolygon)
    vf = ogr.Feature(vlyr.GetLayerDefn())
    vf.SetGeometry(ws_geom)
    vlyr.CreateFeature(vf)
    mask_ds = gdal.GetDriverByName("MEM").Create("", dem_ds.RasterXSize, dem_ds.RasterYSize, 1, gdal.GDT_Byte)
    mask_ds.SetGeoTransform(gt)
    mask_ds.SetProjection(dem_ds.GetProjection())
    gdal.RasterizeLayer(mask_ds, [1], vlyr, burn_values=[1])
    ws_mask = mask_ds.GetRasterBand(1).ReadAsArray() == 1

    xmin, ymax = gt[0], gt[3]
    xmax = xmin + dem_ds.RasterXSize * gt[1]
    ymin = ymax + dem_ds.RasterYSize * gt[5]
    warp_opts = gdal.WarpOptions(
        format="MEM", width=dem_ds.RasterXSize, height=dem_ds.RasterYSize,
        outputBounds=(xmin, ymin, xmax, ymax), dstSRS=dem_ds.GetProjection(),
        resampleAlg=gdal.GRA_NearestNeighbour,
    )
    lu_ds = gdal.Warp("", LANDUSE_TIF, options=warp_opts)
    lu_arr = lu_ds.GetRasterBand(1).ReadAsArray()
    soil_ds = gdal.Warp("", SOIL_TIF, options=warp_opts)
    soil_arr = soil_ds.GetRasterBand(1).ReadAsArray()
    lu_ds = None
    soil_ds = None

    cn_sum, px_tot = 0.0, 0
    rows = []
    for lu_id, lu_name in LANDUSE_MAP.items():
        for s_id, grp in SOIL_GROUP.items():
            cnt = int(np.count_nonzero(ws_mask & (lu_arr == lu_id) & (soil_arr == s_id)))
            if cnt > 0:
                cn_v = CN_TABLE[lu_id][grp]
                cn_sum += cnt * cn_v
                px_tot += cnt
                rows.append((cnt, lu_name, grp, cn_v))

    cn_ii = cn_sum / px_tot
    cn_i = (4.2 * cn_ii) / (10.0 - 0.058 * cn_ii)
    cn_iii = (23.0 * cn_ii) / (10.0 + 0.13 * cn_ii)

    print(f"[3/3] 面积加权 SCS-CN 值计算完成：")
    print(f"      CN (AMC-II 正常) = {cn_ii:.2f} | AMC-I (偏干) = {cn_i:.2f} | AMC-III (偏湿) = {cn_iii:.2f}")
    for cnt, lu_name, grp, cn_v in sorted(rows, reverse=True)[:5]:
        print(f"      - {lu_name:<12s} × 土壤组{grp}: 占比 {cnt/px_tot*100:5.2f}% -> CN={cn_v}")
    dem_ds = None


if __name__ == "__main__":
    main()
