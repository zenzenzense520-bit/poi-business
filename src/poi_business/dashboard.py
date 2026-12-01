"""Streamlit 交互式商圈分析仪表板。"""

from __future__ import annotations

import io
import json
import logging
import zipfile

import pandas as pd
import pydeck as pdk
import streamlit as st

from poi_business.analysis_modules.dbscan import cluster_points
from poi_business.analysis_modules.utils import CATEGORIES, OUT_DIR
from poi_business.rating import _percentile_score, build_rated_clusters, rate_clusters

logger = logging.getLogger(__name__)


st.set_page_config(page_title="北京商业空间仪表板", page_icon="B", layout="wide")


@st.cache_data
def load_poi() -> pd.DataFrame:
    """加载用于筛选和地图展示的 POI 数据。"""
    file = OUT_DIR / "beijing_poi.csv.gz"
    try:
        df = pd.read_csv(file, usecols=["name", "typecode", "adname", "lon", "lat"])
        df["cat"] = df["typecode"].str[:2]
        df["category"] = df["cat"].map(CATEGORIES).fillna("其他")
        return df
    except FileNotFoundError:
        logger.error("POI 数据文件未找到: %s", file)
        raise
    except Exception as e:
        logger.error("加载 POI 数据失败: %s", e)
        raise


@st.cache_data
def load_ratings() -> pd.DataFrame:
    """加载或生成商圈评级。"""
    rating_file = OUT_DIR / "business_district_ratings.csv"
    try:
        if rating_file.exists():
            return pd.read_csv(rating_file)
        return build_rated_clusters()
    except Exception as e:
        logger.error("加载商圈评级失败: %s", e)
        raise


@st.cache_data(show_spinner=False)
def run_dbscan_raw(poi: pd.DataFrame, eps_m: int, min_samples: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """执行 DBSCAN 聚类原始计算（不含评级）。"""
    try:
        return cluster_points(poi, eps_m, min_samples)
    except Exception as e:
        logger.error("DBSCAN 聚类失败: %s", e)
        raise


def run_dbscan(poi: pd.DataFrame, eps_m: int, min_samples: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """根据当前 POI 筛选条件和参数实时计算商圈。"""
    clusters, labeled = run_dbscan_raw(poi, eps_m, min_samples)
    if clusters.empty:
        return clusters, labeled
    return rate_clusters(clusters), labeled


def build_type_comparison(poi: pd.DataFrame) -> pd.DataFrame:
    """计算各商业类型的规模、覆盖和热度指标。"""
    working = poi.copy()
    working["grid"] = working["lon"].round(2).astype(str) + "," + working["lat"].round(2).astype(str)
    comparison = working.groupby("category").agg(
        poi_count=("name", "size"),
        grid_count=("grid", "nunique"),
    ).reset_index()
    comparison["avg_per_grid"] = comparison["poi_count"] / comparison["grid_count"]
    top_grid = working.groupby(["category", "grid"]).size().groupby(level=0).max()
    comparison["top_grid_share"] = (
        comparison["category"].map(top_grid) / comparison["poi_count"] * 100
    )
    comparison["scale_score"] = _percentile_score(comparison["poi_count"])
    comparison["concentration_score"] = _percentile_score(comparison["top_grid_share"])
    comparison["heat_score"] = (
        comparison["scale_score"] * 0.6 + comparison["concentration_score"] * 0.4
    ).round(1)
    return comparison.sort_values(["heat_score", "poi_count"], ascending=False).reset_index(drop=True)


def render_sidebar(poi: pd.DataFrame, ratings: pd.DataFrame) -> tuple[pd.DataFrame, list[str], int, int, int]:
    """渲染筛选器并返回筛选后的 POI 与商圈。"""
    st.sidebar.header("筛选条件")
    categories = st.sidebar.multiselect(
        "POI 类型", options=list(CATEGORIES.values()), default=list(CATEGORIES.values())
    )
    grades = st.sidebar.multiselect(
        "商圈等级", options=["A", "B", "C", "D", "E"], default=["A", "B", "C", "D", "E"]
    )
    min_points = st.sidebar.slider("商圈最少 POI 数", 0, int(ratings["n_points"].max()), 0, 100)
    eps_m = st.sidebar.slider("DBSCAN 半径（米）", 100, 1000, 300, 50)
    min_samples = st.sidebar.slider("DBSCAN 最小样本数", 5, 100, 25, 5)

    filtered_poi = poi[poi["category"].isin(categories)]
    filtered_ratings = ratings[
        ratings["grade"].isin(grades) & (ratings["n_points"] >= min_points)
    ]
    return filtered_poi, grades, min_points, eps_m, min_samples


def render_metrics(poi: pd.DataFrame, ratings: pd.DataFrame) -> None:
    """展示核心指标。"""
    top_score = ratings["score"].max() if not ratings.empty else 0
    top_points = ratings["n_points"].max() if not ratings.empty else 0
    cols = st.columns(4)
    cols[0].metric("POI 数量", f"{len(poi):,}")
    cols[1].metric("商圈数量", f"{len(ratings):,}")
    cols[2].metric("最高评分", f"{top_score:.1f}")
    cols[3].metric("最大商圈 POI", f"{top_points:,}")


def render_type_comparison(poi: pd.DataFrame) -> None:
    """展示商业类型的横向比较和热度排名。"""
    comparison = build_type_comparison(poi)
    display = comparison.rename(columns={
        "category": "商业类型", "poi_count": "POI 数", "grid_count": "覆盖格网",
        "avg_per_grid": "平均每格网", "top_grid_share": "最高格网占比(%)",
        "heat_score": "热度分", "scale_score": "规模分",
        "concentration_score": "集中度分",
    })
    st.subheader("商业类型对比")
    left, right = st.columns(2)
    with left:
        st.caption("POI 规模对比")
        st.bar_chart(display.set_index("商业类型")["POI 数"])
    with right:
        st.caption("热度分对比")
        st.bar_chart(display.set_index("商业类型")["热度分"])
    st.dataframe(display, width="stretch", hide_index=True)
    st.caption("热度分 = 规模分 60% + 空间集中度分 40%，均为当前筛选结果内的相对排名。")


def render_heat_ranking(poi: pd.DataFrame) -> None:
    """展示实时商业类型热度排名。"""
    comparison = build_type_comparison(poi)
    st.subheader("商业类型热度排名")
    if comparison.empty:
        st.info("当前筛选条件没有可排名的 POI。")
        return
    top = comparison.iloc[0]
    st.metric("当前最热类型", f"{top['category']} · {top['heat_score']:.1f} 分")
    ranking = comparison[["category", "heat_score", "poi_count", "top_grid_share"]].rename(columns={
        "category": "商业类型", "heat_score": "热度分", "poi_count": "POI 数",
        "top_grid_share": "最高格网占比(%)",
    })
    ranking.insert(0, "名次", range(1, len(ranking) + 1))
    st.dataframe(ranking, width="stretch", hide_index=True)
    st.bar_chart(comparison.set_index("category")["heat_score"])


def render_rating_map(ratings: pd.DataFrame) -> None:
    """渲染按等级着色的商圈地图。"""
    if ratings.empty:
        st.info("当前参数未识别出商圈。")
        return
    colors = {"A": [220, 38, 38], "B": [234, 88, 12], "C": [202, 138, 4], "D": [22, 163, 74], "E": [100, 116, 139]}
    map_data = ratings.copy()
    map_data["color"] = map_data["grade"].map(colors)
    layer = pdk.Layer(
        "ScatterplotLayer", data=map_data, get_position="[lon_mean, lat_mean]",
        get_fill_color="color", get_radius="n_points", radius_scale=0.5,
        radius_min_pixels=5, radius_max_pixels=22, pickable=True,
    )
    view = pdk.ViewState(
        latitude=float(map_data["lat_mean"].mean()),
        longitude=float(map_data["lon_mean"].mean()), zoom=9.5,
    )
    st.pydeck_chart(pdk.Deck(
        layers=[layer], initial_view_state=view,
        tooltip={"text": "商圈 {cluster_id}\n等级: {grade}\n评分: {score}\nPOI: {n_points}\n主导类型: {dominant_name}"},
    ))


def render_cluster_detail(poi: pd.DataFrame, ratings: pd.DataFrame, selected_id: int | None = None) -> None:
    """选择商圈并展示其业态构成。"""
    if ratings.empty:
        return
    selected = selected_id
    if selected is None:
        selected = st.selectbox("选择商圈查看详细业态构成", ratings["cluster_id"].astype(int).tolist())
    cluster_poi = poi[poi["cluster"] == selected]
    composition = cluster_poi["category"].value_counts().rename_axis("商业类型").reset_index(name="POI 数")
    detail = ratings[ratings["cluster_id"] == selected].iloc[0]
    st.write(f"等级 {detail['grade']} · 评分 {detail['score']:.1f} · 半径 {detail['radius_m']:.0f} m")
    st.bar_chart(composition.set_index("商业类型"))
    st.dataframe(composition, width="stretch", hide_index=True)


def build_export_bundle(poi: pd.DataFrame, ratings: pd.DataFrame, comparison: pd.DataFrame) -> bytes:
    """导出当前筛选数据和可离线打开的图表 HTML。"""
    chart_rows = "".join(
        f"<tr><td>{row.category}</td><td>{row.heat_score:.1f}</td><td><div style='background:#e4572e;width:{row.heat_score * 3}px;height:16px'></div></td></tr>"
        for row in comparison.itertuples()
    )
    chart_html = f"<html><meta charset='utf-8'><title>商业类型热度图</title><h1>商业类型热度排名</h1><table><tr><th>类型</th><th>热度分</th><th>图形</th></tr>{chart_rows}</table></html>"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("filtered_poi.csv", poi.to_csv(index=False))
        archive.writestr("cluster_ratings.csv", ratings.to_csv(index=False))
        archive.writestr("type_comparison.csv", comparison.to_csv(index=False))
        archive.writestr("heat_ranking.html", chart_html)
        archive.writestr("metadata.json", json.dumps({"poi_count": len(poi), "cluster_count": len(ratings)}, ensure_ascii=False))
    return buffer.getvalue()


def main() -> None:
    """渲染仪表板页面。"""
    st.title("北京商业空间结构仪表板")
    st.caption("基于高德 POI、DBSCAN 聚类与可解释商圈评级")

    try:
        poi = load_poi()
        ratings = load_ratings()
    except FileNotFoundError as exc:
        st.error(f"缺少分析结果文件：{exc.filename}。请先运行完整分析流程。")
        st.stop()

    filtered_poi, selected_grades, min_points, eps_m, min_samples = render_sidebar(poi, ratings)
    dynamic_ratings, labeled_poi = run_dbscan(filtered_poi, eps_m, min_samples)
    dynamic_ratings = dynamic_ratings[
        dynamic_ratings["grade"].isin(selected_grades) & (dynamic_ratings["n_points"] >= min_points)
    ] if not dynamic_ratings.empty else dynamic_ratings
    render_metrics(filtered_poi, dynamic_ratings)

    map_tab, compare_tab, heat_tab, rating_tab, data_tab = st.tabs(
        ["空间分布", "类型对比", "热度排名", "商圈评级", "数据明细"]
    )
    with map_tab:
        st.subheader("POI 空间分布")
        map_poi = filtered_poi.sample(n=min(5000, len(filtered_poi)), random_state=42)
        st.caption(f"地图展示 {len(map_poi):,} 个样本点，共筛选 {len(filtered_poi):,} 个 POI")
        st.map(map_poi[["lat", "lon"]].rename(columns={"lat": "latitude", "lon": "longitude"}))
        st.subheader("POI 类型构成")
        st.bar_chart(filtered_poi["category"].value_counts())
        st.subheader("商圈评级地图")
        render_rating_map(dynamic_ratings)

    with compare_tab:
        render_type_comparison(filtered_poi)

    with heat_tab:
        render_heat_ranking(filtered_poi)

    with rating_tab:
        st.subheader("商圈评级排名")
        rating_display = dynamic_ratings[
                ["cluster_id", "grade", "score", "n_points", "type_count", "radius_m", "dominant_name"]
            ].rename(columns={
                "cluster_id": "商圈 ID", "grade": "等级", "score": "评分",
                "n_points": "POI 数", "type_count": "业态数", "radius_m": "半径(m)",
                "dominant_name": "主导类型",
            })
        rating_event = st.dataframe(
            rating_display,
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="cluster_rating_table",
        )
        st.bar_chart(dynamic_ratings.groupby("grade")["n_points"].sum().sort_index())
        selected_rows = getattr(getattr(rating_event, "selection", None), "rows", [])
        selected_id = int(rating_display.iloc[selected_rows[0]]["商圈 ID"]) if selected_rows else None
        render_cluster_detail(labeled_poi, dynamic_ratings, selected_id)

    with data_tab:
        st.subheader("筛选后的 POI")
        st.dataframe(filtered_poi.head(500), width="stretch", hide_index=True)
        st.download_button(
            "下载商圈评级 CSV",
            data=build_export_bundle(filtered_poi, dynamic_ratings, build_type_comparison(filtered_poi)),
            file_name="poi_business_filtered_export.zip",
            mime="application/zip",
        )


if __name__ == "__main__":
    main()