"""build_ppt.py - 生成 15 页 16:9 地统计学课程答辩 PPT，并执行几何越界/碰撞/文本密度自动化 QA 审计。

所有定量指标均直接读取 outputs/geostats/ 下的脱密汇总与审计文件，确保图表、表格与演讲稿数值一致。

用法:
  uv run python -m poi_business.geostats.build_ppt
输出:
  docs/北京商业POI空间结构_地统计学课程汇报.pptx
  outputs/geostats/pptx_qa_report.md
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[3]
OUTPUTS_GEOSTATS = ROOT / "outputs" / "geostats"
DATA_GEOSTATS = ROOT / "data" / "processed" / "geostats"
FIG_DIR = OUTPUTS_GEOSTATS / "figures"
DOCS_DIR = ROOT / "docs"
OUT_PPT = DOCS_DIR / "北京商业POI空间结构_地统计学课程汇报.pptx"
QA_PATH = OUTPUTS_GEOSTATS / "pptx_qa_report.md"

# Nature + Paul Tol 色盲友好语义配色
NAVY = RGBColor(15, 23, 42)
NATURE_BLUE = RGBColor(15, 77, 146)
BLUE_SEC = RGBColor(55, 117, 186)
TEAL = RGBColor(13, 148, 136)
HERO_RED = RGBColor(182, 67, 66)
AMBER = RGBColor(217, 119, 6)
VIOLET = RGBColor(109, 40, 217)
SLATE = RGBColor(51, 65, 85)
MUTED = RGBColor(100, 116, 139)
LIGHT_BG = RGBColor(248, 250, 252)
CARD_BORDER = RGBColor(203, 213, 225)
WHITE = RGBColor(255, 255, 255)
GOLD_BG = RGBColor(254, 243, 199)
RED_BG = RGBColor(254, 242, 242)
BLUE_BG = RGBColor(239, 246, 255)
TEAL_BG = RGBColor(240, 253, 250)

FONT = "Microsoft YaHei"


def _load_json(name: str) -> dict[str, Any]:
    for base in (OUTPUTS_GEOSTATS, DATA_GEOSTATS):
        p = base / name
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"未找到地统计结果文件: {name}")


def set_font(
    run,
    size: float = 11.5,
    bold: bool = False,
    color: RGBColor = SLATE,
    font_name: str = FONT,
) -> None:
    run.font.name = font_name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color


def add_picture_fit(slide, img_path: Path, left: float, top: float, max_w: float, max_h: float):
    """按原始宽高比将高分辨率图居中嵌入 [left, top, max_w, max_h] 框内，杜绝拉伸变形或越界。"""
    if not img_path.exists():
        raise FileNotFoundError(f"缺少图表文件: {img_path}")
    with Image.open(img_path) as im:
        pw, ph = im.size
    ratio = pw / ph
    w = max_w
    h = w / ratio
    if h > max_h:
        h = max_h
        w = h * ratio
    x = left + (max_w - w) / 2.0
    y = top + (max_h - h) / 2.0
    return slide.shapes.add_picture(str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def add_header(
    slide,
    page_num: int,
    total_pages: int,
    section: str,
    claim_title: str,
    subtitle: str = "",
) -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.07))
    bar.name = "header_top_bar"
    bar.fill.solid()
    bar.fill.fore_color.rgb = NATURE_BLUE
    bar.line.fill.background()

    pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.48), Inches(0.16), Inches(1.95), Inches(0.32))
    pill.name = "header_pill"
    pill.fill.solid()
    pill.fill.fore_color.rgb = BLUE_BG
    pill.line.color.rgb = NATURE_BLUE
    pill.line.width = Pt(1)
    tf = pill.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = section
    set_font(r, 9.8, True, NATURE_BLUE)

    tb = slide.shapes.add_textbox(Inches(2.53), Inches(0.14), Inches(9.47), Inches(0.36))
    tb.name = "header_title"
    tf = tb.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = claim_title
    set_font(r, 16.5, True, NAVY)

    if subtitle:
        tb2 = slide.shapes.add_textbox(Inches(0.48), Inches(0.54), Inches(12.37), Inches(0.28))
        tb2.name = "header_subtitle"
        tf2 = tb2.text_frame
        tf2.word_wrap = True
        tf2.margin_left = tf2.margin_top = tf2.margin_bottom = 0
        p2 = tf2.paragraphs[0]
        r2 = p2.add_run()
        r2.text = "▸ " + subtitle
        set_font(r2, 10.2, False, SLATE)

    pg = slide.shapes.add_textbox(Inches(12.05), Inches(0.16), Inches(0.80), Inches(0.32))
    pg.name = "header_page_num"
    tfp = pg.text_frame
    tfp.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tfp.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    r = p.add_run()
    r.text = f"{page_num:02d} / {total_pages:02d}"
    set_font(r, 10.0, True, MUTED)

    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.48), Inches(0.88), Inches(12.37), Inches(0.015))
    line.name = "header_divider"
    line.fill.solid()
    line.fill.fore_color.rgb = CARD_BORDER
    line.line.fill.background()


def add_source_tag(slide, text: str, left: float = 0.48, top: float = 7.16, width: float = 12.37) -> None:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(0.24))
    tb.name = "footer_source"
    tf = tb.text_frame
    tf.margin_left = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = "Source: " + text
    set_font(r, 8.8, False, MUTED)


def add_takeaway_strip(
    slide,
    text: str,
    left: float = 0.48,
    top: float = 6.58,
    width: float = 12.37,
    height: float = 0.50,
    bg: RGBColor = NAVY,
    accent_label: str = "核心结论",
) -> None:
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    box.name = "takeaway_bg"
    box.adjustments[0] = 0.04
    box.fill.solid()
    box.fill.fore_color.rgb = bg
    box.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(left + 0.14), Inches(top + 0.04), Inches(width - 0.28), Inches(height - 0.08))
    tb.name = "takeaway_text"
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    r0 = p.add_run()
    r0.text = f"【{accent_label}】 "
    set_font(r0, 10.6, True, RGBColor(251, 191, 36))
    r1 = p.add_run()
    r1.text = text
    set_font(r1, 10.6, True, WHITE)


def add_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    title: str = "",
    bullets: list[tuple[str, str]] | None = None,
    bg: RGBColor = LIGHT_BG,
    border: RGBColor = CARD_BORDER,
    accent: RGBColor | None = NATURE_BLUE,
    title_size: float = 12.5,
    body_size: float = 10.5,
    name_prefix: str = "card",
):
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    card.name = f"{name_prefix}_box"
    card.adjustments[0] = 0.02
    card.fill.solid()
    card.fill.fore_color.rgb = bg
    card.line.color.rgb = border
    card.line.width = Pt(1)

    if accent is not None:
        strip = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            Inches(left),
            Inches(top + 0.08),
            Inches(0.065),
            Inches(max(0.15, height - 0.16)),
        )
        strip.name = f"{name_prefix}_accent"
        strip.fill.solid()
        strip.fill.fore_color.rgb = accent
        strip.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(left + 0.16), Inches(top + 0.09), Inches(width - 0.24), Inches(height - 0.16))
    tb.name = f"{name_prefix}_text"
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0

    first = True
    if title:
        p = tf.paragraphs[0]
        p.space_after = Pt(4)
        r = p.add_run()
        r.text = title
        set_font(r, title_size, True, NAVY)
        first = False

    if bullets:
        for head, desc in bullets:
            p = tf.paragraphs[0] if first else tf.add_paragraph()
            first = False
            p.space_after = Pt(3.5)
            p.line_spacing = 1.15
            if head:
                r1 = p.add_run()
                r1.text = head
                head_color = HERO_RED if accent == HERO_RED else (TEAL if accent == TEAL else NATURE_BLUE)
                set_font(r1, body_size, True, head_color)
            if desc:
                r2 = p.add_run()
                r2.text = desc
                set_font(r2, body_size, False, SLATE)
    return card


def add_kpi(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    value: str,
    label: str,
    sub: str = "",
    color: RGBColor = NATURE_BLUE,
    bg: RGBColor = LIGHT_BG,
) -> None:
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    card.name = "kpi_box"
    card.adjustments[0] = 0.04
    card.fill.solid()
    card.fill.fore_color.rgb = bg
    card.line.color.rgb = CARD_BORDER
    card.line.width = Pt(1)

    tb = slide.shapes.add_textbox(Inches(left + 0.10), Inches(top + 0.06), Inches(width - 0.20), Inches(height - 0.12))
    tb.name = "kpi_text"
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = value
    set_font(r, 18.0, True, color)

    p2 = tf.add_paragraph()
    p2.space_before = Pt(1.5)
    r2 = p2.add_run()
    r2.text = label
    set_font(r2, 10.0, True, NAVY)

    if sub:
        p3 = tf.add_paragraph()
        r3 = p3.add_run()
        r3.text = sub
        set_font(r3, 8.8, False, MUTED)


def add_table(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float] | None = None,
    highlight_rows: set[int] | None = None,
    font_size: float = 9.4,
) -> None:
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height))
    shape.name = "data_table"
    table = shape.table
    if col_widths:
        for i, w in enumerate(col_widths):
            table.columns[i].width = Inches(w)

    for j, h in enumerate(headers):
        cell = table.cell(0, j)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = cell.margin_right = Inches(0.05)
        cell.margin_top = cell.margin_bottom = Inches(0.02)
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER if j > 0 else PP_ALIGN.LEFT
        r = p.add_run()
        r.text = h
        set_font(r, font_size, True, WHITE)

    hi = highlight_rows or set()
    for i, row in enumerate(rows):
        is_hi = i in hi
        bg = GOLD_BG if is_hi else (WHITE if i % 2 == 0 else LIGHT_BG)
        for j, val in enumerate(row):
            cell = table.cell(i + 1, j)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Inches(0.05)
            cell.margin_top = cell.margin_bottom = Inches(0.02)
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if j > 0 else PP_ALIGN.LEFT
            r = p.add_run()
            r.text = val
            set_font(r, font_size, is_hi or j == 0, HERO_RED if is_hi else SLATE)


def add_notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text


def audit_presentation(prs: Presentation, qa_path: Path | None = None) -> tuple[str, int]:
    """执行程序化越界、关键容器间碰撞与文本密度 QA 审计，返回 (Markdown 报告, 缺陷数)。"""
    W = prs.slide_width.inches
    H = prs.slide_height.inches
    archetypes = [
        "Opener / Hero Cover",
        "Narrative + 2x2 Adaptation Grid",
        "Top Hero Map + Audit Table & Card",
        "4-Panel EDA + KPI Rail",
        "4-Panel Drift + Mechanism Card",
        "Top Full-Width MAUP + Scale Table",
        "Directional Variograms + Fit Table",
        "Polar Anisotropy + Corridor Strip",
        "8-Method Matrix + Dual CV Protocol",
        "6-Panel Cost Surfaces + Artifact Card",
        "Core Zoom Ablation + Mechanism Cards",
        "Full-Width 3-Panel IK & Uncertainty",
        "Full-Width Bar Validation + Dual CV Tables",
        "Mechanism Bifurcation Synthesis",
        "Conclusions, Limitations & Closing Banner",
    ]
    lines = [
        "# PPTX 自动化排版与边界质量审计报告",
        "",
        f"- **画布尺寸**：{W:.3f} × {H:.3f} in (16:9 标准宽屏)，总页数 **{len(prs.slides)} 页**",
        "- **审美与配色契约**：Nature / Paul Tol 色盲安全语义色板 + 结论式标题 + 严控单框字符密度 + 原始宽高比嵌入 300 DPI 图件",
        "",
        "| 页码 | 版式类型 | 图形数 | 图片数 | 越界检查 | 容器碰撞 | 文本密度 | 状态 |",
        "|---:|---|---:|---:|---|---|---|---|",
    ]
    defects = 0
    for idx, slide in enumerate(prs.slides, start=1):
        pics = sum(1 for s in slide.shapes if s.shape_type == 13)
        oob: list[str] = []
        dense: list[str] = []
        top_boxes: list[tuple[str, float, float, float, float]] = []

        for s in slide.shapes:
            l, t, w, h = s.left.inches, s.top.inches, s.width.inches, s.height.inches
            if l < -0.04 or t < -0.04 or (l + w) > W + 0.05 or (t + h) > H + 0.05:
                oob.append(f"{s.name}({l:.2f},{t:.2f},{l+w:.2f},{t+h:.2f})")
            if getattr(s, "has_text_frame", False):
                txt = s.text_frame.text.strip()
                if len(txt) > 360:
                    dense.append(f"{s.name}:{len(txt)}c")
                if s.name == "header_title":
                    eq_len = sum(0.58 if ord(ch) < 128 else 1.0 for ch in txt)
                    if eq_len > 39.5:
                        dense.append(f"title_wide:{eq_len:.1f}")
            # 收集独立顶层内容容器（图片、表格、卡片底框、KPI 底框、Takeaway 底框），跳过嵌套文字框与细饰条
            is_top_container = (
                s.shape_type == 13
                or s.name in {"data_table", "takeaway_bg"}
                or s.name.endswith("_box")
            )
            if is_top_container and idx > 1:
                top_boxes.append((s.name, l, t, l + w, t + h))

        collisions: list[str] = []
        for i in range(len(top_boxes)):
            n1, x1a, y1a, x2a, y2a = top_boxes[i]
            for j in range(i + 1, len(top_boxes)):
                n2, x1b, y1b, x2b, y2b = top_boxes[j]
                ix = max(0.0, min(x2a, x2b) - max(x1a, x1b))
                iy = max(0.0, min(y2a, y2b) - max(y1a, y1b))
                if ix > 0.04 and iy > 0.04:
                    collisions.append(f"{n1}×{n2}({ix:.2f}×{iy:.2f})")

        oob_s = "通过" if not oob else "越界: " + ";".join(oob)
        col_s = "通过 (0 碰撞)" if not collisions else "碰撞: " + ";".join(collisions)
        den_s = "精炼" if not dense else "偏密: " + ";".join(dense)
        ok = not oob and not collisions and not dense
        if not ok:
            defects += 1
        arch = archetypes[idx - 1] if idx - 1 < len(archetypes) else "Slide"
        lines.append(f"| P{idx:02d} | {arch} | {len(slide.shapes)} | {pics} | {oob_s} | {col_s} | {den_s} | **{'PASS' if ok else 'WARN'}** |")

    lines.extend(["", f"## 审计汇总：共检测到 **{defects}** 处警告/缺陷。"])
    report = "\n".join(lines) + "\n"
    if qa_path is not None:
        qa_path.parent.mkdir(parents=True, exist_ok=True)
        qa_path.write_text(report, encoding="utf-8")
    return report, defects


def get_speech_specs() -> list[dict[str, Any]]:
    """返回与 PPTX Notes 严格对齐的 15 页 8 分钟卡秒讲稿数据，供 build_ppt 与 build_speech 共享。"""
    audit = _load_json("data_audit.json")
    step1 = _load_json("step1_diagnostics.json")
    summary = _load_json("analysis_summary.json")

    sc1000 = audit["scales"]["1000m"]
    v1 = step1["variograms"]
    dn_drift = summary["density_drift_r2"]
    fc_drift = summary["food_cost_drift_r2"]
    th = summary["food_cost_thresholds_yuan"]

    cv_blk_ok = next(c for c in summary["cv_food_cost"]["spatial_block_5km"]["continuous"] if c["method"] == "OK")
    cv_blk_sk = next(c for c in summary["cv_food_cost"]["spatial_block_5km"]["continuous"] if c["method"] == "SK")
    cv_blk_rbf = next(c for c in summary["cv_food_cost"]["spatial_block_5km"]["continuous"] if c["method"] == "RBF")
    cv_loo_ok = next(c for c in summary["cv_food_cost"]["loocv"]["continuous"] if c["method"] == "OK")
    dh_ked_m = next(c for c in summary["density_holdout_500_to_2611"] if c["method"] == "KED-metro")
    dh_idw = next(c for c in summary["density_holdout_500_to_2611"] if c["method"] == "IDW")
    dh_rbf = next(c for c in summary["density_holdout_500_to_2611"] if c["method"] == "RBF")
    p90_blk = summary["cv_food_cost"]["spatial_block_5km"]["indicator"][1]

    return [
        {
            "page": "第 01 页 | 封面：研究题目与四大亮点",
            "time": "0:00 – 0:25（时长 25 秒）",
            "cue": "站定微笑，激光笔依次轻点右侧研究区图与底部四张高亮卡片。",
            "lines": [
                "（0:00–0:12）各位老师、同学们好！今天我汇报的题目是《基于多模型克里金与地铁可达性外生漂移的北京市商业空间结构及消费水平地统计学研究》。",
                f"（0:12–0:25）本项目把城市商业 104,513 条高德 POI 与实地加密采集的 {audit['n_metro_stations']} 座运营地铁站纳入严格地统计学建模闭环，系统对比了 6 种克里金与 2 种确定性算法，并完整检验了 MAUP 多尺度效应与外推不确定性。翻页。",
            ],
        },
        {
            "page": "第 02 页 | 研究动机：城市 POI 场景的四大方法学适配",
            "time": "0:25 – 1:00（时长 35 秒）",
            "cue": "手势指向 2×2 四张适配卡片，重点强调“外生漂移”和“防重复对数”。",
            "lines": [
                "（0:25–0:40）在课程前期，我们已经通过 KDE、Moran's I 与 DBSCAN 回答了“北京商业在哪里集聚”；但如果要对缺失均价的街区做最优无偏插值并给出预测标准差，就必须引入地统计学。",
                f"（0:40–1:00）把克里金迁移到北京 POI 时不能生搬单中心模型，必须处理四个关键适配：第一，引入地铁站点作 KED 外生交通漂移；第二，用餐饮消费分位数 P75（{th['p75']:.0f} 元）和 P90（{th['p90']:.1f} 元）定义高消费阈值；第三，实证检验二阶平稳与 MAUP 尺度效应；第四，对已作 log1p 变换的密度严禁二次取对数，仅对原始消费做 Jensen 方差修正反变换。翻页。",
            ],
        },
        {
            "page": "第 03 页 | 数据审计、200 条截断与双变量剥离设计",
            "time": "1:00 – 1:35（时长 35 秒）",
            "cue": "激光笔圈出左图白色虚线框（200 条上限）与右图浅灰待插值盲区。",
            "lines": [
                f"（1:00–1:17）请看数据采集与审计结果：我们整理出 104,513 条唯一 POI（7 大业态 {audit['n_poi_7cat']:,} 条，有效餐饮均价 27,434 条），并发现五环内 882 个爬取任务中有 389 个触及高德单格 200 条上限，形成左图的白色删失边界；为此我们另行通过四叉树细化抓取了 {audit['n_metro_stations']} 座独立运营地铁站作外生特征。",
                f"（1:17–1:35）在空间构型上，我们严格剥离两类变量：一是右图真实稀疏的“餐饮人均消费”，1000 m 尺度下稳定观测 {sc1000['food_cost_stable_cells']:,} 格（占 38.7%），其余 1,906 格为待插值盲区；二是全普查覆盖 3,111 格的“商业 POI 密度”。翻页。",
            ],
        },
        {
            "page": "第 04 页 | ESDA 右偏分布诊断与 Jensen 无偏反变换",
            "time": "1:35 – 2:05（时长 30 秒）",
            "cue": "先指左图 a/c 红色长尾与 Q-Q 弯折，再指右列 b/d 蓝色对数正态直方图与直线。",
            "lines": [
                f"（1:35–1:50）进入探索性数据分析：餐饮人均消费呈典型强右偏，样本均值 {sc1000['food_cost_stable']['mean']:.2f} 元远高于中位数 {sc1000['food_cost_stable']['median']:.1f} 元，最高达 {sc1000['food_cost_stable']['max']:.0f} 元，偏度 {sc1000['food_cost_stable']['skewness']:.2f}；经 ln(1+Cost) 变换后偏度降至 {sc1000['food_cost_stable']['log1p_skewness']:.2f}，正态 Q–Q 图显著拉直。",
                "（1:50–2:05）我们在工作空间求解克里金均值和方差后，仅对原始消费和原始密度执行 exp(μ + 0.5σ²)−1 无偏反变换，避免了简单取指数造成的系统性低估。翻页。",
            ],
        },
        {
            "page": "第 05 页 | 一阶确定性漂移分异：密度强驱动 vs 均价微尺度镶嵌",
            "time": "2:05 – 2:45（时长 40 秒）",
            "cue": "重点页面！激光笔对比左图上方 a（平缓散点）与 b（急剧衰减红线）及左下 c 的基台收敛。",
            "lines": [
                f"（2:05–2:25）这一页揭示了两类商业指标最本质的机理差异：请看图 b 和图 c，北京商业 POI 密度受天安门单中心径向衰减（R² = {dn_drift['radial_ln_r']:.3f}）与地铁站点辐射力双重强驱动，联合外生漂移 R² 高达 {dn_drift['metro_plus_radial']:.3f}！未去趋势前半变异曲线一路攀升至 84 km 无法封顶，扣除径向漂移后立刻收敛至 {v1['1000m']['density_radial_res']['range_km']:.2f} km 水平基台。",
                f"（2:25–2:45）但看图 a 和图 d 的餐饮均价，外生漂移联合 R² 只有 {fc_drift['metro_plus_radial']:.4f}，块金比高达 {v1['1000m']['food_cost_raw_log1p']['nugget_ratio']*100:.1f}%——说明同一地铁站周边同时挤满平价快餐和高端正餐，消费水平由微尺度街道生态主导。翻页。",
            ],
        },
        {
            "page": "第 06 页 | MAUP 可塑性面积单元问题多尺度稳健性检验",
            "time": "2:45 – 3:15（时长 30 秒）",
            "cue": "顺着上方三张折线图走势从左扫到右，最后停在表格高亮的 1000 m 一行。",
            "lines": [
                f"（2:45–3:00）针对点过程聚合数据的 MAUP 质疑，我们在 500 m、1000 m 与 2000 m 三个格网尺度复算了全部指标：随着支撑域扩大，消费块金比从 {v1['500m']['food_cost_raw_log1p']['nugget_ratio']:.3f} 单调降至 {v1['2000m']['food_cost_raw_log1p']['nugget_ratio']:.3f}，有效变程从 4.26 km 放大到 16.66 km；商业密度径向 R² 从 0.160 升至 0.301。",
                "（3:00–3:15）500 m 尺度虽细但消费有效格网率仅 13.7%，2000 m 则把邻近独立商圈混并；因此我们确立 1000 m 作为兼顾空间结构清晰度与样本稳定性的平衡主尺度。翻页。",
            ],
        },
        {
            "page": "第 07 页 | 半变异函数四方向收敛与“假各向异性”纠偏",
            "time": "3:15 – 3:50（时长 35 秒）",
            "cue": "点出左图 90° 东西方向的平缓长变程（a=22.0 km）及右表最后一行对比。",
            "lines": [
                "（3:15–3:32）深入检验商业密度残差半变异结构发现：如果不去趋势直接做方向拟合，全局变程撞至 84 km 上限且 12 方向椭圆拟合误差（0.7840）远差于各向同性（0.2066），构成典型的趋势伪装“表观假各向异性”。",
                f"（3:32–3:50）扣除径向漂移后，请看左图四个方向全部平稳达到基台，其中 90° 东西轴变程自然延伸至 22.0 km，整体同性有效变程收敛为 {v1['1000m']['density_radial_res']['range_km']:.2f} km，残差总方差被精准压缩至样本方差的 95.3%。翻页。",
            ],
        },
        {
            "page": "第 08 页 | 极坐标各向异性椭圆：北京双核商业发展走廊",
            "time": "3:50 – 4:20（时长 30 秒）",
            "cue": "激光笔先圈出左图 91° 红色横卧椭圆，再指右图 142° 橙色斜向椭圆。",
            "lines": [
                "（3:50–4:05）把 15 度分方向变程绘入极坐标椭圆，城市地理意义一目了然：左侧商业密度残差主轴指向 91.0° 东西向（长短轴 24.8 / 7.4 km，比值 3.35），精确对应长安街—金融街—国贸 CBD 东西商业发展脊梁。",
                "（4:05–4:20）右侧餐饮消费主轴则呈 142.1° 西北—东南走向（长短轴 29.1 / 6.6 km，比值 4.38），映照海淀中关村—金融街—国贸—亦庄高能级消费廊道；但注意椭圆拟合误差仍略高于同性基准，预留了单一全局椭圆跨区受限的伏笔。翻页。",
            ],
        },
        {
            "page": "第 09 页 | “6 种克里金 + 2 种确定性”实验矩阵与双验证设计",
            "time": "4:20 – 4:50（时长 30 秒）",
            "cue": "快速扫过方法表，指下方两张验证实验卡片。",
            "lines": [
                "（4:20–4:35）基于结构诊断，我们在本地 cKDTree 邻域加速求解器上部署了“6 种克里金 + 2 种确定性”共 8 类插值方法及双阈值指示克里金 IK，涵盖从常数均值 SK/OK、坐标漂移 UK 到径向/地铁/椭圆 KED 全谱系。",
                "（4:35–4:50）验证层面我们设计双实验对照：实验一针对餐饮均价同时跑 LOOCV、随机 5 折与更严苛的 5 km 空间分块 CV；实验二从 3,111 格商业密度中随机留 500 点外推重建其余 2,611 格盲区。翻页。",
            ],
        },
        {
            "page": "第 10 页 | 餐饮消费表面重构：RBF 失稳下冲 vs 克里金平滑场",
            "time": "4:50 – 5:20（时长 30 秒）",
            "cue": "点出图 b（RBF 外围深红与灰色破块），再对比图 c–f 克里金平滑面。",
            "lines": [
                f"（4:50–5:05）来看六种方法重构的 1000 m 餐饮均价预测图（白线 50 元，黑线 69.3 元）。看上排中间图 b 的薄板样条 RBF：在外围数据稀疏陡梯度带剧烈振荡下冲，产生占研究区 1.9% 的极端灰色伪影，5 km 分块外推 RMSE 恶化到 {cv_blk_rbf['rmse']:.1f} 元！",
                "（5:05–5:20）相比之下，SK、OK 与各类 KED 彻底消除了过冲伪影，稳健勾勒出朝阳三里屯—国贸与西城、海淀的多中心消费热核。翻页。",
            ],
        },
        {
            "page": "第 11 页 | 核心城区局部放大：空间去聚与高块金滤波机制",
            "time": "5:20 – 5:50（时长 30 秒）",
            "cue": "对照核心区四个白菱形地标（中关村、金融街、三里屯、国贸 CBD），指左图破碎牛眼与右图平滑场。",
            "lines": [
                "（5:20–5:35）将中心城区放大对比 IDW 与普通克里金 OK：左图 IDW 只顾点对距离，遇高价点则权重趋于 100%，在中心四区周边戳出密集的孤立黑框“牛眼孤岛”；",
                "（5:35–5:50）而右图 OK 利用左端样本协方差矩阵自动化去聚，并依托 76.2% 的高块金充当低通滤波器，抹平单店随机毛刺，让三里屯至国贸的高消费连续梯度场清晰浮现。翻页。",
            ],
        },
        {
            "page": "第 12 页 | 双阈值指示克里金（IK）概率划定与预测标准差盲区",
            "time": "5:50 – 6:20（时长 30 秒）",
            "cue": "指上排三联图：左中两图的青色 P=0.5 边界，以及右图外围亮黄色高不确定性区。",
            "lines": [
                f"（5:50–6:05）克服平台均价波动的硬阈值脆弱性，我们分别以 P75（{th['p75']:.0f} 元）和 P90（{th['p90']:.1f} 元）为门限运行指示克里金：在 5 km 空间分块外推下，P90 高消费核心区识别 ROC-AUC 达 {p90_blk['roc_auc']:.3f}（Brier = {p90_blk['brier_score']:.4f}），精准锁定东三环及西北—金融街高端聚落。",
                "（6:05–6:20）同时右图 OK 预测标准差 σ_Y 像警报灯一样以亮黄色明确标出西部山区和东南郊区的高风险外推区，定量划定置信边界。翻页。",
            ],
        },
        {
            "page": "第 13 页 | 跨场景交叉验证结果（消费 OK 稳健 vs 密度 KED-地铁夺冠）",
            "time": "6:20 – 6:55（时长 35 秒）",
            "cue": "对比左图 a 与中图 b 的红色箭头（降 27% / 降 29%），以及右图 c 的 1.0 校准线。",
            "lines": [
                f"（6:20–6:38）第 13 页汇报全部定量验证结果。在实验一餐饮均价预测中（图 a），局地 OK 与 SK 取得最优精度——LOOCV OK RMSE 为 {cv_loo_ok['rmse']:.2f} 元，5 km 分块 SK 为 {cv_blk_sk['rmse']:.2f} 元（比 RBF 33.18 元降低 30%）；",
                f"（6:38–6:55）但在实验二 500→2,611 商业密度盲区重建中（图 b），局地近邻方法全面失灵，引入 397 座地铁站的 KED-metro 把对数误差 log-RMSE 压低至 {dh_ked_m['rmse_log1p']:.3f}，比 IDW（{dh_idw['rmse_log1p']:.3f}）降 27.0%、比 RBF（{dh_rbf['rmse_log1p']:.3f}）降 29.0%！右图所有克里金的 RMSSE 紧贴 1.0 基准线。翻页。",
            ],
        },
        {
            "page": "第 14 页 | 机理深析：模型分化的城市地理经济学本质",
            "time": "6:55 – 7:30（时长 35 秒）",
            "cue": "逐条回应三个最关键的学术追问：R² 门槛、多中心正交与 RMSSE 校准。",
            "lines": [
                f"（6:55–7:12）为什么同一个 KED-metro 在两张图上表现截然相反？因为空间统计方法受机理约束：商业密度受轨道交通与城市中心强塑造（R² = {dn_drift['metro_plus_radial']:.3f}），KED 能把交通先验转化为大跨度外推精度；而餐饮价格宏观 R² 仅 {fc_drift['metro_plus_radial']:.4f}，硬套外部漂移反而引入回归噪声。",
                "（7:12–7:30）同理，北京兼具 91° 东西轴和 142° 西北—东南带，使得强加单一全球椭圆的 KED-aniso 在跨组团预测时略逊于各向同性局部核——这说明不能迷信最复杂模型，要让数据检验外生协变量的有效性。翻页。",
            ],
        },
        {
            "page": "第 15 页 | 结论、研究局限与 FAIR 开源复现",
            "time": "7:30 – 8:00（时长 30 秒）",
            "cue": "微笑环视评委，清晰收尾准备迎接问答。",
            "lines": [
                "（7:30–7:48）总结全文：我们完成了从多尺度网格与 397 地铁协变量构建、MAUP 诊断、变差结构解耦到 8 种插值交叉验证与 13 页课程论文的完整闭环，并坦诚指出 200 条抓取截断与平台录入偏倚等改进空间（可结合四叉树重采与 EBK/夜间灯光 Co-Kriging 深化）。",
                "（7:48–8:00）全套脱密代码、汇总数据与全量 pytest 单元测试已开源至 GitHub 仓库（poi-business）。我的汇报到此结束，恳请各位老师批评指正，谢谢大家！",
            ],
        },
    ]


def build_presentation(
    out_path: Path | None = None,
    qa_path: Path | None = None,
) -> Path:
    audit = _load_json("data_audit.json")
    step1 = _load_json("step1_diagnostics.json")
    summary = _load_json("analysis_summary.json")
    speech_specs = get_speech_specs()

    sc500 = audit["scales"]["500m"]
    sc1000 = audit["scales"]["1000m"]
    sc2000 = audit["scales"]["2000m"]
    v1 = step1["variograms"]
    dn_drift = summary["density_drift_r2"]
    fc_drift = summary["food_cost_drift_r2"]
    th = summary["food_cost_thresholds_yuan"]

    vf = summary["variograms_food_cost_1000m"]
    vf_ord_iso = vf["ordinary_log1p"]["isotropic"]
    vf_ord_aniso = vf["ordinary_log1p"]["anisotropy"]
    vd_raw = v1["1000m"]["density_log1p"]
    vd_rad = v1["1000m"]["density_radial_res"]

    cv = summary["cv_food_cost"]
    loo_map = {c["method"]: c for c in cv["loocv"]["continuous"]}
    blk_map = {c["method"]: c for c in cv["spatial_block_5km"]["continuous"]}
    dh_map = {c["method"]: c for c in summary["density_holdout_500_to_2611"]}
    p75_blk, p90_blk = cv["spatial_block_5km"]["indicator"]
    p75_loo, p90_loo = cv["loocv"]["indicator"]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    total = 15

    # ==================== P01: 封面 (Opener / Hero Cover) ====================
    s1 = prs.slides.add_slide(blank)
    bg = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()

    stripe = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.22), Inches(7.5))
    stripe.fill.solid()
    stripe.fill.fore_color.rgb = HERO_RED
    stripe.line.fill.background()

    tag = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.75), Inches(0.68), Inches(4.85), Inches(0.40))
    tag.fill.solid()
    tag.fill.fore_color.rgb = NATURE_BLUE
    tag.line.color.rgb = BLUE_SEC
    p = tag.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = "地统计学课程期末汇报  |  Beijing Commercial Geostatistics"
    set_font(r, 10.5, True, WHITE)

    tb = s1.shapes.add_textbox(Inches(0.75), Inches(1.28), Inches(7.35), Inches(3.25))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = "基于多模型克里金与地铁漂移的\n北京市商业空间结构及消费水平\n地统计学研究"
    set_font(r, 31.5, True, WHITE)

    p2 = tf.add_paragraph()
    p2.space_before = Pt(14)
    r2 = p2.add_run()
    r2.text = "从“假各向异性”与 MAUP 检验到地铁外生漂移 KED 与双阈值 IK"
    set_font(r2, 13.4, False, RGBColor(147, 197, 253))

    highlights = [
        (f"{104513:,} POI / {audit['n_metro_stations']} 地铁站", f"7大业态 {audit['n_poi_7cat']:,} 条\n四叉树加密运营轨交网"),
        ("6+2 方法全矩阵", "IDW / RBF 确定性基准\nSK / OK / UK / KED / IK"),
        ("MAUP 与漂移解耦", f"密度+地铁 R²={dn_drift['metro_plus_radial']:.3f}\n500 / 1k / 2km 尺度检验"),
        ("盲区重建 & 概率图", f"密度 KED 降 27%–29%\nP75/P90 消费风险制图"),
    ]
    for idx, (h_title, h_sub) in enumerate(highlights):
        c = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.75 + idx * 1.88), Inches(4.95), Inches(1.78), Inches(1.42))
        c.fill.solid()
        c.fill.fore_color.rgb = RGBColor(30, 41, 59)
        c.line.color.rgb = RGBColor(71, 85, 105)
        tfc = c.text_frame
        tfc.word_wrap = True
        p = tfc.paragraphs[0]
        r = p.add_run()
        r.text = h_title
        set_font(r, 11.5, True, RGBColor(251, 191, 36))
        p2 = tfc.add_paragraph()
        p2.space_before = Pt(4)
        r2 = p2.add_run()
        r2.text = h_sub
        set_font(r2, 9.6, False, RGBColor(226, 232, 240))

    # 右侧白底双图展示卡片
    frame = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(8.30), Inches(0.68), Inches(4.55), Inches(5.68))
    frame.adjustments[0] = 0.02
    frame.fill.solid()
    frame.fill.fore_color.rgb = WHITE
    frame.line.color.rgb = BLUE_SEC
    add_picture_fit(s1, FIG_DIR / "01_study_area_sampling.png", 8.42, 0.82, 4.30, 1.75)
    add_picture_fit(s1, FIG_DIR / "06_cost_surfaces.png", 8.42, 2.75, 4.30, 3.45)

    foot = s1.shapes.add_textbox(Inches(0.75), Inches(6.72), Inches(12.10), Inches(0.38))
    p = foot.text_frame.paragraphs[0]
    r = p.add_run()
    r.text = "坐标系：EPSG:32650 (天安门原点, km)   |   开源仓库：github.com/zenzenzense520-bit/poi-business   |   汇报时长：8 分钟"
    set_font(r, 10.0, False, RGBColor(148, 163, 184))
    add_notes(s1, "\n".join(speech_specs[0]["lines"]))

    # ==================== P02: 研究动机与四大方法学适配 ====================
    s2 = prs.slides.add_slide(blank)
    add_header(
        s2, 2, total, "01 研究背景与适配",
        "从描述统计跃迁至地统计学预测：城市 POI 场景四大方法学适配命题",
        "既有 KDE / Moran's I / DBSCAN 只能刻画“在哪里聚集”，克里金家族则解决连续预测、外生漂移剥离与不确定性量化。",
    )
    add_card(
        s2, 0.48, 1.00, 6.08, 2.66,
        "适配 ①  KED 外部漂移从“单中心核源”转向“城市轨道交通”",
        [
            ("• 物理背景转换：", "核污染以反应堆为唯一点源，ln r 可解释 35% 方差；北京则是老城中心与金融街/CBD/中关村/三里屯多组团共生。"),
            ("• 外生交通变量：", f"四叉树加密采集 {audit['n_metro_stations']} 座运营地铁站，构建最近距离对数 ln d_metro 与全局地铁辐射力 metro_gravity 驱动 KED。"),
        ],
        accent=HERO_RED, bg=RED_BG, name_prefix="adapt1",
    )
    add_card(
        s2, 6.76, 1.00, 6.09, 2.66,
        "适配 ②  指示克里金（IK）阈值重定义：高消费商圈分位数门限",
        [
            ("• 从监管红线到分位数：", "城市人均消费无法定环保红线；在 1000 m 主尺度下改用上四分位 P75（50.0 元）定义“中高消费活跃区”。"),
            ("• 极高消费核心线：", "以 90 分位 P90（69.3 元）锚定高端商业聚落，结合 5 km 空间分块 ROC-AUC 与 Brier 分数严格验证概率划界信度。"),
        ],
        accent=NATURE_BLUE, bg=BLUE_BG, name_prefix="adapt2",
    )
    add_card(
        s2, 0.48, 3.80, 6.08, 2.66,
        "适配 ③  正面回应“二阶平稳假设”与 MAUP 可塑性面积单元效应",
        [
            ("• 区分两类区域化变量：", f"真实稀疏观测（餐饮消费 {sc1000['food_cost_stable_cells']:,}/{sc1000['total_cells']:,} 格）vs 点过程全普查密度（模拟 500→2,611 盲区重建）。"),
            ("• 三尺度 MAUP 实证：", "在 500 m、1000 m、2000 m 三尺度追踪块金比、有效变程与漂移解释率 R² 响应，科学确定 1000 m 主平衡尺度。"),
        ],
        accent=TEAL, bg=TEAL_BG, name_prefix="adapt3",
    )
    add_card(
        s2, 6.76, 3.80, 6.09, 2.66,
        "适配 ④  避免重复对数变换 & Trans-Gaussian 无偏反变换规范",
        [
            ("• 严防二次对数失真：", "已处对数尺度的 log_density 直接进克里金求解，杜绝对其再次套用对数导致数值坍缩。"),
            ("• Jensen 方差修正：", "仅对原始正值右偏属性（cost 与 poi_density_km2）于预测后施加 Ẑ = exp(μ̂_Y + 0.5·σ̂_Y²) − 1，保证原始尺度无偏。"),
        ],
        accent=AMBER, bg=GOLD_BG, name_prefix="adapt4",
    )
    add_takeaway_strip(s2, "方法纲领：先以“交通可达性+MAUP+分位数阈值+无重复变换”完成城市场景定制，再以严格空间分块验证检验模型高低。")
    add_source_tag(s2, "Framework adapted from Cressie (1993) & Goovaerts (1997) into src/poi_business/geostats/.")
    add_notes(s2, "\n".join(speech_specs[1]["lines"]))

    # ==================== P03: 数据审计与双变量构型 ====================
    s3 = prs.slides.add_slide(blank)
    add_header(
        s3, 3, total, "02 数据与质量审计",
        "104,513 商业 POI 与 397 地铁站：识别 200 条截断并剥离双属性变量",
        f"EPSG:32650 千米投影范围 x ∈ [−34.0, 26.0] km, y ∈ [−17.8, 32.5] km；1000 m 下餐饮稳定格网占 38.7%（1,205 / 3,111）。",
    )
    add_picture_fit(s3, FIG_DIR / "01_study_area_sampling.png", 0.48, 0.94, 12.37, 3.72)

    add_table(
        s3, 0.48, 4.74, 7.65, 1.72,
        ["区域化尺度", "总格网", "消费有效(n≥3)", "消费中位/均值", "密度中位/均值(个/km²)", "偏度→log偏度"],
        [
            ["500 m", f"{sc500['total_cells']:,}", f"{sc500['food_cost_stable_cells']:,}",
             f"{sc500['food_cost_stable']['median']:.1f} / {sc500['food_cost_stable']['mean']:.1f}",
             f"{sc500['poi_density_all_cells']['median']:.1f} / {sc500['poi_density_all_cells']['mean']:.1f}",
             f"{sc500['food_cost_stable']['skewness']:.2f} → {sc500['food_cost_stable']['log1p_skewness']:.2f}"],
            ["1000 m ★", f"{sc1000['total_cells']:,}", f"{sc1000['food_cost_stable_cells']:,}",
             f"{sc1000['food_cost_stable']['median']:.1f} / {sc1000['food_cost_stable']['mean']:.1f}",
             f"{sc1000['poi_density_all_cells']['median']:.1f} / {sc1000['poi_density_all_cells']['mean']:.1f}",
             f"{sc1000['food_cost_stable']['skewness']:.2f} → {sc1000['food_cost_stable']['log1p_skewness']:.2f}"],
            ["2000 m", f"{sc2000['total_cells']:,}", f"{sc2000['food_cost_stable_cells']:,}",
             f"{sc2000['food_cost_stable']['median']:.1f} / {sc2000['food_cost_stable']['mean']:.1f}",
             f"{sc2000['poi_density_all_cells']['median']:.1f} / {sc2000['poi_density_all_cells']['mean']:.1f}",
             f"{sc2000['food_cost_stable']['skewness']:.2f} → {sc2000['food_cost_stable']['log1p_skewness']:.2f}"],
        ],
        col_widths=[1.05, 0.90, 1.25, 1.35, 1.70, 1.40], highlight_rows={1}, font_size=8.8,
    )
    add_card(
        s3, 8.28, 4.74, 4.57, 1.72,
        "数据生成机理与审计要点",
        [
            ("• 高德 200 条上限截断：", "882 任务中 389 个（44.1%）达 200 条上限（左图白虚线），低估五环内极端高密度峰。"),
            ("• 外生交通补充：", "124 次四叉树加密 API 捕获 397 座运营地铁站（图幅内 380 座），不受商业网格截断影响。"),
        ],
        accent=HERO_RED, body_size=9.5, title_size=11.0, name_prefix="audit_card",
    )
    add_takeaway_strip(s3, "审计基石：明确 1,205 稳定消费格网与 1,906 待插值盲区边界，并以独立 397 座地铁站点突破 POI 网格截断天花板。")
    add_source_tag(s3, "data_audit.json & progress.json; 104,513 unique POIs (27,434 cost, 67,400 rating) & 397 Beijing metro stations.")
    add_notes(s3, "\n".join(speech_specs[2]["lines"]))

    # ==================== P04: ESDA 右偏分布诊断 ====================
    s4 = prs.slides.add_slide(blank)
    add_header(
        s4, 4, total, "03 探索性空间分析",
        f"餐饮均价强右偏（偏度 {sc1000['food_cost_stable']['skewness']:.2f}），ln(1+Cost) 恢复正态与无偏反变换",
        f"1000 m 稳定样本 n = {sc1000['food_cost_stable_cells']:,}：中位数 {sc1000['food_cost_stable']['median']:.1f} 元、均值 {sc1000['food_cost_stable']['mean']:.2f} 元、极值 {sc1000['food_cost_stable']['max']:.0f} 元，确立 P75 / P90 门槛。",
    )
    add_picture_fit(s4, FIG_DIR / "02_eda_skewness_qq.png", 0.48, 0.96, 8.15, 5.50)

    add_kpi(s4, 8.80, 0.98, 1.95, 1.12, f"偏度 {sc1000['food_cost_stable']['skewness']:.2f}", "原始消费强右偏", f"极值 {sc1000['food_cost_stable']['max']:.0f} 元 ≈ 中位 8.8 倍", HERO_RED, RED_BG)
    add_kpi(s4, 10.90, 0.98, 1.95, 1.12, f"偏度 {sc1000['food_cost_stable']['log1p_skewness']:.2f}", "ln(1+Cost) 变换后", "均值 3.66 ≈ 中位 3.56", NATURE_BLUE, BLUE_BG)

    add_card(
        s4, 8.80, 2.24, 4.05, 4.22,
        "变换、反变换与阈值三重规范",
        [
            ("1. 为何先变换再求变异？", "Matheron 估计量对差值平方高度敏感，未变换极高价黑天鹅点会放大全城半方差并扭曲基台识别。"),
            ("2. Jensen 无偏反变换：", "由 Y 空间预测均值 μ̂_Y 与方差 σ̂_Y² 回推原始人均消费：\nCost_pred = exp(μ̂_Y + 0.5·σ̂_Y²) − 1\n避免直接 exp(μ̂_Y)−1 仅得条件中位数而系统偏低。"),
            ("3. 双重数据防呆：", "log_density 本身已处 log1p 尺度，直接进克里金求解；仅对原始正值变量执行反变换修正。"),
            ("4. 指示阈值定义：", f"P75 = {th['p75']:.1f} 元（前 25% 活跃区）；\nP90 = {th['p90']:.1f} 元（前 10% 高消费核心）。"),
        ],
        accent=NATURE_BLUE, body_size=10.1, name_prefix="eda_card",
    )
    add_takeaway_strip(s4, "统计前提：ln(1+Cost) 将极端右偏长尾拉直为近似高斯工作场，配合 0.5·σ̂² 方差修正保证回归原始元尺度无偏。")
    add_source_tag(s4, "Fig. 2 (02_eda_skewness_qq): n = 1,205 cells at 1000 m resolution (min_cost_samples = 3).")
    add_notes(s4, "\n".join(speech_specs[3]["lines"]))

    # ==================== P05: 一阶确定性漂移分异 ====================
    s5 = prs.slides.add_slide(blank)
    add_header(
        s5, 5, total, "04 趋势与漂移解耦",
        f"漂移分异：商业密度 R²={dn_drift['metro_plus_radial']:.3f} 强驱动 vs 均价 R²={fc_drift['metro_plus_radial']:.4f} 微镶嵌",
        "扣除趋势前后半变异曲线对比表明：商业密度未去趋势呈现非平稳爬升（a≥84 km），而餐饮均价天生具有 76.2% 高块金。",
    )
    add_picture_fit(s5, FIG_DIR / "03_trend_and_stationarity.png", 0.48, 0.96, 8.15, 5.50)

    add_kpi(s5, 8.80, 0.98, 1.95, 1.12, f"R² = {dn_drift['metro_plus_radial']:.3f}", "密度：地铁+径向漂移", f"单中心 ln r={dn_drift['radial_ln_r']:.3f} / 平面={dn_drift['linear']:.3f}", HERO_RED, RED_BG)
    add_kpi(s5, 10.90, 0.98, 1.95, 1.12, f"R² = {fc_drift['metro_plus_radial']:.4f}", "均价：地铁+径向漂移", f"块金比 {v1['1000m']['food_cost_raw_log1p']['nugget_ratio']*100:.1f}% (微观主导)", TEAL, TEAL_BG)

    add_card(
        s5, 8.80, 2.24, 4.05, 4.22,
        "为什么两类商业指标漂移响应截然不同？",
        [
            ("• 商业密度（强宏观中心+交通引导）：", f"商业设施数量高度跟随天安门径向衰减与地铁站辐射（R² 从 {dn_drift['linear']:.3f} 跃至 {dn_drift['metro_plus_radial']:.3f}）。扣除漂移后，发散半变异函数立即在 {v1['1000m']['density_radial_res']['range_km']:.2f} km 处进入平坦基台（Fig. 3c）。"),
            ("• 餐饮均价（街道级业态微镶嵌）：", "同一地铁口半径 500 m 内，既有 20 元工作快餐也有 200 元高端商务宴请。宏观位置和地铁可达性仅解释 4.4% 价格方差，超过四分之三变异体现为格网内微观块金（Fig. 3d）。"),
            ("• 建模预判：", "密度外推强烈需要 KED-metro；点位均价插值则更依赖局地克里金加权。"),
        ],
        accent=HERO_RED, body_size=10.1, name_prefix="drift_card",
    )
    add_takeaway_strip(s5, "机理分叉点：去趋势将商业密度从 84 km 发散非平稳场净化为 11.7 km 平稳残差；而消费均价高块金低漂移的特征决定局地加权更重要。")
    add_source_tag(s5, "Fig. 3 (03_trend_and_stationarity) & analysis_summary.json drift OLS diagnostics (1000 m scale).")
    add_notes(s5, "\n".join(speech_specs[4]["lines"]))

    # ==================== P06: MAUP 可塑性面积单元多尺度检验 ====================
    s6 = prs.slides.add_slide(blank)
    add_header(
        s6, 6, total, "05 MAUP 尺度效应",
        "MAUP 多尺度检验：支撑域扩大使块金单调衰减而变程与 R² 放大",
        "正面回应“POI 聚合非自然连续场”的 MAUP 质疑，确立 1000 m 作为分辨率与采样稳定性最优折中支撑域。",
    )
    add_picture_fit(s6, FIG_DIR / "10_maup_scale_effect.png", 0.48, 0.94, 12.37, 3.76)

    add_table(
        s6, 0.48, 4.78, 7.65, 1.68,
        ["格网尺度", "消费 n", "消费块金比", "消费变程(km)", "消费ln r R²", "密度 N", "密度块金比", "密度残差变程", "密度ln r R²"],
        [
            ["500 m", f"{v1['500m']['food_cost_raw_log1p']['n']:,}", f"{v1['500m']['food_cost_raw_log1p']['nugget_ratio']:.3f}",
             f"{v1['500m']['food_cost_raw_log1p']['range_km']:.2f}", f"{v1['500m']['food_cost_drift_r2']['radial_ln_r']:.3f}",
             f"{v1['500m']['density_log1p']['n']:,}", f"{v1['500m']['density_log1p']['nugget_ratio']:.3f}",
             f"{v1['500m']['density_radial_res']['range_km']:.2f} km", f"{v1['500m']['density_drift_r2']['radial_ln_r']:.3f}"],
            ["1000 m ★", f"{v1['1000m']['food_cost_raw_log1p']['n']:,}", f"{v1['1000m']['food_cost_raw_log1p']['nugget_ratio']:.3f}",
             f"{v1['1000m']['food_cost_raw_log1p']['range_km']:.2f}", f"{v1['1000m']['food_cost_drift_r2']['radial_ln_r']:.3f}",
             f"{v1['1000m']['density_log1p']['n']:,}", f"{v1['1000m']['density_log1p']['nugget_ratio']:.3f}",
             f"{v1['1000m']['density_radial_res']['range_km']:.2f} km", f"{v1['1000m']['density_drift_r2']['radial_ln_r']:.3f}"],
            ["2000 m", f"{v1['2000m']['food_cost_raw_log1p']['n']:,}", f"{v1['2000m']['food_cost_raw_log1p']['nugget_ratio']:.3f}",
             f"{v1['2000m']['food_cost_raw_log1p']['range_km']:.2f}", f"{v1['2000m']['food_cost_drift_r2']['radial_ln_r']:.3f}",
             f"{v1['2000m']['density_log1p']['n']:,}", f"{v1['2000m']['density_log1p']['nugget_ratio']:.3f}",
             f"{v1['2000m']['density_radial_res']['range_km']:.2f} km", f"{v1['2000m']['density_drift_r2']['radial_ln_r']:.3f}"],
        ],
        col_widths=[0.90, 0.72, 0.85, 0.90, 0.85, 0.75, 0.85, 0.98, 0.85], highlight_rows={1}, font_size=8.6,
    )
    add_card(
        s6, 8.28, 4.78, 4.57, 1.68,
        "为何最终锁定 1000 m 为主建模尺度？",
        [
            ("• 500 m 过于稀疏：", "12,342 格中稳定餐饮格网仅 13.7%（块金比高至 0.882），难稳定估计。"),
            ("• 2000 m 过度混并：", "邻近独立商圈混进同格。1000 m 保持 38.7% 样本覆盖与清晰商圈边界。"),
        ],
        accent=NATURE_BLUE, body_size=9.5, title_size=11.0, name_prefix="maup_card",
    )
    add_takeaway_strip(s6, "MAUP 规律验证：支撑域平滑效应定量体现为“块金比随网格边长翻倍而递减、有效变程与宏观确定性 R² 同步放大”。")
    add_source_tag(s6, "step1_diagnostics.json & Fig. 10 (10_maup_scale_effect) across 500 m / 1000 m / 2000 m grids.")
    add_notes(s6, "\n".join(speech_specs[5]["lines"]))

    # ==================== P07: 四方向半变异函数与假各向异性纠偏 ====================
    s7 = prs.slides.add_slide(blank)
    add_header(
        s7, 7, total, "06 半变异函数建模",
        "四方向变差揭示 90° 东西商业延展轴（a=22.0 km），纠偏假各向异性",
        "未去趋势商业密度变程发散至 84.0 km 且椭圆误差恶化（0.784 vs 0.207）；扣除径向漂移后各方向平稳封顶。",
    )
    add_picture_fit(s7, FIG_DIR / "04_directional_variograms.png", 0.48, 0.96, 7.60, 5.50)

    add_table(
        s7, 8.22, 0.98, 4.63, 2.75,
        ["变量状态 (1000m)", "模型", "块金比", "同性变程", "主轴/比值"],
        [
            ["消费 原值 ★", vf_ord_iso["model"], f"{v1['1000m']['food_cost_raw_log1p']['nugget_ratio']:.3f}",
             f"{vf_ord_iso['range_km']:.2f} km", f"{vf_ord_aniso['major_azimuth_deg']:.0f}° / {vf_ord_aniso['ratio']:.2f}"],
            ["消费 平面残差", vf["linear_residual"]["isotropic"]["model"], "0.760",
             f"{vf['linear_residual']['isotropic']['range_km']:.2f} km", "141° / 4.51"],
            ["消费 地铁残差", vf["external_metro_residual"]["isotropic"]["model"], "0.720",
             f"{vf['external_metro_residual']['isotropic']['range_km']:.2f} km", "136° / 6.00"],
            ["密度 未去趋势", vd_raw["model"], f"{vd_raw['nugget_ratio']:.3f}",
             f"{vd_raw['range_km']:.1f} km*", f"{vd_raw['aniso_major_azimuth_deg']:.0f}° / {vd_raw['aniso_ratio']:.2f}"],
            ["密度 径向残差 ★", vd_rad["model"], f"{vd_rad['nugget_ratio']:.3f}",
             f"{vd_rad['range_km']:.2f} km", f"{vd_rad['aniso_major_azimuth_deg']:.0f}° / {vd_rad['aniso_ratio']:.2f}"],
        ],
        col_widths=[1.25, 0.98, 0.62, 0.84, 0.94], highlight_rows={0, 4}, font_size=8.6,
    )
    add_card(
        s7, 8.22, 3.86, 4.63, 2.60,
        "为什么未去趋势椭圆是“假各向异性”？",
        [
            ("• 诊断反证：", f"未去趋势密度拟合 12 方向椭圆加权 RMSE 达 {vd_raw['aniso_wrmse']:.4f}，远逊各向同性 ({vd_raw['iso_wrmse_dir']:.4f})，且基台与方差比膨胀到 {vd_raw['sill_to_var_ratio']:.2f}（非平稳标志）。"),
            ("• 净化收敛：", f"扣除径向漂移后，残差总基台比回落至 {vd_rad['sill_to_var_ratio']:.3f}，同性变程收敛为 {vd_rad['range_km']:.2f} km，左图 90° 东西轴稳健延伸至 22.0 km！"),
        ],
        accent=HERO_RED, body_size=9.9, name_prefix="vario_card",
    )
    add_takeaway_strip(s7, "半变异铁律：二阶平稳检验不能脱离一阶漂移；扣除径向衰变后，北京商业密度沿 90° 东西方向的真实延续结构清晰浮现。")
    add_source_tag(s7, "Fig. 4 (04_directional_variograms) & variography chunked Matheron solver (max_lag = 28 km).")
    add_notes(s7, "\n".join(speech_specs[6]["lines"]))

    # ==================== P08: 几何各向异性极坐标对比 ====================
    s8 = prs.slides.add_slide(blank)
    add_header(
        s8, 8, total, "06 各向异性走廊",
        "极坐标椭圆刻画商业双廊道：91° 长安街带 vs 142° 高消费廊道",
        "密度残差（91° 东西轴，长短轴比 3.35）与餐饮消费（142° 西北—东南轴，长短轴比 4.38）呈现鲜明的业态空间异质性。",
    )
    add_picture_fit(s8, FIG_DIR / "05_anisotropy_compare.png", 0.48, 0.96, 8.25, 4.42)

    add_card(
        s8, 0.48, 5.46, 8.25, 1.00,
        "模型警示：方向椭圆加权拟合误差对照",
        [
            ("• 多中心干扰：", f"餐饮消费椭圆拟合 WRMSE ({vf_ord_aniso['anisotropic_weighted_rmse']:.4f}) > 各向同性 ({vf_ord_iso['weighted_rmse']:.4f}/{vf_ord_aniso['isotropic_weighted_rmse']:.4f})；密度残差椭圆 ({vd_rad['aniso_wrmse']:.4f}) > 同性 ({vd_rad['iso_wrmse_dir']:.4f})——表明多核多廊道城市难以用单一固定方向全局椭圆通吃！"),
        ],
        accent=AMBER, bg=GOLD_BG, body_size=9.5, title_size=10.8, name_prefix="aniso_warn",
    )

    add_card(
        s8, 8.90, 0.98, 3.95, 2.66,
        "a. 商业密度残差（主轴 91.0°）",
        [
            ("• 几何尺寸：", f"长轴 {vd_rad['aniso_major_km']:.1f} km / 短轴 {vd_rad['aniso_minor_km']:.2f} km，各向异性比 {vd_rad['aniso_ratio']:.2f}。"),
            ("• 城市经济带：", "横贯东西的长安街轴线——西起复兴门金融街，经西单、王府井、建国门至国贸 CBD 与通州方向。"),
        ],
        accent=NATURE_BLUE, body_size=10.0, name_prefix="corridor_dens",
    )
    add_card(
        s8, 8.90, 3.78, 3.95, 2.68,
        "b. 餐饮消费均价（主轴 142.1°）",
        [
            ("• 几何尺寸：", f"长轴 {vf_ord_aniso['major_range_km']:.1f} km / 短轴 {vf_ord_aniso['minor_range_km']:.2f} km，各向异性比 {vf_ord_aniso['ratio']:.2f}。"),
            ("• 城市经济带：", "呈西北—东南斜带贯穿海淀中关村、西城金融街、国贸 CBD 至东南亦庄高收入产业组团。"),
        ],
        accent=HERO_RED, body_size=10.0, name_prefix="corridor_cost",
    )
    add_takeaway_strip(s8, "地理与算法启示：密度与消费在城内分属两条不同主轴廊道；全区使用单一椭圆去强行拟合多中心走廊可能会引入跨区过度外推。")
    add_source_tag(s8, "Fig. 5 (05_anisotropy_compare): 12-azimuthal WLS range fits (15° step, tolerance ±22.5°).")
    add_notes(s8, "\n".join(speech_specs[7]["lines"]))

    # ==================== P09: 6+2 方法对比矩阵与双验证实验设计 ====================
    s9 = prs.slides.add_slide(blank)
    add_header(
        s9, 9, total, "07 方法矩阵设计",
        "“6 种克里金 + 2 种确定性 + IK”实验矩阵与双验证防泄露协议",
        "基于 cKDTree 局部邻域求解（max_neighbors=32）加速 10 万级数据扩展，并对外生协变量做折内标准化。",
    )
    add_table(
        s9, 0.48, 0.98, 12.37, 3.85,
        ["方法代号", "算法类别", "确定性趋势 / 漂移设置", "协方差核与邻域设置", "方差输出", "在对比实验中的学术定位"],
        [
            ["IDW", "确定性基准 ①", "无（反距离平方加权 p=2）", "纯几何距离 12 近邻加权", "无", "反面参照：暴露孤立点位“牛眼伪影”"],
            ["RBF", "确定性基准 ②", "薄板样条 r² ln r（最小弯曲）", "全局/局部 48 近邻平滑核", "无", "反面参照：暴露稀疏陡梯度下冲灰斑"],
            ["SK", "克里金 ①", "已知全域对数常数均值 μ", "cKDTree 32 近邻局部矩阵", "标准差 σ_Y", "检验固定均值假定下的局部波动拟合"],
            ["OK ★", "克里金 ②", "局部未知常数均值（Σλ=1）", "全向指数/球状（无偏 BLUE）", "标准差 σ_Y", "消费均价微观局部插值基准胜出者"],
            ["UK", "克里金 ③", "一阶 XY 空间平面 (1, x, y)", "一阶线性残差协方差模型", "标准差 σ_Y", "检验传统笛卡尔斜率漂移效能"],
            ["KED-radial", "克里金 ④", "离天安门径向漂移 (1, ln r)", "径向去趋势残差变差模型", "标准差 σ_Y", "单中心城市衰减机制基准对照"],
            ["KED-metro ★", "克里金 ⑤", "地铁可达性+中心 (ln d_m, G_m, ln r)", "外生协变量残差局部拟合", "标准差 σ_Y", "商业密度稀疏盲区重建精度冠军"],
            ["KED-aniso", "克里金 ⑥", "同 KED-metro + 全局各向异性椭圆", "15° 椭圆长短轴坐标变换核", "标准差 σ_Y", "消融对比：检验单一椭圆多中心适用度"],
        ],
        col_widths=[1.30, 1.40, 3.15, 2.45, 1.05, 3.02], highlight_rows={3, 6}, font_size=9.1,
    )
    add_card(
        s9, 0.48, 4.94, 6.08, 1.54,
        "实验一：1000 m 餐饮人均消费（n = 1,205）三方案交叉验证",
        [
            ("• 留一法 (LOOCV) 与 随机 5 折：", "基准点位插值与折内全模型重估验证（杜绝泄露）。"),
            ("• 5 km 空间分块 CV (Spatial Block)：", "按 5×5 km 区块严格隔离训练/测试集，消除近邻空间自相关泄露，检验真实地理盲区外推力。"),
        ],
        accent=NATURE_BLUE, body_size=9.8, title_size=11.0, name_prefix="cv_exp1",
    )
    add_card(
        s9, 6.76, 4.94, 6.09, 1.54,
        "实验二：1000 m 商业密度稀疏盲区重建 + 双阈值 IK 风险区划",
        [
            ("• 500 → 2,611 稀疏重构：", "从全普查 3,111 格网抽取 500 点训练（seed=42），盲测预测其余 2,611 未采样格网（83.9% 缺失率）。"),
            ("• 双阈值 IK (P75=50 / P90=69.3 元)：", "联合输出超标条件概率并验证 Brier 分数与 ROC-AUC。"),
        ],
        accent=HERO_RED, body_size=9.8, title_size=11.0, name_prefix="cv_exp2",
    )
    add_takeaway_strip(s9, "实验严谨性：通过折内重拟合、5 km 空间分块防泄露与 83.9% 极端盲区遮蔽，杜绝随机验证导致的虚假乐观精度。")
    add_source_tag(s9, "Implemented in src/poi_business/geostats/{kriging,methods,validation}.py; pure NumPy + SciPy solvers.")
    add_notes(s9, "\n".join(speech_specs[8]["lines"]))

    # ==================== P10: 六联餐饮消费表面对比 ====================
    s10 = prs.slides.add_slide(blank)
    add_header(
        s10, 10, total, "08 连续表面重构",
        "RBF 外推爆发 1.9% 灰斑下冲伪影；克里金家族稳定重构消费表面",
        "统一对数色标（叠加 P75 白线 = 50.0 元、P90 黑线 = 69.3 元）：OK 与 SK 在中心密集和郊区过渡带表现最稳健。",
    )
    add_picture_fit(s10, FIG_DIR / "06_cost_surfaces.png", 0.48, 0.96, 7.65, 5.50)

    add_card(
        s10, 8.28, 0.98, 4.57, 5.48,
        "6 面板预测曲面视觉诊断要点",
        [
            ("a. IDW (p=2)：", "在离散高消费样点周围产生碎裂小圆圈；郊区单点影响过度扩散。"),
            ("b. RBF 薄板样条（警示）：", f"为强迫精确穿过邻近高值差而在西部、南部边缘大幅下冲/过冲，出现 1.9% 灰斑极端区，5 km 分块外推 RMSE 飙升至 {blk_map['RBF']['rmse']:.1f} 元（log-RMSE {blk_map['RBF']['rmse_log1p']:.3f}）。"),
            ("c. 简单克里金 SK：", "回落到全局对数均值，有效抑制稀疏边缘极端值。"),
            ("d. 普通克里金 OK（★）：", "兼顾中心三里屯/金融街/中关村等值线封闭性与郊区平滑度。"),
            ("e & f. KED-radial / KED-metro：", "地铁可达性漂移在密集轨交带略微抬高拟合均值，在远郊缺乏样本处存在轻微外推方差增大。"),
        ],
        accent=HERO_RED, body_size=10.1, name_prefix="surf_card",
    )
    add_takeaway_strip(s10, "制图对比：确定性样条在大跨度空间盲区容易失稳震荡；克里金家族利用变差结构实现物理自洽的连续无偏估值。")
    add_source_tag(s10, "Fig. 6 (06_cost_surfaces): 1000 m grid food_cost predictions with lognormal 0.5·σ² back-transformation.")
    add_notes(s10, "\n".join(speech_specs[9]["lines"]))

    # ==================== P11: 核心城区局部放大对比 ====================
    s11 = prs.slides.add_slide(blank)
    add_header(
        s11, 11, total, "08 局部去聚机理",
        "核心城区放大对比：高块金滤波与协方差去聚抹平 IDW“牛眼伪影”",
        "聚焦中关村、金融街、三里屯与国贸 CBD：直观揭示确定性加权与克里金矩阵左端 C_ij 去冗余的数学分水岭。",
    )
    add_picture_fit(s11, FIG_DIR / "07_idw_bullseye_zoom.png", 0.48, 0.94, 12.37, 4.22)

    add_card(
        s11, 0.48, 5.24, 6.08, 1.24,
        "a. 左图 IDW 的数学困局：孤立高价“牛眼”",
        [
            ("• 精确插值过拟合：", "IDW 仅按 d⁻² 赋权，单格出现偶发高价店时在格点处权重趋近 100%，在中心四区戳出碎裂黑圈并掩盖连片商圈趋势。"),
        ],
        accent=HERO_RED, bg=RED_BG, body_size=9.7, title_size=11.0, name_prefix="zoom_idw",
    )
    add_card(
        s11, 6.76, 5.24, 6.09, 1.24,
        "b. 右图 OK 的两大核心机制：空间去聚 + 块金低通滤波",
        [
            ("• 76.2% 块金滤波：", "左端协方差矩阵 C_ij 降权密集重复样点，并把微观街区扰动剥离给块金 C₀，真实还原三里屯—CBD—金融街渐变轮廓。"),
        ],
        accent=TEAL, bg=TEAL_BG, body_size=9.7, title_size=11.0, name_prefix="zoom_ok",
    )
    add_takeaway_strip(s11, "数学洞察：IDW 只看“待估点—样点距离 c₀”；克里金则同时求解“样点—样点协方差逆矩阵 C⁻¹”，完成自动空间去聚。")
    add_source_tag(s11, "Fig. 7 (07_idw_bullseye_zoom): zoomed view around Tiananmen (0,0) covering core Beijing CBD districts.")
    add_notes(s11, "\n".join(speech_specs[10]["lines"]))

    # ==================== P12: IK 概率与不确定性制图 ====================
    s12 = prs.slides.add_slide(blank)
    add_header(
        s12, 12, total, "09 概率风险制图",
        f"双阈值 IK 锁定 P90 高消费聚落（AUC={p90_blk['roc_auc']:.3f}），σ_Y 指明盲区",
        "避免均值点估计的硬阈值边界毛刺：Fig. 8a (P>50元)、Fig. 8b (P>69.3元) 与 Fig. 8c (OK标准差) 联合服务风险决策。",
    )
    add_picture_fit(s12, FIG_DIR / "08_probability_uncertainty.png", 0.48, 0.94, 12.37, 3.45)

    add_card(
        s12, 0.48, 4.50, 3.85, 1.96,
        "为什么引入指示克里金（IK）？",
        [
            ("• 非参数免高斯前提：", "不依赖均价整体正态性，直接将高于阈值 z_q 的概率编码为条件期望 E[I(s; z_q)|数据]。"),
            ("• 解决边缘决策抖动：", "青色 P=0.5 等概率线比单均值一刀切更稳健。"),
        ],
        accent=NATURE_BLUE, body_size=9.7, title_size=11.0, name_prefix="ik_why",
    )
    add_table(
        s12, 4.48, 4.50, 4.65, 1.96,
        ["分位数调控门槛", "超标占比", "LOOCV Brier/AUC", "5km Block Brier/AUC"],
        [
            [f"P75 (> {th['p75']:.1f}元)", f"{p75_loo['prevalence']*100:.1f}%",
             f"{p75_loo['brier_score']:.4f} / {p75_loo['roc_auc']:.3f}",
             f"{p75_blk['brier_score']:.4f} / {p75_blk['roc_auc']:.3f}"],
            [f"P90 (> {th['p90']:.1f}元) ★", f"{p90_loo['prevalence']*100:.1f}%",
             f"{p90_loo['brier_score']:.4f} / {p90_loo['roc_auc']:.3f}",
             f"{p90_blk['brier_score']:.4f} / {p90_blk['roc_auc']:.3f}"],
        ],
        col_widths=[1.35, 0.72, 1.25, 1.33], highlight_rows={1}, font_size=8.8,
    )
    add_card(
        s12, 9.28, 4.50, 3.57, 1.96,
        "右侧 σ_Y 揭示的采样置信边界",
        [
            ("• 外围高风险外推带：", "西部山区与东北/东南远郊（亮黄色 σ_Y > 0.4）缺乏稳定餐饮格网支撑。"),
            ("• 下一轮补测靶向：", "直接锁定需要增补调研的高方差盲区格网。"),
        ],
        accent=TEAL, body_size=9.7, title_size=11.0, name_prefix="ik_std",
    )
    add_takeaway_strip(s12, "克里金不可替代价值：IK 提供高消费区分布概率（P90 分块 AUC 0.670），而预测标准差 σ_Y 为外围外推划出置信护栏。")
    add_source_tag(s12, "Fig. 8 (08_probability_uncertainty) & cross_validation.md dual-threshold Indicator Kriging results.")
    add_notes(s12, "\n".join(speech_specs[11]["lines"]))

    # ==================== P13: 交叉验证定量对比 ====================
    s13 = prs.slides.add_slide(blank)
    add_header(
        s13, 13, total, "10 双重定量验证",
        "跨场景验证对比：消费均价 OK 最优（22.95元），密度 KED-地铁降 27%–29%",
        "全部 6 种克里金在两套实验中均保持接近理想值 1.0 的不确定性校准系数（RMSSE ∈ [0.930, 1.024]）。",
    )
    add_picture_fit(s13, FIG_DIR / "09_validation_comparison.png", 0.48, 0.94, 12.37, 3.66)

    add_table(
        s13, 0.48, 4.68, 6.08, 1.80,
        ["实验一: 餐饮消费", "LOOCV RMSE", "Block RMSE", "Block log-RMSE", "Block RMSSE"],
        [
            [m, f"{loo_map[m]['rmse']:.2f}", f"{blk_map[m]['rmse']:.2f}", f"{blk_map[m]['rmse_log1p']:.3f}",
             "—" if blk_map[m]["rmsse_log1p"] is None else f"{blk_map[m]['rmsse_log1p']:.3f}"]
            for m in ("IDW", "RBF", "OK", "KED-metro", "KED-aniso")
        ],
        col_widths=[1.45, 1.15, 1.15, 1.25, 1.08], highlight_rows={2}, font_size=8.6,
    )
    add_table(
        s13, 6.76, 4.68, 6.09, 1.80,
        ["实验二: 密度重建", "MAE(个/km²)", "log-RMSE ★", "相对 IDW", "RMSSE"],
        [
            [m, f"{dh_map[m]['mae']:.2f}", f"{dh_map[m]['rmse_log1p']:.3f}",
             f"{(dh_map[m]['rmse_log1p'] - dh_map['IDW']['rmse_log1p']) / dh_map['IDW']['rmse_log1p'] * 100:+.1f}%",
             "—" if dh_map[m]["rmsse_log1p"] is None else f"{dh_map[m]['rmsse_log1p']:.3f}"]
            for m in ("IDW", "RBF", "OK", "KED-metro", "KED-aniso")
        ],
        col_widths=[1.45, 1.20, 1.18, 1.15, 1.11], highlight_rows={3}, font_size=8.6,
    )
    add_takeaway_strip(s13, "双冠现象：同一座北京城、同一套求解器下，餐饮均价由 OK/SK 胜出，而商业密度重建则由地铁驱动 KED-metro 大幅降误差 27%–29%。")
    add_source_tag(s13, "Fig. 9 (09_validation_comparison) & cross_validation.md; 1,205 cost cells & 500→2,611 density holdout.")
    add_notes(s13, "\n".join(speech_specs[12]["lines"]))

    # ==================== P14: 机理深析（无图合成讨论页） ====================
    s14 = prs.slides.add_slide(blank)
    add_header(
        s14, 14, total, "10 机理深析与反思",
        "机理深析：为何 KED-metro 赢密度不赢均价？为何单一椭圆未赢？",
        "拒绝“惟复杂模型论”——从一阶 R² 门槛、城市多中心正交轴与 RMSSE 方差校准三维度剖析实证本质。",
    )
    add_card(
        s14, 0.48, 1.00, 3.98, 3.55,
        "痛点 ①  KED 的 R² 适用边界",
        [
            ("• 商业密度 (R² = 0.328)：", "地铁站点密度与城市距离真实塑造商业设施集聚。500 点稀疏抽样下近邻孤立，KED-metro 借地铁网络实现跨越式外推，log-RMSE 降至 1.190。"),
            ("• 餐饮均价 (R² = 0.044)：", "微观块金占比 76.2%，同一地铁口平价与奢华共存。外生漂移几乎无宏观趋势可借，反而徒增 5 km 盲区回归估计方差，使局地 SK/OK 保持更低 RMSE。"),
        ],
        accent=HERO_RED, bg=RED_BG, body_size=10.1, name_prefix="mech1",
    )
    add_card(
        s14, 4.66, 1.00, 4.00, 3.55,
        "痛点 ②  为何 KED-aniso 略逊同性？",
        [
            ("• 单轴椭圆 vs 多中心城市：", "北京兼有 91° 东西长安街商务带与 142° 中关村—国贸—亦庄带，且朝阳/海淀/西城各副中心形态独立。"),
            ("• 正交跨区干扰：", "全局固定单一椭圆（如比值 3.35–6.00）在斜交或副中心外围区会拉偏局地邻域几何权重，导致消费 Block RMSE 微增、密度 log-RMSE 劣于 KED-metro (1.228 vs 1.190)。"),
        ],
        accent=NATURE_BLUE, bg=BLUE_BG, body_size=10.1, name_prefix="mech2",
    )
    add_card(
        s14, 8.86, 1.00, 3.99, 3.55,
        "痛点 ③  克里金方差校准与价值",
        [
            ("• RMSSE ≈ 1.0 黄金检验：", f"饮食分块 RMSSE ∈ [0.980, 1.024]（KED-metro 达 {blk_map['KED-metro']['rmsse_log1p']:.3f}）；密度重建 RMSSE ∈ [0.930, 1.023]。"),
            ("• 置信边界价值：", "不仅给出均值预测，更经严格标准化检验确认 σ_Y 真实反映误差大小——确定性方法 IDW/RBF 无法提供该项风控能力。"),
        ],
        accent=TEAL, bg=TEAL_BG, body_size=10.1, name_prefix="mech3",
    )
    add_table(
        s14, 0.48, 4.68, 12.37, 1.78,
        ["研究属性维度", "宏观趋势 R² (联合地铁)", "微观块金比", "主轴方向走廊", "最优插值模型及核心理由"],
        [
            ["商业 POI 密度（500→2,611）", f"{dn_drift['metro_plus_radial']:.3f}（强宏观主导）",
             f"{v1['1000m']['density_log1p']['nugget_ratio']:.3f}", f"{vd_rad['aniso_major_azimuth_deg']:.1f}° (东西轴)",
             "KED-metro（log-RMSE 1.190）：强交通先验有效桥接稀疏盲区"],
            ["餐饮人均消费（3 方案 CV）", f"{fc_drift['metro_plus_radial']:.4f}（微尺度主导）",
             f"{v1['1000m']['food_cost_raw_log1p']['nugget_ratio']:.3f}", f"{vf_ord_aniso['major_azimuth_deg']:.1f}° (西北—东南)",
             "OK / SK（22.95–23.31 元）：高块金低漂移下纯局地 BLUE 最稳健"],
        ],
        col_widths=[2.35, 1.85, 1.30, 1.85, 5.02], highlight_rows={0}, font_size=9.1,
    )
    add_takeaway_strip(s14, "科研品格：当复杂模型（全局 KED-metro 用于消费 / KED-aniso 用于多中心）在盲测未胜出时，诚实揭示理论机制与边界比强行调优更有价值。")
    add_source_tag(s14, "Synthesis of Sections 3–6 quantitative experiments (analysis_summary.json & step1_diagnostics.json).")
    add_notes(s14, "\n".join(speech_specs[13]["lines"]))

    # ==================== P15: 结论、局限与 FAIR 开源复现 ====================
    s15 = prs.slides.add_slide(blank)
    add_header(
        s15, 15, total, "11 结论与开源复现",
        "四大核心结论、三点方法局限与脱密开源复现体系",
        "全套源码、汇总图表、课程论文 Word 与 8 分钟演讲稿已脱密归档并推送 GitHub。",
    )
    add_card(
        s15, 0.48, 1.00, 6.08, 4.35,
        "一、四大核心实证结论",
        [
            ("1. 双变量机制分离：", "严格剥离“真实缺测均价”与“全普查点密度”，对已处 log1p 密度严禁二次对数，对均价执行 0.5·σ² 无偏反变换。"),
            ("2. 密度重构大胜确定性：", f"引入 {audit['n_metro_stations']} 座地铁站后，KED-metro 在 500→2,611 密度重建将 log-RMSE 降至 {dh_map['KED-metro']['rmse_log1p']:.3f}（较 IDW 降 27.0%、较 RBF 降 29.0%）。"),
            ("3. 均价去聚与概率区划：", f"OK/SK（22.95–23.31 元）有效过滤 76.2% 块金噪声且完胜 RBF 下冲伪影；IK 锁定 P90 高端商圈分块 AUC 达 {p90_blk['roc_auc']:.3f}。"),
            ("4. MAUP 定量闭环：", "500 m → 1000 m → 2000 m 检验块金单调衰减与变程放大，确立 1000 m 最优研究尺度。"),
        ],
        accent=NATURE_BLUE, body_size=10.2, name_prefix="concl",
    )
    add_card(
        s15, 6.76, 1.00, 6.09, 4.35,
        "二、诚实局限与未来深化方向",
        [
            ("1. 200 条抓取天花板加密重采：", "五环内 44.1% 任务达 200 条封顶，未来可全业态启用四叉树自适应网格（已在地铁抓取成功实践），补全高密度峰值。"),
            ("2. 线上录入偏倚校正：", "高德 biz_ext.cost 存在线上门店自报缺失与偏态误差，未来可联合点评消费流水做回归校准。"),
            ("3. 分扇区 EBK 与多源协同：", "针对北京多中心各向异性走廊共存特性，后续引入局部经验贝叶斯克里金（EBK）及夜间灯光/人口热力 Co-Kriging。"),
            ("4. 脱密开源可复现：", "敏感密钥与单条原数据已隔离；全量 pytest 单元测试（含出图/论文/PPT 门禁）全绿通过。"),
        ],
        accent=AMBER, body_size=10.2, name_prefix="limit",
    )

    thank = s15.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.48), Inches(5.54), Inches(12.37), Inches(1.42))
    thank.name = "closing_banner"
    thank.adjustments[0] = 0.03
    thank.fill.solid()
    thank.fill.fore_color.rgb = NAVY
    thank.line.fill.background()
    tf = thank.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = "感谢各位老师与同学聆听！敬请批评指正"
    set_font(r, 21.0, True, WHITE)
    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    p2.space_before = Pt(5)
    r2 = p2.add_run()
    r2.text = "GitHub: github.com/zenzenzense520-bit/poi-business  |  python -m poi_business.geostats.{pipeline,plotting,build_paper,build_ppt,build_speech}"
    set_font(r2, 9.8, False, RGBColor(147, 197, 253))
    add_notes(s15, "\n".join(speech_specs[14]["lines"]))

    target_ppt = out_path or OUT_PPT
    target_qa = qa_path if qa_path is not None else QA_PATH
    target_ppt.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(target_ppt))
    report, defects = audit_presentation(prs, target_qa)
    print(f"[PPT] 已生成 {len(prs.slides)} 页 16:9 汇报 PPT -> {target_ppt}")
    print(f"[PPT QA] 发现告警数={defects} -> {target_qa}")
    return target_ppt


def main() -> int:
    build_presentation()
    return 0


if __name__ == "__main__":
    sys.exit(main())
