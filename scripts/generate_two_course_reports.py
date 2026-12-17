# -*- coding: utf-8 -*-
"""
生成两门课程的完整 Word 实践报告 (.docx)，自动嵌入全部高清实验截图与规范表格：
1. 《数字孪生流域》课程实践报告_龙溪河洪峰流量孪生系统.docx
2. 《智慧水利系统》课程实践报告_龙溪河洪峰流量孪生系统.docx
输出位置：桌面 + 项目 docs/ 目录
"""

import io
import os
import shutil

from PIL import Image as PILImage
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

DESKTOP = r"C:\Users\x\OneDrive\Desktop"
SHOT_DIR = os.path.join(DESKTOP, "数字孪生流域截图")
DOCS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
os.makedirs(DOCS_DIR, exist_ok=True)

NAVY = RGBColor(15, 56, 84)
TEAL = RGBColor(15, 118, 110)
INK = RGBColor(30, 41, 59)
MUTED = RGBColor(100, 116, 139)


def set_cell_shading(cell, fill_hex: str):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def set_table_borders(table, color="CBD5E1"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="0F766E"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def create_base_doc() -> Document:
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(2.4)
        sec.bottom_margin = Cm(2.4)
        sec.left_margin = Cm(2.6)
        sec.right_margin = Cm(2.6)

    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = INK
    normal.paragraph_format.line_spacing = 1.35
    normal.paragraph_format.space_after = Pt(5)
    return doc


def add_cover(doc: Document, course_name: str, report_title: str, subtitle: str, focus_note: str):
    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_top.paragraph_format.space_before = Pt(36)
    r = p_top.add_run(f"《{course_name}》课程实践报告")
    r.font.size = Pt(15)
    r.font.bold = True
    r.font.color.rgb = TEAL

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(18)
    p_title.paragraph_format.space_after = Pt(10)
    rt = p_title.add_run(report_title)
    rt.font.size = Pt(22)
    rt.font.bold = True
    rt.font.color.rgb = NAVY

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(26)
    rs = p_sub.add_run(subtitle)
    rs.font.size = Pt(11.5)
    rs.font.color.rgb = MUTED

    info_rows = [
        ("课程名称", f"《{course_name}》（智慧水利专业联合实践任务）"),
        ("分配河流", "重庆市龙溪河（附件2序号：17，河流编码：F4B00000000L）"),
        ("在线演示网址", "https://xpc10178-svg.github.io/longxi-river-twin/ （秒开主站）\nhttps://longxi-river-twin.onrender.com/ （全栈后端与 /docs 接口）"),
        ("开源代码仓库", "https://github.com/xpc10178-svg/longxi-river-twin"),
        ("报告侧重", focus_note),
        ("学生姓名 / 学号", "____________________ / ____________________"),
        ("完成日期", "2026 年 12 月 17 日"),
    ]
    tbl = doc.add_table(rows=len(info_rows), cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl, color="CBD5E1")
    for idx, (k, v) in enumerate(info_rows):
        row = tbl.rows[idx]
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Cm(4.2)
        c1.width = Cm(11.2)
        set_cell_shading(c0, "F1F5F9")
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(4)
        p0.paragraph_format.space_after = Pt(4)
        r0 = p0.add_run(k)
        r0.bold = True
        r0.font.size = Pt(10)
        r0.font.color.rgb = NAVY

        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(4)
        p1.paragraph_format.space_after = Pt(4)
        r1 = p1.add_run(v)
        r1.font.size = Pt(10)

    doc.add_page_break()


def add_h1(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.size = Pt(14.5)
    r.font.bold = True
    r.font.color.rgb = NAVY
    pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="0F766E"/></w:pBdr>')
    p._p.get_or_add_pPr().append(pBdr)
    return p


def add_h2(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.size = Pt(12)
    r.font.bold = True
    r.font.color.rgb = TEAL
    return p


def add_para(doc: Document, text: str, bold_prefix: str = ""):
    p = doc.add_paragraph()
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.color.rgb = NAVY
    p.add_run(text)
    return p


def add_bullet(doc: Document, bold_head: str, text: str):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    if bold_head:
        rb = p.add_run(bold_head)
        rb.bold = True
        rb.font.color.rgb = NAVY
    p.add_run(text)
    return p


def add_table(doc: Document, headers, rows):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        set_cell_shading(cell, "0F766E")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(255, 255, 255)

    for i, row_data in enumerate(rows):
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row_data):
            cell = tbl.rows[i + 1].cells[j]
            set_cell_shading(cell, bg)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            r = p.add_run(str(val))
            r.font.size = Pt(9.2)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(3)
    return tbl


def add_figure(doc: Document, filename: str, caption: str, width_cm: float = 14.5):
    fpath = os.path.join(SHOT_DIR, filename)
    if not os.path.exists(fpath):
        add_para(doc, f"（图缺失：{filename}）")
        return
    buf = io.BytesIO()
    with PILImage.open(fpath) as im:
        im.convert("RGB").save(buf, format="PNG")
    buf.seek(0)
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(2)
    p_img.paragraph_format.keep_with_next = True
    p_img.add_run().add_picture(buf, width=Cm(width_cm))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_after = Pt(8)
    rc = p_cap.add_run(caption)
    rc.font.size = Pt(9)
    rc.font.color.rgb = MUTED


def add_code_block(doc: Document, code: str):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.rows[0].cells[0]
    set_cell_shading(cell, "F1F5F9")
    set_table_borders(tbl, color="CBD5E1")
    p = cell.paragraphs[0]
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(code.strip())
    r.font.name = "Consolas"
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor(15, 23, 42)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


# =============================================================================
# 报告 1：《数字孪生流域》课程实践报告
# =============================================================================
def build_report_digital_twin_basin():
    doc = create_base_doc()
    add_cover(
        doc,
        course_name="数字孪生流域",
        report_title="重庆龙溪河洪峰流量数字孪生系统设计与实现",
        subtitle="基于公开空间数据、MSN 72小时预报与重庆水文实测数据的全链路流域孪生实践",
        focus_note="侧重数据采集完整性（25%）、产汇流洪峰计算与率定（35%）、QGIS时空可视化（25%）、演示与报告（15%）",
    )

    add_h1(doc, "一、实践目标与研究区概况")
    add_para(
        doc,
        "本实践围绕重庆市 37 条主要河流洪峰流量孪生系统建设任务，独立承担第 17 号河流——重庆龙溪河（官方编码 F4B00000000L）的“数据—模型—服务—前端”全链路数字孪生系统构建。系统整合 30 m DEM / 10 m 土地利用 / 250 m 土壤公开数据集、MSN 未来 72 小时逐小时天气预报爬取数据以及重庆水文实时水情数据，实现了从流域空间参数提取、SCS-CN 与纳什线性水库产汇流演进、±10% 参数扰动不确定性评估，到 QGIS 时空动画与 Web 交互式数字孪生云端上线的完整闭环。",
    )
    add_table(
        doc,
        ["基本属性", "龙溪河官方基准（渝水〔2018〕188号 附件2）", "说明与水文意义"],
        [
            ["河流编号 / 序号", "F4B00000000L / 第 17 号", "长江左岸（北岸）一级支流"],
            ["总流域面积", "3248.0 km²（重庆市境内 3244.0 km²）", "本次 DEM 流域提取误差核验基准（红线 ≤15%）"],
            ["河流总长", "238.0 km", "本次最长汇流路径提取核验基准（红线 ≤15%）"],
            ["流经行政区县", "梁平区（801 km²）、垫江县（1495 km²）、长寿区（663 km²）", "干流由东北向西南汇入长江"],
            ["控制性水利工程", "狮子滩水库（长寿湖，总库容 10.27 亿 m³）", "全流域梯级开发龙头水库，对下游洪水具显著调蓄作用"],
            ["水文多年特征", "多年平均流量约 54 m³/s，年径流量约 15.5 亿 m³", "亚热带季风区暴雨洪水特征明显"],
        ],
    )

    add_h1(doc, "二、数据采集与流域空间建模（阶段一 · 权重 25%）")
    add_h2(doc, "2.1 基于 30m DEM 与 QGIS SAGA 的流域边界提取及排错核验")
    add_para(
        doc,
        "研究采用统一投影坐标系 WGS 84 / UTM Zone 48N（EPSG:32648）下的 30 m 分辨率 DEM（longxihe1.tif），在 QGIS 3.44 中通过 SAGA Next Gen 工具链完成流域提取：首先执行 Fill Sinks XXL (Wang & Liu)（最小坡度 0.01°）消除人工洼地，再通过 Channel Network and Drainage Basins（河网阶数阈值 Threshold = 6）生成矢量河网 saga_channels.shp 与子汇水区 saga_basins.shp。",
    )
    add_para(
        doc,
        "首次直接融合整幅 DEM 范围内的全部子汇水区时，经字段计算器算得面积为 4699.39 km²，较附件 2 参考值（3248.0 km²）偏大 +44.69%，超过任务书规定的 15% 偏差红线。排查发现，原始裁剪 DEM 边界包含东北（梁平外围）与西南（长寿西侧）多处流向龙溪河干流以外的周边小沟谷。据此，精确定位龙溪河入长江口主干流像元坐标（X = 702765.0 m, Y = 3293895.0 m），改用 SAGA Upslope Area（Deterministic 8 单流向算法）严格追踪主出口以上集水区，再经栅格转矢量（Polygonize）、区域统计（Zonal Statistics）与字段计算器复算，面积精准收敛至 3447.58 km²（相对偏差 +6.14%），且与前期 QSWAT+（TauDEM）提取结果（3452.09 km²）仅差 0.13%，完成了双水文算法交叉验证。",
        bold_prefix="偏差超限排查与修正（关键亮点）：",
    )
    add_figure(doc, "01_任务1.1_SAGA提取龙溪河河网与DEM.jpg", "图 1  QGIS 中 SAGA 提取的龙溪河 30m 填洼地形与完整水系河网")
    add_figure(doc, "02_任务1.1_流域边界与面积高程属性表.jpg", "图 2  SAGA Upslope Area 精准切分后的龙溪河汇水边界及 QGIS 属性表统计结果（3447.583 km²，平均高程 452.47 m）")

    add_para(
        doc,
        "随后在 QGIS 中用最终边界裁剪出流域内部河网（longxi_saga_channels.shp），并编写 Python 拓扑追踪脚本 scripts/step1_calc_slope_and_cn.py 沿 NODE_A → NODE_B 河段链条动态规划搜索最长汇流路径，同时在龙溪河边界内逐像元叠置 ESA WorldCover 10 m 土地利用与 SoilGrids 250 m 土壤水文组（HYDGRP B/C），按 USDA TR-55 标准查表计算面积加权 SCS-CN 值。",
    )
    add_table(
        doc,
        ["流域形态与下垫面参数", "SAGA 实测计算值", "附件2官方参考值", "相对偏差", "核验结论"],
        [
            ["总流域面积 (km²)", "3447.58", "3248.0", "+6.14%", "通过（≤15%）"],
            ["最长汇流路径长度 (km)", "215.56", "238.0", "-9.43%", "通过（≤15%）"],
            ["流域平均高程 (m)", "452.47（范围 135–1176 m）", "—", "—", "东北高、西南低"],
            ["主干流总落差 / 比降", "509.0 m（651→142 m）/ 加权 2.009‰", "—", "—", "首尾比降 2.361‰"],
            ["面积加权 SCS-CN (AMC-II)", "70.01（AMC-I 49.51 / AMC-III 84.30）", "—", "—", "林地组B 45.4%、耕地组B 25.2%"],
        ],
    )
    add_figure(doc, "03_任务1.1_最长汇流路径比降与CN值计算.jpg", "图 3  基于 SAGA 河网拓扑的最长汇流路径、河道比降与面积加权 SCS-CN 值终端运行结果")

    add_h2(doc, "2.2 MSN 72 小时逐小时天气预报爬虫与实时自动更新（任务 1.2）")
    add_para(
        doc,
        "针对龙溪河流域狭长、南北跨度近 100 km 的空间特征，系统一方面编写了独立爬虫脚本 scripts/step2_crawl_msn.py，另一方面进一步封装了云端可复用的实时抓取模块 model/weather_fetcher.py（随 Docker 一并部署），并发抓取上游和林（梁平区）、中游普顺仁合（垫江县）、下游但渡（长寿区）及入江口 4 个控制点的 MSN 天气逐小时 JSON 接口（支持 api.msn.cn 与 api.msn.com 自动回退，约 1 秒完成 4 站 × 72 h = 288 条抓取）。接口完整解析北京时间（UTC+8）时间戳、降雨量（mm）、降雨概率（%）、气温（℃）、相对湿度（%）、风速（km/h）与天气状况，同步输出 data/msn_forecast_龙溪河.csv、面积加权（0.25 / 0.35 / 0.25 / 0.15）面雨量 data/msn_forecast_basin_72h.csv，并通过单事务原子替换写入 SQLite weather_forecasts 表（避免新旧日期预报混杂）。系统已实现 30 分钟过期自动刷新、后台/前端定时轮询与页面一键手动刷新，确保任何时刻访问看到的均为最新未来 72 小时预报（2026-12-17 17:43 线上实测时段：2026-12-17 18:00 至 2026-12-20 17:00，流域面平均累计雨量 9.37 mm）。",
    )
    add_figure(doc, "04_任务1.2_MSN72小时天气爬虫运行结果.png", "图 4  龙溪河 MSN 72 小时逐小时天气预报爬虫运行成功截图（4 站 × 72 小时 = 288 条）")

    add_h2(doc, "2.3 重庆水文实测水情获取与 SQLite 五表入库（任务 1.3）")
    add_para(
        doc,
        "通过“重庆水文”官方微信公众号实时水情平台（cqsw.slj.cq.gov.cn），实地采集龙溪河干流从上游到下游 4 个真实监测站（梁平和林站、垫江普顺仁合站、垫江普顺新桥站、长寿但渡控制站）共 24 条实测水位、流量与水势记录，汇总如下并随流域参数、测站表与 MSN 预报数据统一写入规范化五表 SQLite 数据库 db/longxi_twin.db：",
    )
    add_table(
        doc,
        ["站点编码", "站名", "区县 / 站类", "警戒 / 保证水位 (m)", "实测代表水位 (m)", "实测流量与洪水特征 (m³/s)"],
        [
            ["CQ_LX_HL", "和林", "梁平区 / 河道水文站", "432.00 / 432.50", "427.57（12-10 22时）", "常态 4.24；12-09 单峰实测洪峰 13.70（基流 2.40）"],
            ["CQ_LX_PSRH", "普顺仁合", "垫江县 / 河道水位站", "411.93 / 412.70", "409.58（12-10 22时）", "中游水位控制站，水势平稳（低于警戒 2.35 m）"],
            ["CQ_LX_PSXQ", "普顺（新桥）", "垫江县 / 河道水位站", "412.15 / 412.94", "408.61（12-10 22时）", "中游辅助水位站，低于警戒 3.54 m"],
            ["CQ_LX_DD", "但渡", "长寿区 / 河道水文站", "220.62 / 220.92", "216.33（12-10 22时）", "实时基流 48.3；近十日波动 30.2–58.5（峰值 58.5）"],
        ],
    )
    add_figure(doc, "05_任务1.3_Navicat查看SQLite五表结构.jpg", "图 5  Navicat Premium 15 连接并验证 SQLite 五表数据库（longxi_twin.db）")

    add_h1(doc, "三、洪峰流量产汇流孪生计算与不确定性分析（阶段二 · 权重 35%）")
    add_h2(doc, "3.1 产汇流模型物理构建")
    add_bullet(doc, "产流计算（SCS-CN 累计径流深差分法）：", "基于流域面积加权 CN = 70.01，计算潜在最大滞蓄量 S = 25400/CN - 254 = 108.81 mm；结合重庆亚热带湿润丘陵流域特征取初损比 λ = 0.05（Ia = 5.44 mm），对逐小时累计雨量 P(t) 计算累计径流深 Q_cum(t) = (P(t) - Ia)² / (P(t) - Ia + S)，差分得到逐小时净雨 R(t)。")
    add_bullet(doc, "汇流计算（纳什 3 级线性水库串联法）：", "按龙溪河实测面积 A = 3447.58 km² 将小时净雨换算为断面入流 I(t) = R(t) × A / 3.6（m³/s），经 n = 3 级单级滞时为 K 的线性水库严格水量守恒解析递推 O_j(t) = O_j(t-1)·exp(-Δt/K) + I_j(t)·(1 - exp(-Δt/K))，最终叠加但渡控制站实测基流 Q_base = 48.3 m³/s 输出未来 72 小时流量过程线。")
    add_bullet(doc, "±10% 双参数组合扰动不确定性分析：", "对产流参数 CN（0.9×CN、1.0×CN、1.1×CN）与汇流滞时 K（0.9×K、1.0×K、1.1×K）实施 3×3 = 9 组组合扰动，取 9 组模拟洪峰的包络上下界作为洪峰流量置信区间 [ci_lower, ci_upper]。")

    add_h2(doc, "3.2 实测洪水率定、多情景推演与偏差来源分析")
    add_para(
        doc,
        "利用重庆水文上游和林站 2026-12-09 实测单峰过程（基流 2.40 m³/s、实测洪峰 13.70 m³/s）对汇流滞时参数进行网格寻优率定：当上游率定滞时 K = 11.5 h 时，模拟洪峰为 13.48 m³/s，相对误差仅为 1.61%（远优于 ≤10% 的优秀等级标准）。结合全流域尺度与狮子滩水库调蓄特性确定全流域基准滞时 K = 10.5 h（总滞时 nK = 31.5 h），对三类代表情景开展孪生推演并持久化写入 forecast_runs 表：",
    )
    add_table(
        doc,
        ["计算情景", "72h 流域面雨量 (mm)", "CN / 滞时 K (h)", "预报洪峰 (m³/s)", "±10% 置信区间 (m³/s)", "预警等级"],
        [
            ["2024年7月汛期复盘 (ERA5-Land 72h)", "74.98", "76.00 / 10.5", "655.12", "[489.78, 890.82]", "中常洪水 (500–2000)"],
            ["24h 100mm 典型暴雨预警推演", "100.00", "75.00 / 10.5", "1295.81", "[961.35, 1748.92]", "中常洪水 (500–2000)"],
            ["MSN 未来 72h 实时预报（12-17 实测，每30分钟自动更新）", "9.37", "70.01 / 10.5", "51.51", "[48.83, 57.73]", "常态低水 (<500)"],
        ],
    )
    add_figure(doc, "06_任务2.1_产汇流模型率定与情景入库.jpg", "图 6  和林站实测洪峰率定（误差 1.61%）及三类情景孪生计算写入 SQLite 运行截图")
    add_figure(doc, "07_任务2.2_PyCharm单元测试pytest全部通过.jpg", "图 7  peakflow_model.py 输入校验与边界条件单元测试（pytest 11 passed）")

    add_para(doc, "1）降雨空间非均匀性：当前采用 4 个控制站面积加权面雨量概化 3447.58 km² 流域，局地强对流暴雨中心雨强可能显著高于面平均；2）狮子滩水库人工调度影响：中下游长寿湖总库容达 10.27 亿 m³，汛期拦洪削峰与枯期发电放水（如图中但渡站 30.2–58.5 m³/s 的日内波浪）会改变天然产汇流峰形；3）前期土壤含水量（AMC）动态演进：冬季枯水期土壤偏干（AMC-I~II）而主汛期连续降雨期偏湿（AMC-II~III），后续可耦合前期 5 日实测雨量动态修正 CN 值。", bold_prefix="偏差来源分析：")

    add_h1(doc, "四、QGIS 时空可视化与 Web 数字孪生前端（阶段四 · 权重 25%）")
    add_h2(doc, "4.1 QGIS 工程分级设色与 Temporal Controller 时间轴")
    add_para(
        doc,
        "通过 scripts/step5_export_qgis_temporal.py 与 step5b_style_qgis_project.py 将流域边界、支流、主干流、5 个水文站及 72 小时时空主干流打包为 qgis/longxi_qgis_layers.gpkg 与 qgis/longxi_visual.qgz。在 QGIS 中叠加 OpenStreetMap 底图，严格按任务要求配置 peak_flow 三档分级设色（<500 m³/s 浅蓝、500–2000 m³/s 深蓝、>2000 m³/s 红色）与中文标注，并在时空主干流图层启用 Temporal 属性（绑定 start_time / end_time），打开 Temporal Controller（步长 1 小时）即可逐小时动态播放龙溪河洪峰演进变色动画。",
    )
    add_figure(doc, "09_任务4.1_QGIS分级设色与时间管理器.png", "图 8  QGIS 工程分级设色、测站标注与 Temporal Controller 72 小时动态演进界面")

    add_h2(doc, "4.2 新版全屏级数字孪生智控平台与多维交互")
    add_para(
        doc,
        "在 Leaflet 矢量图层架构之上，系统深度融合 GitHub 开源前端与空间制图设计规范（impeccable、frontend-design、dashboard-design、echarts-viz、maplibre-cartography、web-design-guidelines 等），使用 Apache ECharts 5 与本地离线打包资源，全新重构为满屏级「龙溪河数字孪生智控平台」，并实现 GitHub Pages 静态秒开（https://xpc10178-svg.github.io/longxi-river-twin/）与 Render 容器云端全栈服务（https://longxi-river-twin.onrender.com/）双入口 24 小时在线部署。平台采用暗夜水文 / 浅色高德双主题与三工作区 App-Shell 架构：",
    )
    add_bullet(doc, "工作区一（GIS 态势与演进）：", "首屏集成 5 项核心指标条、三底图切换（暗夜水文 / 浅色高德 / 高德卫星影像）、6 断面一键飞行巡航、悬浮磨砂遥测 HUD、72h 多倍速演进播放器（1x/2x/4x + 一键「暴雨涨水演示」）、5 组暴雨情景触发与梁平/垫江/长寿沿岸预警，底部全宽 ECharts 双轴过程线同步展示 ±10% 置信包络阴影带与 500/2000 m³/s 预警参考线。")
    add_bullet(doc, "工作区二（暴雨推演与水库调度）：", "提供交互式自定义暴雨设计器（总雨量 20–300 mm、历时 6–48 h、4 种雨型及柱图点击直调且严格总量守恒）、狮子滩水库（10.27 亿 m³）削峰调蓄推演模拟器（实时计算削峰量、削峰率与最大拦蓄洪量）以及 2–4 情景同屏叠加对比分析。")
    add_bullet(doc, "工作区三（水情气象与敏感性诊断）：", "集成重庆水文 4 大实测站水位安全余量看板、MSN 4 站 72h 多要素气象对比矩阵（雨量 / 降水概率 / 气温 / 湿度 / 风速）、5×5 SCS-CN × 滞时 K 参数敏感性热力图、和林站 1.61% 率定档案，以及可筛选、可一键「加载演进」回放与导出 CSV/JSON 简报的数据台账。")
    add_figure(doc, "10_任务4.3_新版前端_GIS态势与72h演进大屏.png", "图 9  新版龙溪河数字孪生智控平台首屏（GIS 态势大屏、72h 暴雨涨水演进、沿岸预警与双轴置信带过程线）")
    add_figure(doc, "11_任务4.3_新版前端_暴雨设计与水库削峰工坊.png", "图 10  暴雨推演与水库调度工坊（自定义暴雨设计器、狮子滩水库削峰调蓄与多情景叠加对比）")
    add_figure(doc, "15_任务4.3_新版前端_水情气象与敏感性诊断.png", "图 11  水情气象与敏感性诊断中心（4 站水位安全余量、MSN 72h 气象矩阵、5×5 参数敏感性热力图与数据台账）")

    add_h1(doc, "五、演示脚本、成果总结与学术诚信声明（权重 15%）")
    add_para(doc, "答辩或录屏时可按以下 3 分钟节奏流畅展示系统全部亮点：", bold_prefix="3 分钟演示分镜脚本：")
    add_bullet(doc, "0:00–0:45（数据与流域建模）：", "展示 QGIS 中 SAGA 提取的龙溪河边界与 3447.58 km²（+6.14%）核验结果、Temporal Controller 播放河道由浅蓝变深蓝动画，并展示 Navicat 中的 5 张规范化 SQLite 表。")
    add_bullet(doc, "0:45–1:30（模型与 API）：", "展示 PyCharm 中和林站 1.61% 率定误差与 15 项 pytest 全绿通过，打开云端 /docs 接口文档展示 7 大 REST 端点（含自动过期刷新的多站气象矩阵、实时刷新接口与 5×5 参数敏感性曲面）与 400/404 校验。")
    add_bullet(doc, "1:30–3:00（新版三工作区数字孪生平台与公网访问）：", "打开秒开公网网址 https://xpc10178-svg.github.io/longxi-river-twin/（备用全栈入口 https://longxi-river-twin.onrender.com/v2/），在「GIS 态势与演进」演示 6 断面飞行巡航、暗夜/浅色/卫星底图切换与「暴雨涨水演示」四重联动 → 切入「暴雨推演与水库调度」现场调整自定义暴雨与狮子滩水库削峰率 → 切入「水情气象与敏感性诊断」展示 4 站水位余量、MSN 气象曲线、5×5 参数热力图与 CSV 简报导出，最后打开 Archify 架构图收尾。")
    add_para(
        doc,
        "本人郑重承诺：本系统围绕重庆市龙溪河（F4B00000000L）独立完成 SAGA 流域提取、MSN 爬虫开发、重庆水文实测采集、SQLite 五表建库、SCS-CN 与纳什线性水库模型率定、FastAPI 服务封装、QGIS 符号化时间轴及前端二次开发全部工作，未与同水系同学共享率定参数、API 代码或前端修改逻辑。",
        bold_prefix="学术诚信声明：",
    )

    out_desktop = os.path.join(DESKTOP, "《数字孪生流域》课程实践报告_龙溪河洪峰流量孪生系统.docx")
    doc.save(out_desktop)
    shutil.copy2(out_desktop, os.path.join(DOCS_DIR, os.path.basename(out_desktop)))
    print("Generated Report 1 ->", out_desktop)


# =============================================================================
# 报告 2：《智慧水利系统》课程实践报告
# =============================================================================
def build_report_smart_water_system():
    doc = create_base_doc()
    add_cover(
        doc,
        course_name="智慧水利系统",
        report_title="重庆龙溪河洪峰流量孪生系统软件架构与工程实现",
        subtitle="五表 SQLite 数据库、可复用产汇流模型模块、FastAPI 服务层与 Leaflet 前端集成开发报告",
        focus_note="侧重数据库设计（15%）、模型封装与单测（20%）、API 服务（20%）、前端集成与容错（20%）、系统文档（15%）、Git规范（10%）",
    )

    add_h1(doc, "一、系统总体架构与技术选型（系统文档质量 · 15%）")
    add_para(
        doc,
        "本系统面向重庆市龙溪河（F4B00000000L）洪峰预报业务，采用清晰解耦的“数据采集与存储层—产汇流模型层—FastAPI 服务层—GIS 与 Web 交互前端层”四层架构，并利用 Archify 架构可视化引擎生成了通过自动化与浏览器双重门禁校验的交互式架构图（web/architecture.html）。后端以轻量级 Python 3.13 + FastAPI + SQLite 实现零外部数据库运维部署，前端基于 Leaflet 矢量地图引擎实现在线实时联调与断网离线容错双模式运行，并通过 Docker 容器化发布至 Render 云端实现 24 小时公网服务。",
    )
    add_figure(doc, "12_任务4.3_Archify可交互系统架构图.png", "图 1  基于 Archify 生成的龙溪河洪峰流量数字孪生系统四层可交互架构图")

    add_h1(doc, "二、五表规范化数据库设计（数据库设计 · 15%）")
    add_para(
        doc,
        "严格按照课程“五表齐备、主外键与约束合理”优秀标准，在 db/schema.sql 中设计并实现 5 张核心业务表，强制启用 PRAGMA foreign_keys = ON，对全部外键配置 ON UPDATE CASCADE / ON DELETE RESTRICT，并对经纬度、面积、CN 值、降雨量、预见期、洪峰与置信区间下上界顺序（ci_upper >= ci_lower）施加数据库级 CHECK 约束与复合唯一键（UNIQUE），从底层杜绝脏数据入库。",
    )
    add_table(
        doc,
        ["数据表名", "主键 / 外键", "核心字段与业务约束", "当前记录数"],
        [
            ["river_reaches", "PK: river_id", "河流编码、名称、提取/参考河长与面积、平均高程、比降、CN(0,100]、基流、主干流 WKT", "1 条（龙溪河）"],
            ["stations", "PK: station_id\nFK: river_id", "测站名称、WGS84 经纬度 CHECK、高程、站类 ENUM CHECK、区县、警戒/保证水位", "5 条（4 实测站+出口）"],
            ["flow_observations", "PK: obs_id (AI)\nFK: station_id, river_id", "观测时间、水位、非负流量、水势、超警戒值；UNIQUE(station_id, obs_time)", "24 条（重庆水文）"],
            ["weather_forecasts", "PK: forecast_id (AI)\nFK: river_id, station_id", "抓取/预报时间、预见期(1..240)、雨量(>=0)、降雨概率(0..100)、气温、湿度、风速（单事务原子替换）", "288 条（MSN 72h 实时）"],
            ["forecast_runs", "PK: run_id (AI)\nFK: river_id", "运行时间、peak_flow、peak_time、ci_lower、ci_upper(>=ci_lower)、CN、滞时K、model_version、过程线 JSON", "7 条（多情景+API）"],
        ],
    )
    add_figure(doc, "13_任务1.3_五表数据库ER图.png", "图 2  SQLite 五表数据库实体关系（ER）图（源文件同步保存于 docs/er_diagram.drawio）")
    add_figure(doc, "05_任务1.3_Navicat查看SQLite五表结构.jpg", "图 3  Navicat Premium 15 连接并检验 db/longxi_twin.db 五张表结构")

    add_h1(doc, "三、产汇流模型模块封装与单元测试（模型模块封装 · 20%）")
    add_h2(doc, "3.1 模块类设计与输入防御机制")
    add_para(
        doc,
        "核心算法独立封装于 model/peakflow_model.py，对外暴露冻结配置数据类 BasinConfig、结构化结果对象 ForecastResult、核心引擎类 PeakFlowModel 以及数据库读写函数 load_basin_config_from_db / load_latest_msn_rainfall / save_run_to_db。模块内置严格输入校验：在构造期与预测期均对流域面积（>0）、CN 范围（(0, 100]）、滞时 K（>0）、基流（>=0）、降雨序列（非空、无 None/bool/NaN/Inf、无负值）及时间戳对齐长度进行防御式校验，任何非法输入均抛出带明确中文诊断信息的 ValueError。",
    )
    add_h2(doc, "3.2 单元测试套件与入库 SQL 核验")
    add_para(
        doc,
        "在 tests/test_peakflow_model.py 中编写了覆盖 11 个测试例的 pytest 自动化套件（正常暴雨过程与 9 组扰动单调性、全零降雨基流守恒边界、4 组非法 CN 拦截、4 组非法降雨拦截、临时 SQLite 持久化闭环），全部 11 项均以 0.10 s 通过；并编写 db/verify_runs.sql 在 Navicat 中联表核验五表计数及异常置信区间记录数（invalid_rows = 0）。",
    )
    add_figure(doc, "06_任务2.1_产汇流模型率定与情景入库.jpg", "图 4  和林站率定（误差 1.61%）及三类情景计算结果持久化写入 forecast_runs")
    add_figure(doc, "07_任务2.2_PyCharm单元测试pytest全部通过.jpg", "图 5  PyCharm 终端运行 pytest -v 单元测试全绿通过")

    add_h1(doc, "四、FastAPI 服务层设计与接口测试（API 服务实现 · 20%）")
    add_para(
        doc,
        "在 api/app.py 中基于 FastAPI 0.166 + Uvicorn 0.56 实现 RESTful HTTP 服务，开启 CORSMiddleware 允许跨源访问，并重写 RequestValidationError 与全局 Exception 处理器，严格将参数类型/校验失败统一映射为 HTTP 400 Bad Request、资源缺失映射为 404 Not Found、内部异常映射为 500 Internal Server Error，同时自动导出 OpenAPI 3.1 规范（docs/openapi.json）与接口文档（docs/api.md）。",
    )
    add_table(
        doc,
        ["端点", "方法", "核心功能与返回结构", "错误码覆盖"],
        [
            ["/api/health", "GET", "检测数据库连通性、河流数、运行记录数与服务器时间，驱动前端在线/离线徽标", "200 / 500"],
            ["/api/rivers", "GET", "返回龙溪河形态参数、5 个监测站坐标及最新 forecast_runs 洪峰、置信区间与过程线", "200 / 500"],
            ["/api/rivers/{river_id}/history", "GET", "联表返回历史孪生计算记录与重庆水文实测水情列表（支持 limit 1–200 分页）", "200 / 400 / 404"],
            ["/api/rivers/{river_id}/weather", "GET", "按监测站聚合返回 4 站 72h MSN 逐小时气象矩阵与 fetch_time；超过 30 分钟自动触发实时抓取更新", "200 / 400 / 404"],
            ["/api/rivers/{river_id}/weather/refresh", "POST", "立即并发从 MSN（.cn/.com 回退）实时拉取未来 72h 预报并原子入库，支持 recompute=true 顺带重算洪峰", "200 / 400 / 404 / 502"],
            ["/api/peakflow", "POST", "接收 5 组预设情景或自定义降雨/CN/K，调用 PeakFlowModel 实时计算并写入 SQLite 返回完整过程线", "200 / 400 / 404 / 500"],
            ["/api/sensitivity", "POST", "基于 PeakFlowModel 计算 5×5 SCS-CN × 滞时 K 参数敏感性曲面矩阵用于前端热力图诊断", "200 / 400 / 404"],
        ],
    )
    add_code_block(
        doc,
        """# 自动化接口测试 tests/test_api.py + 模型单测全量执行：15 passed in 0.59s
# 代表性 curl 验证命令：
curl.exe -s https://longxi-river-twin.onrender.com/api/health
curl.exe -s https://longxi-river-twin.onrender.com/api/rivers
curl.exe -s https://longxi-river-twin.onrender.com/api/rivers/F4B00000000L/weather
curl.exe -X POST https://longxi-river-twin.onrender.com/api/rivers/F4B00000000L/weather/refresh -H "Content-Type: application/json" -d "{}"
curl.exe -X POST https://longxi-river-twin.onrender.com/api/peakflow -H "Content-Type: application/json" -d "{\\"river_id\\":\\"F4B00000000L\\",\\"scenario_name\\":\\"design_storm_100mm\\"}"
curl.exe -X POST https://longxi-river-twin.onrender.com/api/sensitivity -H "Content-Type: application/json" -d "{\\"river_id\\":\\"F4B00000000L\\",\\"scenario_name\\":\\"design_storm_100mm\\"}"
curl.exe -i -X POST https://longxi-river-twin.onrender.com/api/peakflow -H "Content-Type: application/json" -d "{\\"river_id\\":\\"F4B00000000L\\",\\"cn\\":150}"   # -> HTTP 400
curl.exe -i https://longxi-river-twin.onrender.com/api/rivers/NOT_EXISTS/history   # -> HTTP 404""",
    )
    add_figure(doc, "08_任务3.2_FastAPI_Swagger接口文档.png", "图 6  FastAPI 自动生成的 Swagger 交互式接口文档与 7 大 REST 端点测试界面")

    add_h1(doc, "五、Web 前端模块化重构集成与离线容错机制（前端集成与交互 · 20%）")
    add_para(
        doc,
        "前端保留离线矢量图层脚本（web/js/longxi_layers.js）并内置数据库离线快照（web/js/snapshot.js）与本地化打包的 Apache ECharts 5 / Leaflet 1.9.4 资源，按职责解耦为 model.js（水文产汇流与调蓄引擎）、map.js（GIS 制图与洪水波演进）、app.js（三工作区状态与图表控制）三个核心模块，实现在线实时联调与断网全功能离线计算的双模式无感降级：",
    )
    add_table(
        doc,
        ["前端模块与核心能力", "工程化功能实现说明", "对接 API / 容错机制"],
        [
            ["web/js/model.js", "前端镜像 SCS-CN + 3 级纳什水库、±10% 置信包络、5×5 敏感性、4 雨型自定义暴雨（400 组总量守恒测试通过）与狮子滩水库削峰算法", "纯前端水文内核，断网时无缝接管推演与导出"],
            ["web/js/map.js", "暗夜/浅色/卫星三底图切换、SAGA 流域/支流/主干流/测站图层管理、6 断面一键飞行巡航及 72h 降雨云层与洪水波动态演进", "消费 window.LONGXI_LAYERS，支持离线直开渲染"],
            ["web/js/app.js · GIS 态势工作区", "5 项 KPI、遥测 HUD、1x/2x/4x 播放器与「暴雨涨水演示」、5 情景触发与 ECharts 双轴过程线（含 ±10% 置信阴影带与扫描游标）", "GET /api/health + /api/rivers + POST /api/peakflow"],
            ["web/js/app.js · 推演与诊断工作区", "自定义暴雨可点击直调柱图、狮子滩水库削峰对比、2–4 情景叠加、4 站水位安全余量、MSN 72h 气象矩阵、5×5 热力图与 CSV/JSON 导出", "GET /api/rivers/{id}/weather + POST /api/sensitivity"],
            ["离线容错与实时同步", "请求失败自动展示顶部非阻塞提示条并降级本地快照与模型；在线时每 30 分钟自动同步 MSN 实时气象，并提供顶栏与诊断卡双处一键刷新按钮", "POST /api/rivers/{id}/weather/refresh；通过 0 报错验证"],
        ],
    )
    add_figure(doc, "10_任务4.3_新版前端_GIS态势与72h演进大屏.png", "图 7  新版前后端联调在线状态下的 GIS 态势与 72h 演进指挥大屏")
    add_figure(doc, "11_任务4.3_新版前端_暴雨设计与水库削峰工坊.png", "图 8  新版暴雨推演、狮子滩水库削峰调蓄与多情景叠加对比工作区")
    add_figure(doc, "15_任务4.3_新版前端_水情气象与敏感性诊断.png", "图 9  新版水情安全余量、MSN 多站气象矩阵、5×5 参数敏感性热力图与数据台账")
    add_figure(doc, "14_任务4.3_后端离线容错模式.png", "图 10  后端不可达时的离线容错模式（顶部非阻塞提示条 + 本地快照与本地水文模型照常可用）")

    add_h1(doc, "六、Git 工程规范、复现部署与云端上线（Git 与工程规范 · 10%）")
    add_para(
        doc,
        "项目按职责划分为 data/、db/、model/、api/、tests/、scripts/、qgis/、web/、docs/ 九大模块，配置 .gitignore 屏蔽大型中间栅格与缓存文件，保持清晰的 Conventional Commits 提交历史，完整源码已托管于 GitHub（https://github.com/xpc10178-svg/longxi-river-twin）。",
    )
    add_bullet(doc, "本地一键复现：", "仓库根目录提供 README.md、requirements.txt 与 Windows 双击启动脚本 启动龙溪河孪生系统.bat，执行 pip install -r requirements.txt 后双击即可启动 8088 端口服务并自动打开浏览器。")
    add_bullet(doc, "Docker 容器化与双入口 24 小时云端上线：", "编写多阶段轻量 Dockerfile（python:3.12-slim）与 render.yaml 部署至 Render 云端平台（https://longxi-river-twin.onrender.com/，提供全栈 API、SQLite 存储与 /docs 文档），同时配置 GitHub Actions 自动发布流水线（.github/workflows/pages.yml）将静态前端同步部署至 GitHub Pages（https://xpc10178-svg.github.io/longxi-river-twin/），实现 0 秒秒开永不休眠且自动跨站对接云端后端的工程级交付。")
    add_para(
        doc,
        "声明：本工程数据库脚本、模型模块、单元测试、FastAPI 接口、Docker 部署配置及前端全部 HTML/CSS/JS 二次开发代码均由本人围绕龙溪河独立完成并实测通过，严守课程学术诚信规范。",
        bold_prefix="学术诚信声明：",
    )

    out_desktop = os.path.join(DESKTOP, "《智慧水利系统》课程实践报告_龙溪河洪峰流量孪生系统.docx")
    doc.save(out_desktop)
    shutil.copy2(out_desktop, os.path.join(DOCS_DIR, os.path.basename(out_desktop)))
    print("Generated Report 2 ->", out_desktop)


if __name__ == "__main__":
    build_report_digital_twin_basin()
    build_report_smart_water_system()
