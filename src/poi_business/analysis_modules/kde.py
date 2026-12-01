"""Step 2: 核密度估计 (KDE)

输出: data/processed/kde_{type}.csv
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

from .utils import CATEGORIES, OUT_DIR, make_grid


def step2_kde(df: pd.DataFrame) -> None:
    """对各大类 POI 执行核密度估计。"""
    from scipy.stats import gaussian_kde

    print("[Step 2] 核密度估计 (KDE)")
    t0 = time.time()

    grid_agg = df.groupby(["gx", "gy"]).agg(
        gx_lon=("gx_lon", "first"),
        gy_lat=("gy_lat", "first"),
    ).reset_index()

    for code, name in CATEGORIES.items():
        sub = df[df["cat"] == code]
        if len(sub) < 10:
            print(f"  [SKIP] {name}: 仅 {len(sub)} 条")
            continue

        counts = sub.groupby(["gx", "gy"]).size().reset_index(name="count")
        merged = grid_agg.merge(counts, on=["gx", "gy"], how="inner")

        coords = merged[["gx_lon", "gy_lat"]].values.T
        weights = merged["count"].values.astype(float)

        kde = gaussian_kde(coords, weights=weights, bw_method=0.08)
        densities = kde(coords)

        result = merged[["gx_lon", "gy_lat"]].copy()
        result["density"] = densities
        result["count"] = merged["count"]
        result = result.sort_values("density", ascending=False)

        out = OUT_DIR / f"kde_{code}.csv"
        result.to_csv(out, index=False)
        print(f"  [{name}] grids={len(result)} top_density={result['density'].max():.4f} -> {out.name}")

    print(f"  耗时: {time.time()-t0:.1f}s")
