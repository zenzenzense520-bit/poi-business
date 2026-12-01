"""fetch_metro.py - 使用高德 polygon + 四叉树自适应细分子网格抓取北京地铁站点 (150500)。

输出：data/processed/geostats/beijing_metro_stations.csv
用途：为外部漂移克里金 (KED) 提供外生交通可达性协变量（最近地铁站距离、2 km 内地铁线网密度）。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
import pandas as pd

from poi_business.amap_client import AmapClient
from poi_business.roi import ROIS, Grid, make_grids

from .regionalized import GEOSTATS_DIR, project_to_local_km

SPLIT_THRESHOLD = 180
MIN_CELL_DEG = 0.012


def _poly(x0: float, x1: float, y0: float, y1: float) -> str:
    return f"{x0:.6f},{y0:.6f};{x1:.6f},{y0:.6f};{x1:.6f},{y1:.6f};{x0:.6f},{y1:.6f};{x0:.6f},{y0:.6f}"


def _fetch_quad(client: AmapClient, x0: float, x1: float, y0: float, y1: float, out: dict[str, dict]) -> None:
    poly = _poly(x0, x1, y0, y1)
    first = client.fetch_polygon(poly, "150500", page=1)
    total = int(first.get("count", 0))
    if total >= SPLIT_THRESHOLD and (x1 - x0) > MIN_CELL_DEG and (y1 - y0) > MIN_CELL_DEG:
        mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        for sx0, sx1 in ((x0, mx), (mx, x1)):
            for sy0, sy1 in ((y0, my), (my, y1)):
                _fetch_quad(client, sx0, sx1, sy0, sy1, out)
        return

    pages = [first]
    page = 2
    while len(pages[-1].get("pois") or []) == 25 and (page - 1) * 25 < total:
        pages.append(client.fetch_polygon(poly, "150500", page=page))
        page += 1

    for data in pages:
        for p in data.get("pois") or []:
            pid = p.get("id")
            if pid and pid not in out:
                out[pid] = p


def fetch_metro_stations(
    out_csv: Path | None = None,
    margin_deg: float = 0.03,
) -> pd.DataFrame:
    """抓取研究区及外缘缓冲区地铁站（过滤纯在建站点），保存并返回 DataFrame。"""
    load_dotenv(Path(__file__).resolve().parents[3] / ".env")
    key = os.environ.get("AMAP_KEY", "").strip()
    if not key:
        raise RuntimeError("未检测到 AMAP_KEY，请在 .env 或环境变量中配置。")

    bbox = dict(ROIS["city"])
    bbox = {
        "lon_min": bbox["lon_min"] - margin_deg,
        "lon_max": bbox["lon_max"] + margin_deg,
        "lat_min": bbox["lat_min"] - margin_deg,
        "lat_max": bbox["lat_max"] + margin_deg,
    }
    roots: list[Grid] = make_grids(bbox, step=0.12)
    client = AmapClient(key, qps=3.0)
    raw: dict[str, dict] = {}
    for g in roots:
        _fetch_quad(client, g.lon_min, g.lon_max, g.lat_min, g.lat_max, raw)

    rows = []
    for pid, p in raw.items():
        if str(p.get("typecode", "")) != "150500":
            continue
        loc = str(p.get("location", "")).split(",")
        if len(loc) != 2:
            continue
        lines_raw = [s.strip() for s in str(p.get("address", "")).split(";") if s.strip()]
        op_lines = [s for s in lines_raw if not s.startswith("(在建)")]
        if lines_raw and not op_lines:
            continue
        rows.append(
            {
                "id": pid,
                "name": p.get("name", ""),
                "typecode": p.get("typecode", ""),
                "lines": ";".join(op_lines),
                "n_lines": max(1, len(op_lines)),
                "adname": p.get("adname", ""),
                "lon": float(loc[0]),
                "lat": float(loc[1]),
            }
        )

    df = pd.DataFrame(rows).drop_duplicates(subset=["id"]).reset_index(drop=True)
    df = project_to_local_km(df)
    target = out_csv or (GEOSTATS_DIR / "beijing_metro_stations.csv")
    target.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(target, index=False)
    print(f"[METRO] api_calls={client.calls}, raw_unique={len(raw)}, active_stations={len(df)} -> {target}")
    return df


def main() -> int:
    fetch_metro_stations()
    return 0


if __name__ == "__main__":
    sys.exit(main())
