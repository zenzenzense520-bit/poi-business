"""Step 2 地统计核心引擎单元测试：地铁协变量、局部/全局克里金、SK/KED/IK 与空间分块验证。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from poi_business.geostats.kriging import krige, lognormal_back_transform, simple_krige
from poi_business.geostats.methods import ALL_METHODS, fit_models, predict_indicator, predict_surface
from poi_business.geostats.regionalized import attach_metro_covariates
from poi_business.geostats.validation import (
    cross_validate_random,
    cross_validate_spatial_block,
    leave_one_out,
)
from poi_business.geostats.variography import fit_variogram


def _synthetic_field(n: int = 80, seed: int = 101):
    rng = np.random.default_rng(seed)
    xy = rng.uniform(-15.0, 15.0, size=(n, 2))
    cov = np.column_stack([np.log(np.maximum(np.hypot(xy[:, 0] - 3.0, xy[:, 1]), 0.3)), np.exp(-np.hypot(xy[:, 0], xy[:, 1]) / 8.0)])
    log_z = 3.8 - 0.35 * cov[:, 0] + 0.5 * cov[:, 1] + 0.25 * np.sin(xy[:, 0] / 5.0) + rng.normal(0.0, 0.15, n)
    raw_z = np.expm1(log_z)
    return xy, raw_z, cov


def test_attach_metro_covariates() -> None:
    grid = pd.DataFrame({"x_km": [0.0, 5.0], "y_km": [0.0, 0.0]})
    metro = pd.DataFrame({"x_km": [0.0, 1.0], "y_km": [0.0, 0.0], "n_lines": [3, 1]})
    out = attach_metro_covariates(grid, metro)
    assert np.isclose(out.loc[0, "d_metro_km"], 0.0)
    assert out.loc[0, "metro_stations_2km"] == 2
    assert np.isclose(out.loc[0, "metro_lines_2km"], 4.0)
    assert out.loc[0, "metro_gravity"] > out.loc[1, "metro_gravity"]


def test_local_kriging_matches_global_when_k_ge_n() -> None:
    xy, raw_z, cov = _synthetic_field(n=45, seed=7)
    log_z = np.log1p(raw_z)
    fitted = fit_variogram(xy, log_z, max_lag=20.0, lag_width=3.0)
    targets = np.array([[0.5, -1.2], [4.0, 3.0], [-6.0, 2.5]])

    g_pred = krige(xy, log_z, targets, fitted, anisotropic=True, drift="external", train_covariates=cov, target_covariates=cov[:3], max_neighbors=None)
    l_pred = krige(xy, log_z, targets, fitted, anisotropic=True, drift="external", train_covariates=cov, target_covariates=cov[:3], max_neighbors=45)
    np.testing.assert_allclose(g_pred.mean, l_pred.mean, rtol=1e-7, atol=1e-7)
    np.testing.assert_allclose(g_pred.variance, l_pred.variance, rtol=1e-7, atol=1e-7)


def test_simple_krige_and_lognormal_back_transform() -> None:
    xy, raw_z, _ = _synthetic_field(n=50, seed=11)
    log_z = np.log1p(raw_z)
    fitted = fit_variogram(xy, log_z, max_lag=20.0, lag_width=3.0)
    mu = float(np.mean(log_z))
    far = np.array([[200.0, 200.0]])
    sk_far = simple_krige(xy, log_z, far, fitted, known_mean=mu, max_neighbors=20)
    assert abs(float(sk_far.mean[0]) - mu) < 0.05

    pred, sd = lognormal_back_transform(sk_far.mean, sk_far.variance)
    assert np.all(np.isfinite(pred)) and np.all(pred > 0) and np.all(sd >= 0)


def test_all_methods_and_three_cv_schemes() -> None:
    xy, raw_z, cov = _synthetic_field(n=80, seed=42)
    models = fit_models(xy, raw_z, covariates=cov, use_log1p=True, max_lag_km=20.0, lag_width_km=3.0)
    targets = xy[:10]
    for m in ALL_METHODS:
        res = predict_surface(m, xy, raw_z, targets, models, train_covariates=cov, target_covariates=cov[:10], max_neighbors=24)
        assert res.predicted.shape == (10,)
        assert np.all(np.isfinite(res.predicted))

    t75 = float(np.quantile(raw_z, 0.75))
    ind_fit = fit_variogram(xy, (raw_z > t75).astype(float), max_lag=20.0, lag_width=3.0)
    prob, _, _ = predict_indicator(xy, raw_z, targets, t75, ind_fit, max_neighbors=24)
    assert np.all((prob >= 0.0) & (prob <= 1.0))

    loo = leave_one_out(xy, raw_z, (t75,), models, {t75: ind_fit}, covariates=cov, max_neighbors=24)
    rnd = cross_validate_random(xy, raw_z, (t75,), covariates=cov, folds=3, max_lag_km=20.0, lag_width_km=3.0, max_neighbors=24)
    blk = cross_validate_spatial_block(xy, raw_z, (t75,), covariates=cov, block_size_km=8.0, folds=3, max_lag_km=20.0, lag_width_km=3.0, max_neighbors=24)
    for cv_res in (loo, rnd, blk):
        assert len(cv_res.continuous) == len(ALL_METHODS)
        assert 0.0 <= cv_res.indicator[0].brier_score <= 1.0
        assert 0.0 <= cv_res.indicator[0].roc_auc <= 1.0
