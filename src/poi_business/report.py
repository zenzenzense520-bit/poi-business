"""report.py - 生成综合分析 HTML 报告

用法: uv run python -m poi_business.report
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "processed"

logger = logging.getLogger(__name__)


def load_all_results() -> dict:
    """加载所有分析结果文件。"""
    results = {}

    eda_file = DATA_DIR / "eda_report.txt"
    if eda_file.exists():
        try:
            results["eda_text"] = eda_file.read_text(encoding="utf-8")
        except Exception as e:
            logger.warning("读取 EDA 报告失败: %s", e)

    summary_file = DATA_DIR / "summary.json"
    if summary_file.exists():
        try:
            results["summary"] = json.loads(summary_file.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning("读取摘要 JSON 失败: %s", e)

    kde_files = sorted(DATA_DIR.glob("kde_*.csv"))
    results["kde"] = {}
    for f in kde_files:
        try:
            code = f.stem.split("_")[1]
            df = pd.read_csv(f)
            results["kde"][code] = {
                "n_grids": len(df),
                "max_density": float(df["density"].max()),
                "mean_density": float(df["density"].mean()),
            }
        except Exception as e:
            logger.warning("读取 KDE 文件 %s 失败: %s", f.name, e)

    moran_file = DATA_DIR / "moran_summary.json"
    if moran_file.exists():
        try:
            results["moran"] = json.loads(moran_file.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning("读取 Moran 结果失败: %s", e)

    dbscan_file = DATA_DIR / "dbscan_clusters.csv"
    if dbscan_file.exists():
        try:
            df = pd.read_csv(dbscan_file).head(10)
            results["dbscan_top10"] = df.to_dict(orient="records")
        except Exception as e:
            logger.warning("读取 DBSCAN 结果失败: %s", e)

    lisa_file = DATA_DIR / "moran_local_grid.csv"
    if lisa_file.exists():
        try:
            df = pd.read_csv(lisa_file)
            sig = df[df["lisa_p"] < 0.05]
            results["lisa"] = {
                "n_significant": len(sig),
                "n_grids": len(df),
                "hh": int((df["lisa_q"] == 1).sum()),
                "ll": int((df["lisa_q"] == 3).sum()),
                "lh": int((df["lisa_q"] == 2).sum()),
                "hl": int((df["lisa_q"] == 4).sum()),
            }
        except Exception as e:
            logger.warning("读取 LISA 结果失败: %s", e)

    return results


def generate_html(results: dict) -> str:
    """生成 HTML 报告。"""
    html_parts = []

    # ── 页头 ──
    html_parts.append("""
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>北京商业空间结构分析报告</title>
        <style>
            body {
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif;
                margin: 0;
                padding: 20px;
                background: #f5f5f5;
                color: #333;
            }
            .container {
                max-width: 1200px;
                margin: 0 auto;
                background: white;
                padding: 40px;
                border-radius: 8px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            }
            h1 {
                text-align: center;
                font-size: 2.5em;
                margin: 0 0 10px;
                color: #1a73e8;
            }
            .subtitle {
                text-align: center;
                color: #999;
                font-size: 0.95em;
                margin-bottom: 40px;
            }
            h2 {
                border-left: 4px solid #1a73e8;
                padding-left: 15px;
                margin-top: 40px;
                margin-bottom: 20px;
                font-size: 1.8em;
            }
            h3 {
                color: #1a73e8;
                margin-top: 25px;
                margin-bottom: 15px;
            }
            .stat-grid {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
                gap: 20px;
                margin: 20px 0;
            }
            .stat-card {
                background: #f9f9f9;
                border: 1px solid #e0e0e0;
                border-radius: 6px;
                padding: 20px;
                text-align: center;
            }
            .stat-card .value {
                font-size: 1.8em;
                font-weight: bold;
                color: #1a73e8;
                margin: 10px 0;
            }
            .stat-card .label {
                font-size: 0.9em;
                color: #666;
            }
            table {
                width: 100%;
                border-collapse: collapse;
                margin: 20px 0;
            }
            th {
                background: #f0f0f0;
                padding: 12px;
                text-align: left;
                border-bottom: 2px solid #1a73e8;
                font-weight: 600;
            }
            td {
                padding: 10px 12px;
                border-bottom: 1px solid #e0e0e0;
            }
            tr:hover {
                background: #f9f9f9;
            }
            .pre {
                background: #f5f5f5;
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 15px;
                overflow-x: auto;
                font-family: monospace;
                font-size: 0.9em;
                line-height: 1.6;
            }
            .map-link {
                display: inline-block;
                margin: 5px 10px 5px 0;
                padding: 8px 16px;
                background: #1a73e8;
                color: white;
                text-decoration: none;
                border-radius: 4px;
                font-size: 0.9em;
            }
            .map-link:hover {
                background: #1557b0;
            }
            .footer {
                margin-top: 50px;
                padding-top: 20px;
                border-top: 1px solid #e0e0e0;
                font-size: 0.9em;
                color: #999;
            }
        </style>
    </head>
    <body>
        <div class="container">
    """)

    # ── 标题 ──
    html_parts.append("""
        <h1>北京商业空间结构分析报告</h1>
        <div class="subtitle">基于高德 POI 数据的全维度商业空间分析</div>
    """)

    # ── 摘要统计 ──
    if "summary" in results:
        summary = results["summary"]
        html_parts.append("""
        <h2>📊 数据概览</h2>
        <div class="stat-grid">
        """)
        html_parts.append(f"""
            <div class="stat-card">
                <div class="label">原始记录数</div>
                <div class="value">{summary.get('n_raw', 0):,}</div>
            </div>
            <div class="stat-card">
                <div class="label">唯一 POI 数</div>
                <div class="value">{summary.get('n_unique', 0):,}</div>
            </div>
            <div class="stat-card">
                <div class="label">去重率</div>
                <div class="value">{(1 - summary.get('n_unique', 1) / (summary.get('n_raw', 1) or 1)) * 100:.1f}%</div>
            </div>
        """)
        html_parts.append("</div>")

        # POI 大类分布
        html_parts.append("<h3>POI 大类分布</h3>")
        by_type = summary.get("by_type", {})
        html_parts.append("<table>")
        html_parts.append("<tr><th>大类</th><th>数量</th><th>占比</th></tr>")
        total = sum(by_type.values())
        for cat, cnt in sorted(by_type.items(), key=lambda x: x[1], reverse=True)[:10]:
            pct = cnt / total * 100
            html_parts.append(f"<tr><td>{cat}</td><td>{cnt:,}</td><td>{pct:.1f}%</td></tr>")
        html_parts.append("</table>")

    # ── 核密度估计 ──
    if "kde" in results:
        html_parts.append("""
        <h2>🔥 核密度估计 (KDE)</h2>
        <p>对各大类 POI 进行了 Gaussian KDE 分析，得到密度分布热点。</p>
        <table>
        <tr><th>大类编码</th><th>格网数</th><th>最大密度</th><th>平均密度</th></tr>
        """)
        for code, stats in sorted(results["kde"].items()):
            html_parts.append(f"""
            <tr>
                <td>{code}</td>
                <td>{stats['n_grids']}</td>
                <td>{stats['max_density']:.4f}</td>
                <td>{stats['mean_density']:.4f}</td>
            </tr>
            """)
        html_parts.append("</table>")

    # ── Moran 空间自相关 ──
    if "moran" in results:
        moran = results["moran"]
        global_moran = moran.get("global_moran", {})
        local_summary = moran.get("local_summary", {})
        html_parts.append("""
        <h2>🌍 空间自相关分析 (Moran's I)</h2>
        """)
        html_parts.append(f"""
        <div class="stat-grid">
            <div class="stat-card">
                <div class="label">全局 Moran's I</div>
                <div class="value">{global_moran.get('I', 0):.4f}</div>
            </div>
            <div class="stat-card">
                <div class="label">p 值</div>
                <div class="value">{global_moran.get('p_value', 0):.4f}</div>
            </div>
            <div class="stat-card">
                <div class="label">显著性</div>
                <div class="value">{'✓ 显著' if global_moran.get('p_value', 1) < 0.05 else '✗ 不显著'}</div>
            </div>
        </div>
        """)
        html_parts.append("<h3>局部空间聚集 (LISA)</h3>")
        html_parts.append(f"""
        <div class="stat-grid">
            <div class="stat-card">
                <div class="label">显著格网</div>
                <div class="value">{local_summary.get('n_significant', 0)}</div>
            </div>
            <div class="stat-card">
                <div class="label">HH (热点)</div>
                <div class="value">{local_summary.get('HH', 0)}</div>
            </div>
            <div class="stat-card">
                <div class="label">LL (冷点)</div>
                <div class="value">{local_summary.get('LL', 0)}</div>
            </div>
            <div class="stat-card">
                <div class="label">HL (热→冷)</div>
                <div class="value">{local_summary.get('HL', 0)}</div>
            </div>
            <div class="stat-card">
                <div class="label">LH (冷→热)</div>
                <div class="value">{local_summary.get('LH', 0)}</div>
            </div>
        </div>
        """)

    # ── DBSCAN 商圈聚类 ──
    if "dbscan_top10" in results:
        html_parts.append("""
        <h2>🏙️ 商圈聚类分析 (DBSCAN)</h2>
        <p>基于 EPSG:32650 投影坐标（基准 eps=300m、min_samples=25）识别商圈，排名前 10 商圈如下：</p>
        <table>
        <tr>
            <th>商圈 ID</th>
            <th>POI 数量</th>
            <th>中心坐标</th>
            <th>范围半径</th>
            <th>主导类型</th>
        </tr>
        """)
        for cluster in results["dbscan_top10"]:
            html_parts.append(f"""
            <tr>
                <td>Cluster {int(cluster['cluster_id'])}</td>
                <td>{int(cluster['n_points'])}</td>
                <td>{cluster['lon_mean']:.4f}, {cluster['lat_mean']:.4f}</td>
                <td>{cluster['radius_m']:.0f}m</td>
                <td>{cluster['dominant_name']}</td>
            </tr>
            """)
        html_parts.append("</table>")

    # ── 可视化地图链接 ──
    html_parts.append("""
    <h2>🗺️ 交互式地图</h2>
    <p>点击以下链接查看对应的交互式地图：</p>
    """)

    map_files = [
        ("map_heat_05.html", "餐饮热力图"),
        ("map_heat_06.html", "购物热力图"),
        ("map_heat_08.html", "体育热力图"),
        ("map_heat_09.html", "医疗热力图"),
        ("map_heat_10.html", "住宿热力图"),
        ("map_heat_16.html", "金融热力图"),
        ("map_heat_17.html", "公司热力图"),
        ("map_cluster.html", "商圈聚类"),
        ("map_lisa.html", "LISA 显著性"),
    ]

    html_parts.append("<div>")
    for filename, label in map_files:
        if (DATA_DIR / filename).exists():
            html_parts.append(f'<a href="{filename}" class="map-link">{label}</a>')
    html_parts.append("</div>")

    # ── 页脚 ──
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    html_parts.append(f"""
        <div class="footer">
            <p><strong>报告生成时间：</strong> {generated_at}</p>
            <p><strong>数据来源：</strong> 高德 POI Web 服务</p>
            <p><strong>技术栈：</strong> Python · esda · scikit-learn · scipy · folium · streamlit</p>
            <p><strong>分析范围：</strong> 北京市中心六区 + 外围区县</p>
        </div>
        </div>
    </body>
    </html>
    """)

    return "\n".join(html_parts)


def main() -> int:
    print("=" * 50)
    print("生成综合分析报告")
    print("=" * 50)

    results = load_all_results()
    print(f"[*] 加载 {len(results)} 类分析结果")

    html = generate_html(results)
    out_file = DATA_DIR / "analysis_report.html"
    out_file.write_text(html, encoding="utf-8")
    print(f"[OK] 报告已生成: {out_file.name}")
    print(f"  大小: {len(html) / 1024:.1f} KB")

    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
