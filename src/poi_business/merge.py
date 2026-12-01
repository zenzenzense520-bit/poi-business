"""merge.py - 合并抓取 chunks 为统一数据集（按 id 去重）

用法:
  uv run python -m poi_business.merge

输出:
  - data/processed/beijing_poi.csv.gz   统一 POI 表（含 lon/lat）
  - data/processed/summary.json         数量与按大类统计
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CHUNK_DIR = ROOT / "data" / "raw" / "chunks"
PROGRESS_FILE = ROOT / "data" / "raw" / "progress.json"
OUT_DIR = ROOT / "data" / "processed"

# 高德 v3 place 返回字段子集
KEEP = [
    "id", "name", "type", "typecode", "address", "location",
    "tel", "pname", "cityname", "adname", "business_area",
]


def _parse_positive_float(val: object) -> float:
    """解析高德 biz_ext 中的数值字段，过滤空列表 [] 与非正值。"""
    if not isinstance(val, (int, float, str)):
        return np.nan
    s = str(val).strip()
    if not s:
        return np.nan
    try:
        v = float(s)
    except ValueError:
        return np.nan
    return v if math.isfinite(v) and v > 0 else np.nan


def _iter_pois(chunk_dir: Path = CHUNK_DIR):
    for fp in sorted(chunk_dir.glob("*.json")):
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        for poi in data.get("pois") or []:
            row = {k: poi.get(k) for k in KEEP}
            bx = poi.get("biz_ext")
            bx = bx if isinstance(bx, dict) else {}
            row["cost"] = _parse_positive_float(bx.get("cost"))
            row["rating"] = _parse_positive_float(bx.get("rating"))
            yield row


def merge_chunks(
    chunk_dir: Path = CHUNK_DIR,
    out_dir: Path = OUT_DIR,
    progress_file: Path = PROGRESS_FILE,
) -> tuple[pd.DataFrame, dict]:
    """合并分页 JSON，提取经纬度及 biz_ext 消费/评分属性，返回去重 DataFrame 与汇总统计。"""
    rows = list(_iter_pois(chunk_dir))
    if not rows:
        raise FileNotFoundError(f"无数据，请检查目录或先运行 crawl: {chunk_dir}")

    df = pd.DataFrame(rows)
    # location 形如 "116.40,39.90" -> lon/lat 两列
    split = df["location"].astype(str).str.split(",", expand=True)
    df["lon"] = pd.to_numeric(split[0], errors="coerce")
    df["lat"] = pd.to_numeric(split[1], errors="coerce")
    df = df.drop_duplicates(subset="id", keep="first")

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "beijing_poi.csv.gz"
    df.to_csv(out_path, index=False, compression="gzip")

    summary: dict[str, object] = {
        "n_raw": len(rows),
        "n_unique": int(len(df)),
        "cost_valid": int(df["cost"].notna().sum()),
        "rating_valid": int(df["rating"].notna().sum()),
        "by_type": {k: int(v) for k, v in df["type"].astype(str).str[:2].value_counts().items()},
        "file": str(out_path),
    }
    if progress_file.exists():
        try:
            prog = json.loads(progress_file.read_text(encoding="utf-8"))
            summary["crawl_tasks"] = len(prog)
            summary["crawl_ceiling_ge200"] = sum(
                1 for v in prog.values() if isinstance(v, dict) and (v.get("count") or 0) >= 200
            )
        except json.JSONDecodeError:
            pass

    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return df, summary


def main() -> int:
    try:
        df, summary = merge_chunks()
    except FileNotFoundError as e:
        print(f"[ERROR] {e}")
        return 1
    print(
        f"[DONE] POI 总数={len(df)} (去重前 {summary['n_raw']}), "
        f"cost有效={summary['cost_valid']}, rating有效={summary['rating_valid']} -> {summary['file']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
