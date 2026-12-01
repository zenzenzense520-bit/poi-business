"""regionalized.py - 将离散 POI 点聚合为 EPSG:32650 多尺度区域化变量格网。

核心区分两类区域化变量：
1. 标记点属性变量（真实稀疏观测）：餐饮人均消费 food_cost_median（log1p 变换适配对数正态克里金）；
2. 点过程聚合密度变量（完整普查格网）：poi_density_km2 与 log_density = log1p(poi_density_km2)。
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy import stats
from scipy.spatial import cKDTree

from poi_business.analysis_modules.utils import CATEGORIES, OUT_DIR

# 以天安门为局部平面坐标原点（EPSG:32650 投影，单位 km）
TIANANMEN_WGS84 = (116.3974, 39.9093)
GEOSTATS_DIR = OUT_DIR / "geostats"


def project_to_local_km(
    df: pd.DataFrame,
    origin_wgs84: tuple[float, float] = TIANANMEN_WGS84,
) -> pd.DataFrame:
    """将 WGS84 经纬度投影到 EPSG:32650，并以参考中心转换为局部平面千米坐标。"""
    tr = Transformer.from_crs("EPSG:4326", "EPSG:32650", always_xy=True)
    ox, oy = tr.transform(origin_wgs84[0], origin_wgs84[1])
    xm, ym = tr.transform(df["lon"].to_numpy(dtype=float), df["lat"].to_numpy(dtype=float))

    out = df.copy()
    if "cat" not in out.columns:
        if "typecode" in out.columns and pd.api.types.is_string_dtype(out["typecode"]):
            out["cat"] = out["typecode"].str[:2]
        elif "type" in out.columns:
            out["cat"] = out["type"].astype(str).str[:2]
    out["x_km"] = (xm - ox) / 1000.0
    out["y_km"] = (ym - oy) / 1000.0
    out["r_center_km"] = np.hypot(out["x_km"], out["y_km"])
    return out


def _shannon_entropy(counts: np.ndarray) -> float:
    total = counts.sum()
    if total <= 0:
        return 0.0
    p = counts[counts > 0] / total
    return float(-np.sum(p * np.log(p)))


def build_scale_grid(
    df_proj: pd.DataFrame,
    step_km: float = 1.0,
    min_cost_samples: int = 3,
    min_r_km: float = 1.0,
) -> pd.DataFrame:
    """在局部 km 平面上按指定格网边长构建完整规则区域化变量表。"""
    if "x_km" not in df_proj.columns or "y_km" not in df_proj.columns:
        df_proj = project_to_local_km(df_proj)

    work = df_proj[df_proj["cat"].isin(CATEGORIES)].copy() if "cat" in df_proj.columns else df_proj.copy()
    x_min = float(np.floor(work["x_km"].min() / step_km) * step_km)
    y_min = float(np.floor(work["y_km"].min() / step_km) * step_km)

    work["gx"] = np.floor((work["x_km"] - x_min) / step_km).astype(int)
    work["gy"] = np.floor((work["y_km"] - y_min) / step_km).astype(int)

    nx = int(work["gx"].max()) + 1
    ny = int(work["gy"].max()) + 1
    gx_arr, gy_arr = np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij")
    grid = pd.DataFrame({"gx": gx_arr.ravel(), "gy": gy_arr.ravel()})
    grid["x_km"] = x_min + (grid["gx"] + 0.5) * step_km
    grid["y_km"] = y_min + (grid["gy"] + 0.5) * step_km
    grid["r_center_km"] = np.hypot(grid["x_km"], grid["y_km"])
    grid["ln_r"] = np.log(np.maximum(grid["r_center_km"], max(min_r_km, step_km)))

    # 全业态计数与业态多样性
    total = work.groupby(["gx", "gy"]).size().rename("total_count")
    grid = grid.merge(total, on=["gx", "gy"], how="left")
    grid["total_count"] = grid["total_count"].fillna(0).astype(int)

    cat_pivot = pd.crosstab([work["gx"], work["gy"]], work["cat"]).reindex(columns=list(CATEGORIES), fill_value=0)
    cat_summary = pd.DataFrame({
        "food_count": cat_pivot["05"],
        "shop_count": cat_pivot["06"],
        "n_cats": (cat_pivot > 0).sum(axis=1),
        "cat_entropy": cat_pivot.apply(lambda r: _shannon_entropy(r.to_numpy(dtype=float)), axis=1),
    }).reset_index()
    grid = grid.merge(cat_summary, on=["gx", "gy"], how="left")
    for col in ("food_count", "shop_count", "n_cats"):
        grid[col] = grid[col].fillna(0).astype(int)
    grid["cat_entropy"] = grid["cat_entropy"].fillna(0.0)

    cell_area = step_km ** 2
    grid["poi_density_km2"] = grid["total_count"] / cell_area
    grid["log_density"] = np.log1p(grid["poi_density_km2"])

    # 标记属性：餐饮人均消费（支持稀疏插值 + 对数正态克里金）
    if "cost" in work.columns:
        food_cost = work[(work["cat"] == "05") & pd.to_numeric(work["cost"], errors="coerce").gt(0)].copy()
        food_cost["cost"] = pd.to_numeric(food_cost["cost"], errors="coerce")
        fc_agg = food_cost.groupby(["gx", "gy"])["cost"].agg(
            food_cost_n="count",
            food_cost_median="median",
            food_cost_mean="mean",
            food_cost_std="std",
        ).reset_index()
        grid = grid.merge(fc_agg, on=["gx", "gy"], how="left")
    else:
        grid["food_cost_n"] = 0
        grid["food_cost_median"] = np.nan
        grid["food_cost_mean"] = np.nan
        grid["food_cost_std"] = np.nan

    grid["food_cost_n"] = grid["food_cost_n"].fillna(0).astype(int)
    grid["is_cost_sampled"] = grid["food_cost_n"] >= min_cost_samples
    grid["food_cost_stable"] = grid["food_cost_median"].where(grid["is_cost_sampled"])
    grid["log_food_cost"] = np.log1p(grid["food_cost_stable"])

    # 标记属性：全商业评分（辅助属性）
    if "rating" in work.columns:
        rat = work[pd.to_numeric(work["rating"], errors="coerce").gt(0)].copy()
        rat["rating"] = pd.to_numeric(rat["rating"], errors="coerce")
        r_agg = rat.groupby(["gx", "gy"])["rating"].agg(rating_n="count", rating_mean="mean").reset_index()
        grid = grid.merge(r_agg, on=["gx", "gy"], how="left")
    else:
        grid["rating_n"] = 0
        grid["rating_mean"] = np.nan
    grid["rating_n"] = grid["rating_n"].fillna(0).astype(int)
    grid["rating_stable"] = grid["rating_mean"].where(grid["rating_n"] >= min_cost_samples)
    grid["step_km"] = step_km
    return grid


def attach_metro_covariates(grid: pd.DataFrame, metro_df: pd.DataFrame) -> pd.DataFrame:
    """基于激活地铁站表计算格网外生交通可达性特征：最近距离、对数距离与 2 km 线网辐射指数。"""
    out = grid.copy()
    if metro_df.empty:
        return out
    if "x_km" not in metro_df.columns or "y_km" not in metro_df.columns:
        metro_df = project_to_local_km(metro_df)
    m_xy = metro_df[["x_km", "y_km"]].to_numpy(dtype=float)
    m_lines = metro_df["n_lines"].to_numpy(dtype=float) if "n_lines" in metro_df.columns else np.ones(len(m_xy))
    g_xy = out[["x_km", "y_km"]].to_numpy(dtype=float)

    tree = cKDTree(m_xy)
    d_nearest, _ = tree.query(g_xy, k=1)
    out["d_metro_km"] = d_nearest
    out["ln_d_metro"] = np.log(np.maximum(d_nearest, 0.25))

    # 2 km 缓冲圈内站点数与换乘线路总数 + 全城距离衰减辐射力指数
    nbrs = tree.query_ball_point(g_xy, r=2.0)
    out["metro_stations_2km"] = [len(idx) for idx in nbrs]
    out["metro_lines_2km"] = [float(np.sum(m_lines[idx])) if idx else 0.0 for idx in nbrs]

    dist_mat = np.linalg.norm(g_xy[:, None, :] - m_xy[None, :, :], axis=2)
    out["metro_gravity"] = np.sum(m_lines[None, :] / (dist_mat + 0.5), axis=1)
    return out


def _audit_variable(values: np.ndarray) -> dict[str, float | int]:
    vals = np.asarray(values, dtype=float)
    vals = vals[np.isfinite(vals)]
    if len(vals) == 0:
        return {"n": 0}
    log_vals = np.log1p(np.maximum(vals, 0.0))
    return {
        "n": int(len(vals)),
        "min": float(np.min(vals)),
        "p25": float(np.quantile(vals, 0.25)),
        "median": float(np.median(vals)),
        "mean": float(np.mean(vals)),
        "p75": float(np.quantile(vals, 0.75)),
        "p90": float(np.quantile(vals, 0.90)),
        "max": float(np.max(vals)),
        "skewness": float(stats.skew(vals, bias=False)) if len(vals) > 2 else 0.0,
        "log1p_skewness": float(stats.skew(log_vals, bias=False)) if len(vals) > 2 else 0.0,
    }


def build_multi_scale_datasets(
    df: pd.DataFrame,
    scales_km: tuple[float, ...] = (0.5, 1.0, 2.0),
    min_cost_samples: int = 3,
    metro_df: pd.DataFrame | None = None,
    out_dir: Path = GEOSTATS_DIR,
) -> tuple[dict[float, pd.DataFrame], dict[str, object]]:
    """构建并落盘多尺度区域化变量格网（含可选外生交通协变量）与数据审计 JSON。"""
    df_proj = project_to_local_km(df)
    out_dir.mkdir(parents=True, exist_ok=True)
    metro_path = out_dir / "beijing_metro_stations.csv"
    if metro_df is None and metro_path.exists():
        metro_df = pd.read_csv(metro_path)

    grids: dict[float, pd.DataFrame] = {}
    audit: dict[str, object] = {
        "n_poi_total": int(len(df_proj)),
        "n_poi_7cat": int(df_proj["cat"].isin(CATEGORIES).sum()) if "cat" in df_proj.columns else int(len(df_proj)),
        "n_metro_stations": int(len(metro_df)) if metro_df is not None else 0,
        "crs": "EPSG:32650 (UTM 50N), centered at Tiananmen (116.3974, 39.9093), unit=km",
        "extent_km": {
            "x_min": round(float(df_proj["x_km"].min()), 2),
            "x_max": round(float(df_proj["x_km"].max()), 2),
            "y_min": round(float(df_proj["y_km"].min()), 2),
            "y_max": round(float(df_proj["y_km"].max()), 2),
        },
        "min_cost_samples": min_cost_samples,
        "scales": {},
    }

    for step_km in scales_km:
        g = build_scale_grid(df_proj, step_km=step_km, min_cost_samples=min_cost_samples)
        if metro_df is not None and not metro_df.empty:
            g = attach_metro_covariates(g, metro_df)
        grids[step_km] = g
        tag = f"{int(round(step_km * 1000))}m"
        g.to_csv(out_dir / f"grid_{tag}.csv", index=False)
        occ = g[g["total_count"] > 0]
        cost_obs = g.loc[g["is_cost_sampled"], "food_cost_stable"].to_numpy()
        audit["scales"][tag] = {
            "step_km": step_km,
            "total_cells": int(len(g)),
            "occupied_cells": int(len(occ)),
            "empty_cells": int(len(g) - len(occ)),
            "food_cost_any_cells": int((g["food_cost_n"] >= 1).sum()),
            "food_cost_stable_cells": int(len(cost_obs)),
            "poi_density_all_cells": _audit_variable(g["poi_density_km2"].to_numpy()),
            "poi_density_occupied_cells": _audit_variable(occ["poi_density_km2"].to_numpy()),
            "food_cost_stable": _audit_variable(cost_obs),
        }

    (out_dir / "data_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return grids, audit
