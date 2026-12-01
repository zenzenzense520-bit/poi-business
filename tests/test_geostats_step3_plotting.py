"""Step 3 地统计出图与排版工具测试（无数据依赖，使用合成格网验证）。"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from poi_business.geostats.plotting import (
    _to_2d,
    configure_style,
    plot_eda_skewness,
    plot_probability_uncertainty,
)


def test_to_2d_and_plot_rendering_smoke(tmp_path: Path) -> None:
    configure_style()
    nx, ny = 6, 5
    gx, gy = np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij")
    grid = pd.DataFrame({
        "gx": gx.ravel(),
        "gy": gy.ravel(),
        "step_km": 1.0,
        "x_km": -3.0 + gx.ravel() + 0.5,
        "y_km": -2.0 + gy.ravel() + 0.5,
    })
    rng = np.random.default_rng(5)
    n = len(grid)
    grid["food_cost_stable"] = 20.0 + rng.lognormal(2.5, 0.5, size=n)
    grid["log_food_cost"] = np.log1p(grid["food_cost_stable"])
    grid["is_cost_sampled"] = True

    arr, xs, ys, ext = _to_2d(grid, grid["food_cost_stable"].to_numpy())
    assert arr.shape == (ny, nx)
    assert len(xs) == nx and len(ys) == ny and len(ext) == 4

    eda_png = tmp_path / "eda.png"
    plot_eda_skewness(grid, eda_png)
    assert eda_png.exists() and eda_png.stat().st_size > 1000
    assert eda_png.with_suffix(".pdf").exists()

    p75, p90 = 50.0, 70.0
    npz = {
        f"cost_prob_gt_{p75:.1f}": rng.uniform(0.0, 1.0, size=n),
        f"cost_prob_gt_{p90:.1f}": rng.uniform(0.0, 1.0, size=n),
        "cost_log_std_OK": rng.uniform(0.1, 0.4, size=n),
    }
    prob_png = tmp_path / "prob.png"
    plot_probability_uncertainty(grid, npz, (p75, p90), prob_png)
    assert prob_png.exists() and prob_png.stat().st_size > 1000
