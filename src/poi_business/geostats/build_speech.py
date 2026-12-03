"""build_speech.py - 生成与 15 页汇报 PPT 严格同步的 8 分钟逐句演讲稿及高频答辩 Q&A 手册（Markdown + Word）。

用法:
  uv run python -m poi_business.geostats.build_speech
输出:
  docs/北京商业POI空间结构_PPT逐句演讲稿_8分钟卡秒版.md
  docs/北京商业POI空间结构_PPT逐句演讲稿_8分钟卡秒版.docx
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor

from .build_paper import add_heading_cn, add_page_number_footer, add_para_cn, add_three_line_table, set_east_asia_font
from .build_ppt import DATA_GEOSTATS, DOCS_DIR, OUTPUTS_GEOSTATS, get_speech_specs

SPEECH_MD_NAME = "北京商业POI空间结构_PPT逐句演讲稿_8分钟卡秒版.md"
SPEECH_DOCX_NAME = "北京商业POI空间结构_PPT逐句演讲稿_8分钟卡秒版.docx"


def _load_json(name: str) -> dict[str, Any]:
    for base in (OUTPUTS_GEOSTATS, DATA_GEOSTATS):
        p = base / name
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"未找到地统计结果文件: {name}")


def _build_defense_qa() -> list[dict[str, str]]:
    audit = _load_json("data_audit.json")
    step1 = _load_json("step1_diagnostics.json")
    summary = _load_json("analysis_summary.json")

    sc1000 = audit["scales"]["1000m"]
    v1 = step1["variograms"]
    dn_drift = summary["density_drift_r2"]
    fc_drift = summary["food_cost_drift_r2"]
    th = summary["food_cost_thresholds_yuan"]

    blk_ok = next(c for c in summary["cv_food_cost"]["spatial_block_5km"]["continuous"] if c["method"] == "OK")
    blk_sk = next(c for c in summary["cv_food_cost"]["spatial_block_5km"]["continuous"] if c["method"] == "SK")
    blk_ked_m = next(c for c in summary["cv_food_cost"]["spatial_block_5km"]["continuous"] if c["method"] == "KED-metro")
    blk_rbf = next(c for c in summary["cv_food_cost"]["spatial_block_5km"]["continuous"] if c["method"] == "RBF")
    dh_ked_m = next(c for c in summary["density_holdout_500_to_2611"] if c["method"] == "KED-metro")
    dh_ked_a = next(c for c in summary["density_holdout_500_to_2611"] if c["method"] == "KED-aniso")
    dh_idw = next(c for c in summary["density_holdout_500_to_2611"] if c["method"] == "IDW")
    dh_rbf = next(c for c in summary["density_holdout_500_to_2611"] if c["method"] == "RBF")
    p90_blk = summary["cv_food_cost"]["spatial_block_5km"]["indicator"][1]

    return [
        {
            "q": "Q1（最核心必考题）：为什么同一套 KED-metro 模型，在商业密度 500→2,611 重建中大幅领先（log-RMSE = 1.190，较 IDW 降 27%），但在餐饮人均消费交叉验证中却略逊于简单的 OK/SK？",
            "point": "考察“外生漂移克里金适用边界”与“一阶确定性漂移解释率 R² 门槛”的科学判断力。",
            "a": (
                f"核心原因在于两类区域化变量背后截然不同的城市地理生成机制。在商业 POI 密度场中，轨道交通站点密度与到天安门距离高度塑造了商业设施集聚格局，联合外生漂移解释了 {dn_drift['metro_plus_radial']*100:.1f}% 的空间总方差（R² = {dn_drift['metro_plus_radial']:.3f}）；当样本仅剩 500 个稀疏格网（83.9% 缺失）时，纯靠邻近插值的 IDW（log-RMSE = {dh_idw['rmse_log1p']:.3f}）和 RBF（{dh_rbf['rmse_log1p']:.3f}）失去支撑，而 KED-metro 借助全城 {audit['n_metro_stations']} 座地铁站的强先验外推将 log-RMSE 压低到 {dh_ked_m['rmse_log1p']:.3f}。\n"
                f"相反，餐饮人均消费在 1000 m 尺度下呈极高的微观块金特征（块金比 {v1['1000m']['food_cost_raw_log1p']['nugget_ratio']*100:.1f}%），地铁+径向漂移联合解释率仅为 R² = {fc_drift['metro_plus_radial']:.4f}——因为同一地铁出口周边同时密集分布 20 元快餐与 200 元高端正餐，消费高低取决于街区业态定位而非站距远近。当确定性趋势几乎为零时，强行在 5 km 无观测分块外推区估计多参数漂移回归，反而引入了回归方差放大，导致 KED-metro 的分块 RMSE（{blk_ked_m['rmse']:.2f} 元）高于更简洁的局地 SK/OK（{blk_sk['rmse']:.2f}–{blk_ok['rmse']:.2f} 元）。这正反证明：KED 不是无条件优胜，只有在有效协变量下才发挥决定性威力。"
            ),
        },
        {
            "q": "Q2：如何定量证明商业密度“未去趋势前的各向异性”是假象？去趋势之后揭示的 91° 与 142° 又各自代表什么？",
            "point": "考察一阶矩（全局趋势 m(s)）与二阶矩（残差自相关 ε(s)）的理论解耦基本功。",
            "a": (
                "未去趋势直接对 log_density 拟合半变异函数时，全向变程直接撞死在优化上限 84.0 km（基台与样本方差比膨胀至 1.478），说明数据违反二阶平稳假定；更致命的是，其 12 方向几何各向异性椭圆模型对实验点的加权拟合 RMSE 高达 0.7840，比简单各向同性模型（0.2066）还显著恶化。这是因为城市中心的强径向衰减梯度混入了二阶矩平方差计算，伪造了长轴超百公里的“表观假各向异性”。\n"
                "当扣除中心衰减与外生趋势后，残差半变异函数变程立即回落收敛到 11.68 km（sill/var = 0.953），四方向实验曲线全部稳健达到水平基台，此时极坐标椭圆才露出真实城市商业脊梁：商业密度主轴沿 91.0° 东西向延伸（比值 3.35），精准对应复兴门金融街—王府井—国贸 CBD 长安街东西商业走廊；餐饮消费则呈 142.1° 西北—东南斜向轴（比值 4.38），对应海淀中关村—西城—国贸—亦庄高收入经济走廊。"
            ),
        },
        {
            "q": "Q3：既然识别出了 91° 和 142° 商业走廊，为什么在交叉验证里叠加了椭圆协方差的 KED-aniso 反而不如各向同性变体？",
            "point": "考察全局单一椭圆核在多中心大都市跨扇区预测中的局限性。",
            "a": (
                f"原因在于北京市是多组团、多廊道共存的特大城市，而不是单方向拉长的均匀矿带。商业密度既有 91° 长安街东西主轴，又有东北向望京、西北向中关村等独立商业副中心；餐饮消费虽有 142° 主轴，但其 12 方向各向异性拟合误差（{summary['variograms_food_cost_1000m']['ordinary_log1p']['anisotropy']['anisotropic_weighted_rmse']:.4f}）本来就略高于各向同性基准（{summary['variograms_food_cost_1000m']['ordinary_log1p']['anisotropy']['isotropic_weighted_rmse']:.4f}）。\n"
                f"当我们强制全城所有待估点共享同一组全局固定倾角与长短轴比（如 3.35 或 6.00）时，跨扇区或副中心邻域会产生权重错配，从而导致轻微的样本外过拟合（消费分块 RMSE 升至 24.76 元；密度 log-RMSE {dh_ked_a['rmse_log1p']:.3f} 劣于同性 KED-metro 的 {dh_ked_m['rmse_log1p']:.3f}）。因此先用地铁与径向漂移扣除宏观结构，再配合 cKDTree 局部各向同性核，在多中心都市空间表现出最强的外推鲁棒性。"
            ),
        },
        {
            "q": "Q4：城市商业 POI 是离散点过程聚合产物，而非天然连续气象场，你们如何应对二阶平稳假定与 MAUP 可塑性面积单元问题？",
            "point": "考察都市大数据引入地统计学时的学术严谨性与尺度稳健性检验。",
            "a": (
                "我们从研究设计与定量对照两个层面正面回应这一核心学术命题：首先在变量构造上严格区分“真实稀疏标记属性（餐饮人均消费，格网内部取均值/中位数仅观测 1,205 格）”与“点过程聚合密度（poi_density_km2）”，避免把零值或人为计数直接等同于连续物理浓度；其次专门开展 500 m（12,342 格）、1000 m（3,111 格）与 2000 m（806 格）三尺度 MAUP 敏感性实验。\n"
                "结果证实存在清晰的支撑域尺度律：随着格网扩大，餐饮消费块金比从 0.882 降至 0.762 再至 0.631，商业密度原生块金比从 0.565 降至 0.409 再至 0.257，有效变程成倍放大（4.26→10.27→16.66 km），密度径向 R² 从 0.160 升至 0.301。选择 1000 m 是精确权衡的结果：500 m 稳定消费格网覆率仅 13.7%（过高随机块金），2000 m 又会把中关村/五道口、国贸/三里屯过度混并，唯独 1000 m 保留 38.7% 样本覆盖与独立商圈辨识力。"
            ),
        },
        {
            "q": "Q5：高德 POI 数据存在单格 200 条上限与 biz_ext 空列表 [] 等瑕疵，你们做了哪些工程清洗与防止双重对数变换的保障？",
            "point": "考察数据生成审计（DGP）、边界异常处理与 Trans-Gaussian 反变换规范。",
            "a": (
                "我们在数据合并环节（merge.py）做了三层防呆与审计：第一，解析 biz_ext.cost 与 rating 时专门编写 _parse_positive_float 过滤高德缺省返回的空列表 []、空串、NaN 及非正异常值，提取出 27,434 条有效消费与 67,400 条有效评分；第二，回溯 progress.json 发现 882 个（网格×业态）爬取任务中有 389 个（44.1%）触及 200 条爬行上限，明确五环内密度峰存在一定删失，为此另外编写了带四叉树自适应加密的 fetch_metro 抓取出 397 座完整运营地铁站作无截断外生协变量；\n"
                "第三，算法求解器严格禁止对已处 log1p 尺度的变量重复取对数，只在原始正值建模分支完成 Y = ln(1+Z) 克里金求解后，按照 Jensen 不等式修正公式 exp(μ̂_Y + 0.5·σ̂_Y²) − 1 反变换回原始人民币元或密度单位。"
            ),
        },
        {
            "q": "Q6：为什么要额外设计 5 km 空间分块交叉验证？如何看待薄板样条 RBF 在分块验证中的突然崩溃？",
            "point": "考察空间数据泄露防范意识与确定性外推失稳机制。",
            "a": (
                f"传统 LOOCV 或随机 5 折交叉验证在密集城市网格中往往存在相邻像素泄露风险——测试格网极可能紧贴同一商圈内的训练格网，导致精度虚高。引入 5×5 km Spatial Block CV 后，整个地理区块被成片挖空，迫使模型检验“真正在无样点盲区外推”的硬实力。\n"
                f"实验显示：薄板样条 RBF 在随机 5 折下 RMSE 尚为 27.48 元，一旦进入 5 km 空间分块外推立刻崩盘恶化到 {blk_rbf['rmse']:.2f} 元（log-RMSE 跳升至 {blk_rbf['rmse_log1p']:.3f}），表面出现 1.9% 极端灰斑下冲/过冲伪影；这是因为薄板样条最小化二阶曲率能量，在无观测支撑的陡梯度区块边缘发生剧烈振荡。反观克里金（SK/OK）依靠有限变程与均值回归特性，在分块盲测仍稳定守住 {blk_sk['rmse']:.2f}–{blk_ok['rmse']:.2f} 元。"
            ),
        },
        {
            "q": "Q7：没有环保监管红线时，指示克里金（IK）的阈值如何站住脚？P90 分块 AUC = 0.670 与 RMSSE ∈ [0.93, 1.02] 说明了什么？",
            "point": "考察风险阈值依据、概率判别力与克里金方差校准指标解释。",
            "a": (
                f"餐饮消费不存在生态毒理红线，因此我们采用分布驱动的分位数阈值并在方法章明确界定：以上四分位 P75 = {th['p75']:.1f} 元界定“中高消费活跃区”，以 P90 = {th['p90']:.1f} 元界定前 10% “高消费核心商圈”。在 5 km 空间分块盲测下，P75 分布相对零散（AUC = 0.595），而 P90 极高消费区的空间集聚更典型（AUC = {p90_blk['roc_auc']:.3f}, Brier = {p90_blk['brier_score']:.4f}），稳健锁定东三环国贸—三里屯及金融街—中关村高端板块。\n"
                "更关键的是，所有 6 种克里金在餐饮均价分块（RMSSE 0.980–1.024）与密度盲区重建（0.930–1.023）中，RMSSE 均紧贴理想校准基准值 1.0——这定量证明我们的 cKDTree 局部克里金预测标准差 σ_Y 既未低估误差也没有过度保守，完全可作为高风险外推区的可靠决策置信边界。"
            ),
        },
    ]


def build_speech_docs(
    md_path: Path | None = None,
    docx_path: Path | None = None,
) -> tuple[Path, Path]:
    """同时生成 Markdown 与 Word 两个版本的 8 分钟卡秒演讲稿及答辩 Q&A 手册。"""
    specs = get_speech_specs()
    qas = _build_defense_qa()

    # 1. Markdown 输出
    md_lines = [
        "# 北京市商业 POI 空间结构地统计学研究 —— 8 分钟卡秒演讲稿与答辩 Q&A 宝典",
        "",
        "> 与 15 页汇报 PPTX（`docs/北京商业POI空间结构_地统计学课程汇报.pptx`）逐页严格同步，总演讲时长精确控制为 **8 分 00 秒**（含答辩 7 道高频追问预案）。",
        "",
        "## 一、15 页演讲时间微分配总表（8 分 00 秒）",
        "",
        "| 页码 | 章节核心标题 | 起止时间 | 对应图件 / 重点展示 |",
        "|---:|---|---|---|",
    ]
    timing_rows = [
        ["P01", "封面：研究题目与四大亮点", "0:00–0:25", "104,513 POI + 397 地铁站 + 全矩阵概览"],
        ["P02", "研究动机：POI 场景四大方法适配", "0:25–1:00", "地铁漂移 / 分位数 IK / MAUP / 防二次对数"],
        ["P03", "数据审计与 200 条截断诊断", "1:00–1:35", "图1：389/882 截断栅格 & 1,205 稳定消费采样"],
        ["P04", "ESDA 右偏诊断与 Jensen 反变换", "1:35–2:05", "图2：偏度 3.42→0.75 + 0.5·σ² 方差修正"],
        ["P05", "一阶漂移分异（密度 vs 均价）", "2:05–2:45", "图3：密度 R²=0.328 收敛 vs 均价高块金 76.2%"],
        ["P06", "MAUP 多尺度支撑域对比", "2:45–3:15", "图10：500/1000/2000 m 尺度律与 1000 m 选择"],
        ["P07", "半变异函数与假各向异性纠偏", "3:15–3:50", "图4：未去趋势 84 km 发散 vs 90° 东西轴 22 km"],
        ["P08", "极坐标双核商业廊道对比", "3:50–4:20", "图5：91° 长安街商业带 vs 142° 西北—东南带"],
        ["P09", "6+2 插值矩阵与双验证实验设计", "4:20–4:50", "三方案消费 CV + 500→2,611 密度重建设计"],
        ["P10", "连续表面对比（RBF 灰斑警示）", "4:50–5:20", "图6：RBF 1.9% 极端下冲 (33.2元) vs OK 平滑场"],
        ["P11", "核心区放大：空间去聚与块金滤波", "5:20–5:50", "图7：IDW 孤立牛眼 vs OK 连续渐变梯度"],
        ["P12", "双阈值 IK 概率与 σ_Y 盲区", "5:50–6:20", "图8：P90 分块 AUC=0.670 + 外围 σ_Y>0.4 警示"],
        ["P13", "跨场景定量验证对比结果 ★", "6:20–6:55", "图9：OK 均价 22.95元 | KED-metro 密度降 27%/29%"],
        ["P14", "机理深析：R² 门槛与多中心正交", "6:55–7:30", "为何 KED 赢密度不赢均价？为何椭圆略逊同性？"],
        ["P15", "结论、局限与 FAIR 开源复现", "7:30–8:00", "四大结论 + 四点展望 + GitHub 测试全绿"],
    ]
    for r in timing_rows:
        md_lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |")

    md_lines.extend(["", "## 二、15 页 PPT 逐句卡秒演讲词（0:00 – 8:00）", ""])
    for sp in specs:
        md_lines.append(f"### {sp['page']}")
        md_lines.append(f"- **时间节奏**：{sp['time']}")
        md_lines.append(f"- **动作与激光笔指引**：{sp['cue']}")
        md_lines.append("")
        for line in sp["lines"]:
            md_lines.append(line)
            md_lines.append("")

    md_lines.extend(["---", "", "## 三、高频答辩问答专题宝典（Defense Q&A Playbook）", ""])
    for qa in qas:
        md_lines.append(f"### {qa['q']}")
        md_lines.append(f"- **评委考察要点**：{qa['point']}")
        md_lines.append("")
        for para in qa["a"].split("\n"):
            md_lines.append(f"> {para}")
            md_lines.append(">")
        md_lines[-1] = ""

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    target_md = md_path or (DOCS_DIR / SPEECH_MD_NAME)
    target_md.write_text("\n".join(md_lines), encoding="utf-8")

    # 2. Word 输出
    doc = Document()
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.2)
        section.bottom_margin = Cm(2.2)
        section.left_margin = Cm(2.4)
        section.right_margin = Cm(2.4)
        add_page_number_footer(section)

    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp.paragraph_format.space_after = Pt(6)
    rt = tp.add_run("北京市商业 POI 空间结构与消费水平地统计学研究\nPPT 逐句卡秒演讲稿与答辩 Q&A 宝典（15 页 · 8 分钟精准版）")
    set_east_asia_font(rt, "黑体", "Times New Roman", 15.0, True, RGBColor(15, 23, 42))

    add_para_cn(
        doc,
        "本手册与 16:9 答辩汇报 PPT（15 页）逐页严格对应，所有演讲词已同步写入 PPTX 演讲者备注（Notes）。第一部分为 8 分钟时间分配表与逐页逐句卡秒口播词；第二部分为针对评委常见学术追问准备的 7 组定量满分答辩预案。",
        indent=False,
        bold_prefix="使用说明：",
        size_pt=10.2,
    )

    add_three_line_table(
        doc,
        "表 1  15 页汇报 PPT 时间微分配总表（总计 8 分 00 秒）",
        ["页码", "章节核心内容", "时间区间", "对应图件与核心得分点"],
        timing_rows,
        highlight_rows={4, 12},
        note="总时长精确控制在 8 分 00 秒，方便在 10 分钟课程答辩环节预留 2 分钟评委提问与切页缓冲。",
    )

    add_heading_cn(doc, "第一部分  15 页 PPT 逐句卡秒演讲词（0:00 – 8:00）", level=1)
    for sp in specs:
        add_heading_cn(doc, sp["page"], level=2)
        add_para_cn(doc, f"{sp['time']}  |  激光笔提示：{sp['cue']}", indent=False, bold_prefix="【时间与台风】", size_pt=10.0)
        for line in sp["lines"]:
            add_para_cn(doc, line, indent=True, size_pt=10.5, space_after=3.5)

    doc.add_page_break()
    add_heading_cn(doc, "第二部分  高频答辩问答专题宝典（Defense Q&A Playbook）", level=1)
    for qa in qas:
        add_heading_cn(doc, qa["q"], level=2)
        add_para_cn(doc, qa["point"], indent=False, bold_prefix="【考察要点】", size_pt=10.0)
        for idx, para in enumerate(qa["a"].split("\n")):
            add_para_cn(
                doc,
                para,
                indent=(idx > 0),
                bold_prefix="【标准应答】" if idx == 0 else "",
                size_pt=10.5,
                space_after=4.0,
            )

    target_docx = docx_path or (DOCS_DIR / SPEECH_DOCX_NAME)
    doc.save(str(target_docx))
    print(f"[SPEECH] 已生成 8 分钟卡秒演讲稿 -> {target_md} & {target_docx}")
    return target_md, target_docx


def main() -> int:
    build_speech_docs()
    return 0


if __name__ == "__main__":
    sys.exit(main())
