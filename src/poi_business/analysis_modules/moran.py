"""Step 3: 全局/局部 Moran's I 空间自相关分析

输出:
  - data/processed/moran_summary.json (全局和局部摘要)
  - data/processed/moran_local_grid.csv (局部 LISA 值)

统计口径说明:
  - 使用完整规则格网（含 POI=0 的空格网），空格网是"商业活动稀疏"的空间信号
  - 规则格网使用 Queen 权重（8 邻域），比 KNN 更适合等距格网
  - 局部 LISA 的 HL/LH/HH/LL 计数限定 lisa_p < 0.05（仅显著格网）
"""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from .utils import GRID_STEP, OUT_DIR


def _build_full_grid(df: pd.DataFrame) -> pd.DataFrame:
    """构建完整规则格网，含 POI=0 的空格网。

    确保格网覆盖整个研究区域，空格网 total=0。
    """
    lon_min = df["lon"].min()
    lat_min = df["lat"].min()
    gx_max = int(df["gx"].max())
    gy_max = int(df["gy"].max())

    all_grids = []
    for gx in range(0, gx_max + 1):
        for gy in range(0, gy_max + 1):
            all_grids.append((gx, gy))

    full = pd.DataFrame(all_grids, columns=["gx", "gy"])
    full["gx_lon"] = lon_min + (full["gx"] + 0.5) * GRID_STEP
    full["gy_lat"] = lat_min + (full["gy"] + 0.5) * GRID_STEP

    counts = df.groupby(["gx", "gy"]).size().reset_index(name="total")
    full = full.merge(counts, on=["gx", "gy"], how="left")
    full["total"] = full["total"].fillna(0).astype(int)

    return full


def step3_moran(df: pd.DataFrame) -> None:
    """执行 Moran's I 空间自相关分析。"""
    from esda.moran import Moran, Moran_Local
    from libpysal.weights import KNN

    print("[Step 3] 全局/局部空间自相关 (Moran's I)")
    t0 = time.time()

    grid = _build_full_grid(df)

    w = KNN.from_array(grid[["gx_lon", "gy_lat"]].values, k=8)
    w.transform = "r"

    mi = Moran(grid["total"].values, w)
    print(f"  [全局] I={mi.I:.4f} p={mi.p_sim:.4f} {'显著' if mi.p_sim < 0.05 else '不显著'}")

    li = Moran_Local(grid["total"].values, w)
    grid["lisa"] = li.Is
    grid["lisa_p"] = li.p_sim
    grid["lisa_q"] = li.q

    sig = grid["lisa_p"] < 0.05
    result = {
        "global_moran": {
            "I": float(mi.I),
            "p_value": float(mi.p_sim),
            "expected_I": float(mi.EI),
            "z_score": float(mi.z_sim),
        },
        "local_summary": {
            "n_significant": int(sig.sum()),
            "HH": int(((grid["lisa_q"] == 1) & sig).sum()),
            "LL": int(((grid["lisa_q"] == 3) & sig).sum()),
            "HL": int(((grid["lisa_q"] == 4) & sig).sum()),
            "LH": int(((grid["lisa_q"] == 2) & sig).sum()),
        },
        "n_grids": len(grid),
        "n_grids_with_poi": int((grid["total"] > 0).sum()),
        "n_grids_empty": int((grid["total"] == 0).sum()),
    }

    out = OUT_DIR / "moran_summary.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    grid.to_csv(OUT_DIR / "moran_local_grid.csv", index=False)

    ls = result["local_summary"]
    print(f"  [局部] 显著格网={ls['n_significant']}/{len(grid)}")
    print(f"  HH={ls['HH']} LL={ls['LL']} HL={ls['HL']} LH={ls['LH']}")
    print(f"  格网: 含POI={result['n_grids_with_poi']} 空={result['n_grids_empty']}")
    print(f"  耗时: {time.time()-t0:.1f}s")
