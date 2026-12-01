"""pipeline.py - Step 2 完整地统计建模流水线：餐饮消费真实缺测插值 + 商业密度抽样重建 + MAUP。

用法:
  uv run python -m poi_business.geostats.pipeline
"""

from __future__ import annotations

from dataclasses import asdict
import json
import logging
import sys
import time

import numpy as np

from poi_business.analysis_modules.utils import load_data

from .methods import ALL_METHODS, fit_models, predict_indicator, predict_surface
from .regionalized import GEOSTATS_DIR, build_multi_scale_datasets
from .validation import (
    _compute_continuous_metrics,
    cross_validate_random,
    cross_validate_spatial_block,
    leave_one_out,
    metrics_as_dict,
)
from .variography import FittedVariogram, drift_fit, fit_variogram

LOGGER = logging.getLogger(__name__)
COV_COLS = ["ln_d_metro", "metro_gravity", "ln_r"]


def _variogram_dict(fitted: FittedVariogram) -> dict[str, object]:
    return {
        "isotropic": asdict(fitted.isotropic),
        "anisotropy": asdict(fitted.anisotropy),
        "directional": [
            {"azimuth_deg": e.direction, **asdict(m)} for e, m in zip(fitted.experiments, fitted.directional_models)
        ],
    }


def _ols_r2(X: np.ndarray, y: np.ndarray) -> float:
    des = np.column_stack((np.ones(len(y)), (X - np.mean(X, axis=0)) / np.maximum(np.std(X, axis=0), 1e-6)))
    res = y - des @ np.linalg.lstsq(des, y, rcond=None)[0]
    return float(1.0 - np.var(res) / max(float(np.var(y)), 1e-12))


def _write_cv_markdown(cv_list: list, density_holdout: list[dict], out_path) -> None:
    lines = ["# 地统计交叉验证与盲区重建对比表", ""]
    for res in cv_list:
        lines += [
            f"## 餐饮消费插值：{res.scheme}",
            "",
            "| 方法 | ME (元) | RMSE (元) | MAE (元) | log-RMSE | ASE | RMSSE |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for c in res.continuous:
            ase = "—" if c.ase_log1p is None else f"{c.ase_log1p:.3f}"
            rmsse = "—" if c.rmsse_log1p is None else f"{c.rmsse_log1p:.3f}"
            lines.append(
                f"| {c.method} | {c.me:+.2f} | {c.rmse:.2f} | {c.mae:.2f} | {c.rmse_log1p:.3f} | {ase} | {rmsse} |"
            )
        lines += ["", "| 指示阈值 (元) | Brier | ROC-AUC | 超标样本占比 |", "|---:|---:|---:|---:|"]
        for ind in res.indicator:
            lines.append(f"| {ind.threshold:.1f} | {ind.brier_score:.4f} | {ind.roc_auc:.3f} | {ind.prevalence:.3f} |")
        lines.append("")

    if density_holdout:
        lines += [
            "## 商业密度稀疏抽样盲区重建（1000m 格网：500 抽样点预测其余 2,611 未采样格网）",
            "",
            "| 方法 | ME | RMSE | MAE | log-RMSE | ASE | RMSSE |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for c in density_holdout:
            ase = "—" if c["ase_log1p"] is None else f"{c['ase_log1p']:.3f}"
            rmsse = "—" if c["rmsse_log1p"] is None else f"{c['rmsse_log1p']:.3f}"
            lines.append(
                f"| {c['method']} | {c['me']:+.2f} | {c['rmse']:.2f} | {c['mae']:.2f} | "
                f"{c['rmse_log1p']:.3f} | {ase} | {rmsse} |"
            )
        lines.append("")

    out_path.write_text("\n".join(lines), encoding="utf-8")


def run_pipeline(main_scale_km: float = 1.0, sample_n_density: int = 500, seed: int = 42) -> dict[str, object]:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    t0 = time.time()
    df = load_data()
    grids, audit = build_multi_scale_datasets(df, scales_km=(0.5, 1.0, 2.0), min_cost_samples=3)

    g1000 = grids[main_scale_km].copy()
    has_metro = all(c in g1000.columns for c in COV_COLS)
    LOGGER.info("主尺度 %.0fm: total=%d, cost稳定观测=%d, metro协变量=%s",
                main_scale_km * 1000, len(g1000), int(g1000["is_cost_sampled"].sum()), has_metro)

    # ==================================================================================
    # 主线 A：餐饮人均消费（1000m 真实稀疏观测 -> 预测全市 3,111 格网 + 概率与不确定性）
    # ==================================================================================
    sub = g1000[g1000["is_cost_sampled"]].copy()
    xy_c = sub[["x_km", "y_km"]].to_numpy()
    val_c = sub["food_cost_stable"].to_numpy()
    log_c = sub["log_food_cost"].to_numpy()
    cov_c = sub[COV_COLS].to_numpy() if has_metro else None
    all_xy = g1000[["x_km", "y_km"]].to_numpy()
    all_cov = g1000[COV_COLS].to_numpy() if has_metro else None

    _, _, r2_lin_c = drift_fit(xy_c, log_c, "linear")
    _, _, r2_rad_c = drift_fit(xy_c, log_c, "radial", min_radius_km=1.0)
    r2_metro_only = _ols_r2(sub[["ln_d_metro", "metro_gravity"]].to_numpy(), log_c) if has_metro else None
    r2_metro_full = _ols_r2(cov_c, log_c) if has_metro else None

    models_c = fit_models(xy_c, val_c, covariates=cov_c, use_log1p=True, max_lag_km=28.0, lag_width_km=2.0)
    thresholds_c = (float(np.quantile(val_c, 0.75)), float(np.quantile(val_c, 0.90)))
    ind_fits_c = {
        t: fit_variogram(xy_c, (val_c > t).astype(float), max_lag=28.0, lag_width=2.0) for t in thresholds_c
    }

    LOGGER.info("主线 A (餐饮消费): 运行 LOOCV / 5-Fold 随机 / 5-Fold 5km 空间分块交叉验证")
    loo_c = leave_one_out(xy_c, val_c, thresholds_c, models_c, ind_fits_c, covariates=cov_c, use_log1p=True)
    cv_rand_c = cross_validate_random(xy_c, val_c, thresholds_c, covariates=cov_c, folds=5, seed=seed, use_log1p=True)
    cv_blk_c = cross_validate_spatial_block(
        xy_c, val_c, thresholds_c, covariates=cov_c, block_size_km=5.0, folds=5, seed=seed, use_log1p=True
    )

    methods_used = ALL_METHODS if has_metro else tuple(m for m in ALL_METHODS if m not in ("KED-metro", "KED-aniso"))
    cost_surfaces: dict[str, np.ndarray] = {}
    cost_payload: dict[str, np.ndarray] = {
        "x_km": all_xy[:, 0], "y_km": all_xy[:, 1], "is_cost_sampled": g1000["is_cost_sampled"].to_numpy()
    }
    for m in methods_used:
        surf = predict_surface(m, xy_c, val_c, all_xy, models_c, cov_c, all_cov, use_log1p=True)
        cost_surfaces[m] = surf.predicted
        cost_payload[f"cost_{m}"] = surf.predicted
        if surf.log_variance is not None:
            cost_payload[f"cost_log_std_{m}"] = np.sqrt(np.maximum(surf.log_variance, 0.0))

    for t in thresholds_c:
        prob, _, _ = predict_indicator(xy_c, val_c, all_xy, t, ind_fits_c[t])
        cost_payload[f"cost_prob_gt_{t:.1f}"] = prob

    # ==================================================================================
    # 主线 B：商业密度稀疏抽样重建对照（500 样点重建 2,611 未采样格网）+ 多尺度 MAUP 检验
    # ==================================================================================
    xy_d = g1000[["x_km", "y_km"]].to_numpy()
    val_d = g1000["poi_density_km2"].to_numpy()
    log_d = g1000["log_density"].to_numpy()
    cov_d = g1000[COV_COLS].to_numpy() if has_metro else None

    _, _, r2_lin_d = drift_fit(xy_d, log_d, "linear")
    _, _, r2_rad_d = drift_fit(xy_d, log_d, "radial", min_radius_km=1.0)
    r2_metro_d = _ols_r2(cov_d, log_d) if has_metro else None

    rng = np.random.default_rng(seed)
    idx_sample = np.sort(rng.choice(len(g1000), size=min(sample_n_density, len(g1000) - 50), replace=False))
    mask_holdout = np.ones(len(g1000), dtype=bool)
    mask_holdout[idx_sample] = False

    s_xy, h_xy = xy_d[idx_sample], xy_d[mask_holdout]
    s_val, h_val = val_d[idx_sample], val_d[mask_holdout]
    s_cov = cov_d[idx_sample] if has_metro else None
    h_cov = cov_d[mask_holdout] if has_metro else None

    LOGGER.info("主线 B (商业密度抽样重建): train=%d -> holdout=%d", len(s_xy), len(h_xy))
    models_d = fit_models(s_xy, s_val, covariates=s_cov, use_log1p=True, max_lag_km=28.0, lag_width_km=2.0)
    density_holdout_metrics = []
    for m in methods_used:
        res = predict_surface(m, s_xy, s_val, h_xy, models_d, s_cov, h_cov, use_log1p=True)
        met = _compute_continuous_metrics(m, h_val, res.predicted, res.log_mean, res.log_variance)
        density_holdout_metrics.append(asdict(met))
        cost_payload[f"dens_holdout_pred_{m}"] = res.predicted
    cost_payload["dens_holdout_obs"] = h_val
    cost_payload["dens_sample_mask"] = ~mask_holdout

    # MAUP 三尺度餐饮消费与密度变异函数对比（使用快速单遍批量估计，跳过 500m 密度 12k 点全方向以保证秒级）
    maup_summary: dict[str, object] = {}
    for skm, gdf in grids.items():
        tag = f"{int(round(skm * 1000))}m"
        sc = gdf[gdf["is_cost_sampled"]]
        lag_w = max(1.5, skm * 2.0)
        fc_fit = fit_variogram(sc[["x_km", "y_km"]].to_numpy(), sc["log_food_cost"].to_numpy(), max_lag=28.0, lag_width=lag_w)
        item: dict[str, object] = {
            "food_cost_n": int(len(sc)),
            "food_cost_nugget_ratio": round(fc_fit.isotropic.nugget_ratio, 3),
            "food_cost_range_km": round(fc_fit.isotropic.range_km, 2),
            "food_cost_aniso_ratio": round(fc_fit.anisotropy.ratio, 2),
        }
        if len(gdf) <= 3500:
            dxy = gdf[["x_km", "y_km"]].to_numpy()
            dl = gdf["log_density"].to_numpy()
            d_iso = fit_variogram(dxy, dl, max_lag=28.0, lag_width=lag_w)
            _, d_rad_res, r2_r = drift_fit(dxy, dl, "radial", min_radius_km=max(1.0, skm))
            d_rad = fit_variogram(dxy, d_rad_res, max_lag=28.0, lag_width=lag_w)
            item.update({
                "dens_n": int(len(gdf)),
                "dens_radial_r2": round(r2_r, 4),
                "dens_raw_nugget_ratio": round(d_iso.isotropic.nugget_ratio, 3),
                "dens_raw_range_km": round(d_iso.isotropic.range_km, 2),
                "dens_rad_res_range_km": round(d_rad.isotropic.range_km, 2),
            })
        maup_summary[tag] = item

    np.savez_compressed(GEOSTATS_DIR / "interpolation_surfaces_1000m.npz", **cost_payload)
    _write_cv_markdown([loo_c, cv_rand_c, cv_blk_c], density_holdout_metrics, GEOSTATS_DIR / "cross_validation.md")

    summary = {
        "audit": audit,
        "food_cost_drift_r2": {
            "linear": round(r2_lin_c, 4),
            "radial_ln_r": round(r2_rad_c, 4),
            "metro_only": round(r2_metro_only, 4) if r2_metro_only is not None else None,
            "metro_plus_radial": round(r2_metro_full, 4) if r2_metro_full is not None else None,
        },
        "density_drift_r2": {
            "linear": round(r2_lin_d, 4),
            "radial_ln_r": round(r2_rad_d, 4),
            "metro_plus_radial": round(r2_metro_d, 4) if r2_metro_d is not None else None,
        },
        "food_cost_thresholds_yuan": {"p75": round(thresholds_c[0], 2), "p90": round(thresholds_c[1], 2)},
        "variograms_food_cost_1000m": {
            "ordinary_log1p": _variogram_dict(models_c.ordinary),
            "linear_residual": _variogram_dict(models_c.linear),
            "radial_residual": _variogram_dict(models_c.radial),
            "external_metro_residual": _variogram_dict(models_c.external) if models_c.external else None,
        },
        "cv_food_cost": {
            "loocv": metrics_as_dict(loo_c),
            "random_5fold": metrics_as_dict(cv_rand_c),
            "spatial_block_5km": metrics_as_dict(cv_blk_c),
        },
        "density_holdout_500_to_2611": density_holdout_metrics,
        "maup_comparison": maup_summary,
        "elapsed_sec": round(time.time() - t0, 1),
    }
    (GEOSTATS_DIR / "analysis_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    LOGGER.info("Step 2 建模完成！耗时 %.1fs -> %s", summary["elapsed_sec"], GEOSTATS_DIR)
    return summary


def main() -> int:
    run_pipeline()
    return 0


if __name__ == "__main__":
    sys.exit(main())
