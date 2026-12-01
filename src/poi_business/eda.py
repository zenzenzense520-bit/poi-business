"""eda.py - 数据质检与探索性分析

用法: uv run python -m poi_business.eda
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "processed" / "beijing_poi.csv.gz"
OUT = ROOT / "data" / "processed" / "eda_report.txt"


def main() -> int:
    df = pd.read_csv(DATA)
    lines: list[str] = []
    w = lines.append

    w("=" * 60)
    w("北京 POI 数据质检报告")
    w("=" * 60)

    # 1. 基本信息
    w(f"\n[1] 基本信息")
    w(f"  总记录数: {len(df):,}")
    w(f"  唯一 POI: {df['id'].nunique():,}")
    w(f"  字段: {list(df.columns)}")
    w(f"  缺失值:")
    for col in df.columns:
        n = df[col].isna().sum()
        if n > 0:
            w(f"    {col}: {n:,} ({n/len(df)*100:.1f}%)")

    # 2. 坐标范围
    w(f"\n[2] 坐标范围 (WGS84)")
    w(f"  经度: {df['lon'].min():.4f} ~ {df['lon'].max():.4f}")
    w(f"  纬度: {df['lat'].min():.4f} ~ {df['lat'].max():.4f}")
    out_range = df[(df["lon"] < 115.5) | (df["lon"] > 118.0) |
                   (df["lat"] < 39.0) | (df["lat"] > 41.5)]
    w(f"  范围外异常: {len(out_range)} 条")

    # 3. 大类分布
    w(f"\n[3] 大类分布")
    df["type_prefix"] = df["type"].str[:2]
    vc = df["type_prefix"].value_counts()
    for tp, cnt in vc.items():
        w(f"  {tp}: {cnt:,} ({cnt/len(df)*100:.1f}%)")

    # 4. 名称质量
    w(f"\n[4] 名称质量")
    w(f"  空名称: {df['name'].isna().sum()}")
    w(f"  名称长度均值: {df['name'].str.len().mean():.1f}")

    # 5. 地址覆盖率
    w(f"\n[5] 地址覆盖率")
    has_addr = df["address"].notna() & (df["address"] != "")
    w(f"  有地址: {has_addr.sum():,} ({has_addr.mean()*100:.1f}%)")

    # 6. 区县分布 (top10)
    w(f"\n[6] 区县分布 (Top 10)")
    if "adname" in df.columns:
        for ad, cnt in df["adname"].value_counts().head(10).items():
            w(f"  {ad}: {cnt:,}")

    # 7. 按大类 POI 数量统计
    w(f"\n[7] 按大类 POI 数量")
    cat_stats = df.groupby("type_prefix").agg(
        n=("id", "count"),
        n_unique=("id", "nunique"),
        lon_mean=("lon", "mean"),
        lat_mean=("lat", "mean"),
    )
    for tp, row in cat_stats.iterrows():
        w(f"  {tp}: n={int(row['n']):,} unique={int(row['n_unique']):,} "
          f"center=({row['lon_mean']:.3f},{row['lat_mean']:.3f})")

    # 8. 重复检测
    w(f"\n[8] 重复检测")
    dup = df[df.duplicated(subset=["id"], keep=False)]
    w(f"  重复 id 数: {dup['id'].nunique()}")

    report = "\n".join(lines)
    print(report)
    OUT.write_text(report, encoding="utf-8")
    print(f"\n[SAVED] {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
