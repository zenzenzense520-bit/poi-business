"""Step 4: DBSCAN 商圈聚类

输出:
  - data/processed/dbscan_labeled.csv (完整标签)
  - data/processed/dbscan_clusters.csv (聚类摘要)
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd
from pyproj import Transformer

from .utils import CATEGORIES, OUT_DIR


PROJECTED_CRS = "EPSG:32650"  # 北京区域适用的 WGS84 / UTM 50N，单位为米

# 合并阈值：聚类中心距离小于此值则合并（米）
DEFAULT_MERGE_DIST = 800


def project_coordinates(df: pd.DataFrame) -> np.ndarray:
    """将经纬度转换为米制投影坐标。"""
    transformer = Transformer.from_crs("EPSG:4326", PROJECTED_CRS, always_xy=True)
    x, y = transformer.transform(df["lon"].to_numpy(), df["lat"].to_numpy())
    return np.column_stack([x, y])


def _find(x: int, parent: dict[int, int]) -> int:
    """Union-Find 查找。"""
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def _union(a: int, b: int, parent: dict[int, int], rank: dict[int, int]) -> None:
    """Union-Find 合并。"""
    ra, rb = _find(a, parent), _find(b, parent)
    if ra == rb:
        return
    if rank[ra] < rank[rb]:
        ra, rb = rb, ra
    parent[rb] = ra
    if rank[ra] == rank[rb]:
        rank[ra] += 1


def merge_nearby_clusters(
    clusters: pd.DataFrame,
    labeled: pd.DataFrame,
    merge_dist: float = DEFAULT_MERGE_DIST,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """合并中心距离小于 merge_dist 的邻近聚类。

    策略：计算聚类中心的投影坐标距离，用 Union-Find 合并，
    然后重新聚合 POI 标签和聚类摘要。
    """
    if clusters.empty or len(clusters) < 2:
        return clusters, labeled

    transformer = Transformer.from_crs("EPSG:4326", PROJECTED_CRS, always_xy=True)
    cx, cy = transformer.transform(
        clusters["lon_mean"].to_numpy(), clusters["lat_mean"].to_numpy()
    )
    n = len(clusters)
    parent = {i: i for i in range(n)}
    rank = {i: 0 for i in range(n)}

    for i in range(n):
        for j in range(i + 1, n):
            dist = np.sqrt((cx[i] - cx[j]) ** 2 + (cy[i] - cy[j]) ** 2)
            if dist < merge_dist:
                _union(i, j, parent, rank)

    groups: dict[int, list[int]] = {}
    for i in range(n):
        root = _find(i, parent)
        groups.setdefault(root, []).append(i)

    old_ids = clusters["cluster_id"].to_numpy()
    new_id_map: dict[int, int] = {}
    for new_id, (root, members) in enumerate(groups.items()):
        for m in members:
            new_id_map[int(old_ids[m])] = new_id

    labeled = labeled.copy()
    labeled["cluster"] = labeled["cluster"].map(
        lambda x: new_id_map.get(x, -1) if x >= 0 else -1
    )

    new_clusters = []
    for new_id, (root, members) in enumerate(groups.items()):
        old_ids_in_group = [int(old_ids[m]) for m in members]
        sub = labeled[labeled["cluster"] == new_id]
        if sub.empty:
            continue
        center_x = sub["projected_x"].mean()
        center_y = sub["projected_y"].mean()
        radius = np.sqrt(
            ((sub["projected_x"] - center_x) ** 2
             + (sub["projected_y"] - center_y) ** 2).mean()
        )
        dominant_type = sub["cat"].value_counts().index[0]
        new_clusters.append({
            "cluster_id": new_id,
            "n_points": int(len(sub)),
            "lon_mean": float(sub["lon"].mean()),
            "lat_mean": float(sub["lat"].mean()),
            "radius_m": float(radius),
            "dominant_type": dominant_type,
            "dominant_name": CATEGORIES.get(dominant_type, "其他"),
            "category_count": int(sub["cat"].nunique()),
            "merged_from": old_ids_in_group,
        })

    result = pd.DataFrame(new_clusters)
    if not result.empty:
        result = result.sort_values("n_points", ascending=False).reset_index(drop=True)
    return result, labeled


def cluster_points(
    df: pd.DataFrame,
    eps_m: int = 500,
    min_samples: int = 15,
    merge_dist: float = DEFAULT_MERGE_DIST,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """在米制投影坐标上执行 DBSCAN，合并邻近聚类，返回摘要和带标签 POI。"""
    from sklearn.cluster import DBSCAN

    projected = project_coordinates(df)
    labels = DBSCAN(
        eps=eps_m,
        min_samples=min_samples,
        metric="euclidean",
        algorithm="ball_tree",
    ).fit_predict(projected)
    labeled = df.copy()
    labeled["cluster"] = labels
    labeled["projected_x"] = projected[:, 0]
    labeled["projected_y"] = projected[:, 1]

    clusters: list[dict[str, object]] = []
    for cluster_id in sorted(set(labels)):
        if cluster_id < 0:
            continue
        sub = labeled[labeled["cluster"] == cluster_id]
        center_x = sub["projected_x"].mean()
        center_y = sub["projected_y"].mean()
        radius = np.sqrt(
            ((sub["projected_x"] - center_x) ** 2
             + (sub["projected_y"] - center_y) ** 2).mean()
        )
        dominant_type = sub["cat"].value_counts().index[0]
        clusters.append({
            "cluster_id": cluster_id,
            "n_points": int(len(sub)),
            "lon_mean": float(sub["lon"].mean()),
            "lat_mean": float(sub["lat"].mean()),
            "radius_m": float(radius),
            "dominant_type": dominant_type,
            "dominant_name": CATEGORIES.get(dominant_type, "其他"),
            "category_count": int(sub["cat"].nunique()),
        })

    columns = ["cluster_id", "n_points", "lon_mean", "lat_mean", "radius_m",
               "dominant_type", "dominant_name", "category_count"]
    summary = pd.DataFrame(clusters, columns=columns)
    if not summary.empty:
        summary = summary.sort_values("n_points", ascending=False).reset_index(drop=True)

    if merge_dist > 0 and len(summary) > 1:
        summary, labeled = merge_nearby_clusters(summary, labeled, merge_dist)

    return summary, labeled


def run_sensitivity(
    df: pd.DataFrame,
    eps_values: tuple[int, ...] = (300, 500, 800),
    min_samples_values: tuple[int, ...] = (10, 15, 25),
) -> pd.DataFrame:
    """比较不同 DBSCAN 参数组合的聚类稳定性。"""
    rows: list[dict[str, object]] = []
    for eps_m in eps_values:
        for min_samples in min_samples_values:
            clusters, labeled = cluster_points(df, eps_m, min_samples)
            non_noise = labeled["cluster"] >= 0
            largest = int(clusters["n_points"].max()) if not clusters.empty else 0
            rows.append({
                "eps_m": eps_m,
                "min_samples": min_samples,
                "n_clusters": len(clusters),
                "n_noise": int((~non_noise).sum()),
                "noise_rate": round(float((~non_noise).mean() * 100), 2),
                "largest_cluster": largest,
                "largest_share": round(largest / len(labeled) * 100, 2),
                "median_radius_m": round(float(clusters["radius_m"].median()), 2) if not clusters.empty else 0,
            })
    result = pd.DataFrame(rows)
    result.to_csv(OUT_DIR / "dbscan_sensitivity.csv", index=False)
    return result


def step4_dbscan(df: pd.DataFrame) -> None:
    """运行投影坐标基准聚类，并输出参数敏感性分析。"""
    print("[Step 4] 投影坐标 DBSCAN 商圈聚类")
    started_at = time.time()
    clusters, labeled = cluster_points(df, eps_m=300, min_samples=25)
    labeled.to_csv(OUT_DIR / "dbscan_labeled.csv", index=False)
    clusters.to_csv(OUT_DIR / "dbscan_clusters.csv", index=False)
    run_sensitivity(df)

    n_noise = int((labeled["cluster"] < 0).sum())
    print(f"  CRS: {PROJECTED_CRS}, 距离: 米制欧氏距离")
    print("  基准参数: eps=300m, min_samples=25")
    print(f"  聚类数: {len(clusters)}, 噪声点: {n_noise:,} ({n_noise/len(df)*100:.1f}%)")
    print(f"  最大聚类: {int(clusters['n_points'].max()) if not clusters.empty else 0:,} 点")
    print("  敏感性结果 -> dbscan_sensitivity.csv")
    print(f"  耗时: {time.time() - started_at:.1f}s")
