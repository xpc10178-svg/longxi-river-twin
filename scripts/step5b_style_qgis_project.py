# -*- coding: utf-8 -*-
"""
任务 4.1：基于你导出的 qgis/longxi_qgis_layers.gpkg 生成带 OSM 底图、
三档分级设色 (<500 浅蓝 / 500-2000 深蓝 / >2000 红色)、标注与 Temporal Controller 的 QGIS 工程
"""

import os
from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsFillSymbol,
    QgsGraduatedSymbolRenderer,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsProject,
    QgsRasterLayer,
    QgsReferencedRectangle,
    QgsRendererRange,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    QgsVectorLayerTemporalProperties,
)
from qgis.PyQt.QtGui import QColor, QFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GPKG = os.path.join(BASE_DIR, "qgis", "longxi_qgis_layers.gpkg")
QGZ = os.path.join(BASE_DIR, "qgis", "longxi_visual.qgz")


def make_peakflow_renderer(field_name="peak_flow"):
    r1 = QgsRendererRange(0.0, 499.99, QgsLineSymbol.createSimple({"color": "#38bdf8", "width": "1.7"}), "< 500 m³/s（常态低水·浅蓝）")
    r2 = QgsRendererRange(500.0, 2000.0, QgsLineSymbol.createSimple({"color": "#1d4ed8", "width": "2.6"}), "500–2000 m³/s（中常洪水·深蓝）")
    r3 = QgsRendererRange(2000.01, 50000.0, QgsLineSymbol.createSimple({"color": "#dc2626", "width": "3.4"}), "> 2000 m³/s（高危大洪水·红色）")
    return QgsGraduatedSymbolRenderer(field_name, [r1, r2, r3])


def apply_label(layer, expr: str, size=10, color="#0f172a"):
    pal = QgsPalLayerSettings()
    pal.isExpression = True
    pal.fieldName = expr
    fmt = QgsTextFormat()
    fmt.setFont(QFont("Microsoft YaHei", size, QFont.Bold))
    fmt.setSize(size)
    fmt.setColor(QColor(color))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(1.2)
    buf.setColor(QColor("#ffffff"))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)


def main():
    qgs = QgsApplication([], False)
    qgs.initQgis()
    project = QgsProject.instance()
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
    project.setTitle("重庆龙溪河洪峰流量数字孪生系统（任务 4.1）")

    # 1. OpenStreetMap 底图（放最底）
    osm = QgsRasterLayer("type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0", "OpenStreetMap 底图", "wms")

    # 2. 流域边界
    ws = QgsVectorLayer(f"{GPKG}|layername=longxi_watershed", "龙溪河流域边界 (3447.58 km²)", "ogr")
    ws.renderer().setSymbol(QgsFillSymbol.createSimple({
        "color": "56,189,248,40",
        "outline_color": "14,116,144,235",
        "outline_width": "1.0",
        "outline_style": "dash",
    }))

    # 3. 支流水系
    trib = QgsVectorLayer(f"{GPKG}|layername=longxi_tributaries", "龙溪河支流水系", "ogr")
    trib.renderer().setSymbol(QgsLineSymbol.createSimple({"color": "125,211,252,185", "width": "0.5"}))

    # 4. 静态最新主干流
    ms = QgsVectorLayer(f"{GPKG}|layername=longxi_mainstem", "龙溪河主干流（实时洪峰）", "ogr")
    ms.setRenderer(make_peakflow_renderer("peak_flow"))
    apply_label(ms, "'龙溪河  ' || round(\"peak_flow\", 1) || ' m³/s'", size=10, color="#0c4a6e")

    # 5. Temporal Controller 72h 暴雨动态演进层
    tm = QgsVectorLayer(f"{GPKG}|layername=longxi_temporal_72h", "龙溪河72h演进动画（Temporal）", "ogr")
    tm.setRenderer(make_peakflow_renderer("peak_flow"))
    apply_label(tm, "'龙溪河 ' || round(\"peak_flow\", 1) || ' m³/s'", size=10, color="#1e3a8a")
    tp = tm.temporalProperties()
    tp.setIsActive(True)
    tp.setMode(QgsVectorLayerTemporalProperties.ModeFeatureDateTimeStartAndEndFromFields)
    tp.setStartField("start_time")
    tp.setEndField("end_time")

    # 6. 重庆水文测站
    st = QgsVectorLayer(f"{GPKG}|layername=longxi_stations", "重庆水文监测站", "ogr")
    st.renderer().setSymbol(QgsMarkerSymbol.createSimple({
        "name": "circle", "color": "#f59e0b", "outline_color": "#ffffff", "outline_width": "0.7", "size": "4.2",
    }))
    apply_label(st, "\"station_name\" || CASE WHEN \"flow_m3s\" IS NOT NULL THEN ' (' || round(\"flow_m3s\",1) || ' m³/s)' ELSE '' END", size=9, color="#9a3412")

    # 按自顶向下的图层顺序添加（最后添加的会显示在最上面，QGIS addMapLayer 默认插入顶部）
    for lyr in [osm, ws, trib, ms, tm, st]:
        if lyr.isValid():
            project.addMapLayer(lyr)

    # 设置打开工程时的默认视野为龙溪河流域范围
    ext = ws.extent()
    ext.scale(1.18)
    project.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(ext, project.crs()))

    project.write(QGZ)
    qgs.exitQgis()
    print("OK ->", QGZ)


if __name__ == "__main__":
    main()
