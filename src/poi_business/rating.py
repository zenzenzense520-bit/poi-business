"""商圈评级：将 DBSCAN 聚类结果转换为可解释的等级。"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .analysis_modules.utils import CATEGORIES, OUT_DIR


RATING_COLUMNS = [
    "cluster_id", "grade", "score", "n_points", "type_count",
    "diversity_score", "compactness_score", "lon_mean", "lat_mean",
    "radius_m", "dominant_name",
]


def _percentile_score(values: pd.Series) -> pd.Series:
    """按样本分位排名转换为 0-100，降低极端值的影响。"""
    if values.nunique() <= 1:
        return pd.Series(50.0, index=values.index)
    return values.rank(method="average", pct=True) * 100


def rate_clusters(cluster_df: pd.DataFrame) -> pd.DataFrame:
    """计算商圈综合评分和等级。

    规模越大、业态越丰富、半径越小，得分越高。
    """
    result = cluster_df.copy()
    if "category_count" in result.columns:
        result["type_count"] = result["category_count"].astype(float)
    else:
        result["type_count"] = 1.0

    result["scale_score"] = _percentile_score(result["n_points"])
    result["diversity_score"] = _percentile_score(result["type_count"])
    compactness = 1 / result["radius_m"].clip(lower=1)
    result["compactness_score"] = _percentile_score(compactness)
    result["score"] = (
        result["scale_score"] * 0.5
        + result["diversity_score"] * 0.3
        + result["compactness_score"] * 0.2
    ).round(1)

    score_rank = result["score"].rank(method="first", pct=True)
    result["grade"] = np.select(
        [score_rank >= 0.9, score_rank >= 0.75, score_rank >= 0.5, score_rank >= 0.25],
        ["A", "B", "C", "D"],
        default="E",
    )
    return result.sort_values(["score", "n_points"], ascending=False).reset_index(drop=True)


def build_rated_clusters(
    cluster_file: Path = OUT_DIR / "dbscan_clusters.csv",
    labeled_file: Path = OUT_DIR / "dbscan_labeled.csv",
) -> pd.DataFrame:
    """读取聚类结果，补充业态数并输出商圈评级结果。"""
    clusters = pd.read_csv(cluster_file)
    if labeled_file.exists():
        labeled = pd.read_csv(labeled_file, usecols=["cluster", "cat"])
        diversity = labeled[labeled["cluster"] >= 0].groupby("cluster")["cat"].nunique()
        clusters["type_count"] = clusters["cluster_id"].map(diversity).fillna(1)
        clusters["category_count"] = clusters["type_count"]

    rated = rate_clusters(clusters)
    rated = rated[RATING_COLUMNS]
    rated.to_csv(OUT_DIR / "business_district_ratings.csv", index=False)
    return rated


def main() -> int:
    rated = build_rated_clusters()
    print(f"[OK] 已评级 {len(rated)} 个商圈")
    print(rated["grade"].value_counts().sort_index().to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())