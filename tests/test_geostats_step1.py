"""Step 1 地统计扩展模块单元测试：biz_ext 提取、投影网格化与分块变异函数。"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from poi_business.geostats.regionalized import build_scale_grid, project_to_local_km
from poi_business.geostats.variography import drift_fit, empirical_variogram, fit_variogram
from poi_business.merge import _parse_positive_float, merge_chunks


def test_parse_positive_float_handles_amap_quirks() -> None:
    assert _parse_positive_float("45.5") == 45.5
    assert _parse_positive_float(88) == 88.0
    assert np.isnan(_parse_positive_float([]))
    assert np.isnan(_parse_positive_float(""))
    assert np.isnan(_parse_positive_float("0"))
    assert np.isnan(_parse_positive_float("-5"))
    assert np.isnan(_parse_positive_float(None))


def test_merge_chunks_extracts_cost_rating_and_ceiling(tmp_path: Path) -> None:
    chunks = tmp_path / "chunks"
    chunks.mkdir()
    out_dir = tmp_path / "processed"
    prog = tmp_path / "progress.json"

    (chunks / "poi_05_g0001_p1.json").write_text(
        json.dumps(
            {
                "pois": [
                    {
                        "id": "P1",
                        "name": "A",
                        "type": "餐饮服务;中餐厅",
                        "typecode": "050100",
                        "address": "addr",
                        "location": "116.40,39.91",
                        "biz_ext": {"cost": "68.0", "rating": "4.6"},
                    },
                    {
                        "id": "P2",
                        "name": "B",
                        "type": "餐饮服务;快餐",
                        "typecode": "050300",
                        "address": "addr",
                        "location": "116.41,39.91",
                        "biz_ext": {"cost": [], "rating": "4.1"},
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    prog.write_text(json.dumps({"g0001_05": {"complete": True, "count": 200}}), encoding="utf-8")

    df, summary = merge_chunks(chunk_dir=chunks, out_dir=out_dir, progress_file=prog)
    assert len(df) == 2
    assert summary["cost_valid"] == 1
    assert summary["rating_valid"] == 2
    assert summary["crawl_ceiling_ge200"] == 1
    assert (out_dir / "beijing_poi.csv.gz").exists()


def test_project_and_build_scale_grid_utm_km() -> None:
    df = pd.DataFrame(
        {
            "id": ["1", "2", "3", "4"],
            "typecode": ["050100", "050100", "050100", "060100"],
            "lon": [116.3974, 116.3980, 116.3985, 116.4200],
            "lat": [39.9093, 39.9095, 39.9098, 39.9300],
            "cost": [40.0, 60.0, 80.0, 100.0],
            "rating": [4.5, 4.2, 4.8, 4.0],
        }
    )
    proj = project_to_local_km(df)
    # 天安门自身距离原点应小于 0.05 km
    assert proj.loc[0, "r_center_km"] < 0.05

    grid = build_scale_grid(proj, step_km=1.0, min_cost_samples=3)
    assert grid["total_count"].sum() == 4
    assert (grid["total_count"] == 0).any()
    assert int(grid["is_cost_sampled"].sum()) == 1
    sampled_val = float(grid.loc[grid["is_cost_sampled"], "food_cost_stable"].iloc[0])
    assert sampled_val == 60.0


def test_chunked_empirical_variogram_matches_exact_triu() -> None:
    rng = np.random.default_rng(7)
    coords = rng.uniform(-20.0, 20.0, size=(75, 2))
    values = np.sin(coords[:, 0] / 8.0) + rng.normal(0.0, 0.2, size=75)

    exp_chunked = empirical_variogram(coords, values, max_lag=25.0, lag_width=2.5, direction=45.0, block_size=13)

    # 与一次性上三角直接枚举对比
    i, j = np.triu_indices(len(coords), k=1)
    delta = coords[j] - coords[i]
    dist = np.linalg.norm(delta, axis=1)
    sq = 0.5 * (values[j] - values[i]) ** 2
    az = np.mod(np.degrees(np.arctan2(delta[:, 0], delta[:, 1])), 180.0)
    diff = np.abs((az - 45.0 + 90.0) % 180.0 - 90.0)
    keep = (dist > 0) & (dist <= 25.0) & (diff <= 22.5)
    bins = np.minimum(np.floor(dist[keep] / 2.5).astype(int), 9)
    counts = np.bincount(bins, minlength=10)
    occ = counts > 0

    np.testing.assert_array_equal(exp_chunked.counts, counts[occ])
    np.testing.assert_allclose(exp_chunked.semivariances, np.bincount(bins, weights=sq[keep], minlength=10)[occ] / counts[occ], rtol=1e-12)


def test_drift_and_fit_variogram_pipeline() -> None:
    rng = np.random.default_rng(12)
    coords = rng.uniform(-15.0, 15.0, size=(120, 2))
    r = np.maximum(np.linalg.norm(coords, axis=1), 1.0)
    vals = 5.0 - 0.6 * np.log(r) + 0.3 * np.exp(-np.abs(coords[:, 0]) / 5.0) + rng.normal(0, 0.1, 120)
    _, res, r2 = drift_fit(coords, vals, "radial")
    assert r2 > 0.3
    fitted = fit_variogram(coords, res, max_lag=20.0, lag_width=2.5)
    assert fitted.isotropic.range_km > 0
    assert fitted.anisotropy.ratio >= 1.0
