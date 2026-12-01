"""validation.py - 多方案交叉验证：LOOCV、随机 5-Fold CV 与 5 km Spatial Block CV。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import logging

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold, KFold

from .kriging import _build_design, _cov_pair, _solve_batch, lognormal_back_transform
from .methods import ALL_METHODS, KRIGING_METHODS, ModelSet, fit_models, predict_indicator, predict_surface
from .variography import FittedVariogram, fit_variogram

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ContinuousMetrics:
    method: str
    me: float
    rmse: float
    mae: float
    rmse_log1p: float
    ase_log1p: float | None
    rmsse_log1p: float | None


@dataclass(frozen=True)
class IndicatorMetrics:
    threshold: float
    brier_score: float
    roc_auc: float
    prevalence: float


@dataclass(frozen=True)
class ValidationResults:
    scheme: str
    continuous: tuple[ContinuousMetrics, ...]
    indicator: tuple[IndicatorMetrics, ...]
    observed: np.ndarray
    predictions: dict[str, np.ndarray]


def _compute_continuous_metrics(
    method: str,
    observed: np.ndarray,
    predicted: np.ndarray,
    log_mean: np.ndarray | None,
    log_variance: np.ndarray | None,
) -> ContinuousMetrics:
    errors = predicted - observed
    log_errors = np.log1p(np.maximum(predicted, 0.0)) - np.log1p(np.maximum(observed, 0.0))
    ase = None
    rmsse = None
    if log_mean is not None and log_variance is not None:
        pos_var = np.maximum(log_variance, 1e-12)
        ase = float(np.sqrt(np.mean(pos_var)))
        std_sq = (np.log1p(np.maximum(observed, 0.0)) - log_mean) ** 2 / pos_var
        rmsse = float(np.sqrt(np.mean(std_sq)))
        log_errors = log_mean - np.log1p(np.maximum(observed, 0.0))
    return ContinuousMetrics(
        method=method,
        me=float(np.mean(errors)),
        rmse=float(np.sqrt(np.mean(errors**2))),
        mae=float(np.mean(np.abs(errors))),
        rmse_log1p=float(np.sqrt(np.mean(log_errors**2))),
        ase_log1p=ase,
        rmsse_log1p=rmsse,
    )


def _summarize(
    scheme: str,
    observed: np.ndarray,
    thresholds: tuple[float, ...],
    methods: tuple[str, ...],
    predictions: dict[str, np.ndarray],
    log_means: dict[str, np.ndarray],
    log_variances: dict[str, np.ndarray],
    prob_predictions: dict[float, np.ndarray],
) -> ValidationResults:
    for m in methods:
        if not np.all(np.isfinite(predictions[m])):
            raise RuntimeError(f"{scheme} 中 {m} 出现非有限预测")
    cont = tuple(
        _compute_continuous_metrics(
            m,
            observed,
            predictions[m],
            log_means[m] if m in KRIGING_METHODS else None,
            log_variances[m] if m in KRIGING_METHODS else None,
        )
        for m in methods
    )
    ind = []
    for t in thresholds:
        obs_ind = (observed > t).astype(int)
        prob = prob_predictions[t]
        auc = float(roc_auc_score(obs_ind, prob)) if len(np.unique(obs_ind)) > 1 else 0.5
        ind.append(
            IndicatorMetrics(
                threshold=float(t),
                brier_score=float(np.mean((prob - obs_ind) ** 2)),
                roc_auc=auc,
                prevalence=float(np.mean(obs_ind)),
            )
        )
    return ValidationResults(scheme, cont, tuple(ind), observed, predictions)


def _run_kfold_cv(
    scheme: str,
    splitter_iter: list[tuple[np.ndarray, np.ndarray]],
    coordinates: np.ndarray,
    raw_values: np.ndarray,
    thresholds: tuple[float, ...],
    covariates: np.ndarray | None = None,
    use_log1p: bool = True,
    max_lag_km: float = 28.0,
    lag_width_km: float = 2.0,
    max_neighbors: int | None = 36,
) -> ValidationResults:
    methods = ALL_METHODS if covariates is not None else tuple(m for m in ALL_METHODS if m not in ("KED-metro", "KED-aniso"))
    n = len(raw_values)
    predictions = {m: np.full(n, np.nan) for m in methods}
    log_means = {m: np.full(n, np.nan) for m in methods}
    log_variances = {m: np.full(n, np.nan) for m in methods}
    prob_preds = {t: np.full(n, np.nan) for t in thresholds}

    for fold_idx, (tr, te) in enumerate(splitter_iter, start=1):
        LOGGER.info("%s fold %d/%d (train=%d, test=%d)", scheme, fold_idx, len(splitter_iter), len(tr), len(te))
        tr_xy, te_xy = coordinates[tr], coordinates[te]
        tr_val = raw_values[tr]
        tr_cov = covariates[tr] if covariates is not None else None
        te_cov = covariates[te] if covariates is not None else None

        models = fit_models(
            tr_xy,
            tr_val,
            covariates=tr_cov,
            use_log1p=use_log1p,
            max_lag_km=max_lag_km,
            lag_width_km=lag_width_km,
        )
        for m in methods:
            res = predict_surface(
                m,
                tr_xy,
                tr_val,
                te_xy,
                models,
                train_covariates=tr_cov,
                target_covariates=te_cov,
                use_log1p=use_log1p,
                max_neighbors=max_neighbors,
            )
            predictions[m][te] = res.predicted
            if res.log_mean is not None:
                log_means[m][te] = res.log_mean
                log_variances[m][te] = res.log_variance
        for t in thresholds:
            prob, _, _ = predict_indicator(
                tr_xy, tr_val, te_xy, t, None, max_lag_km=max_lag_km, lag_width_km=lag_width_km, max_neighbors=max_neighbors
            )
            prob_preds[t][te] = prob

    return _summarize(scheme, raw_values, thresholds, methods, predictions, log_means, log_variances, prob_preds)


def cross_validate_random(
    coordinates: np.ndarray,
    raw_values: np.ndarray,
    thresholds: tuple[float, ...],
    covariates: np.ndarray | None = None,
    folds: int = 5,
    seed: int = 42,
    use_log1p: bool = True,
    max_lag_km: float = 28.0,
    lag_width_km: float = 2.0,
    max_neighbors: int | None = 36,
) -> ValidationResults:
    splitter = KFold(n_splits=folds, shuffle=True, random_state=seed)
    splits = list(splitter.split(coordinates))
    return _run_kfold_cv(
        "5-fold-random", splits, coordinates, raw_values, thresholds, covariates, use_log1p, max_lag_km, lag_width_km, max_neighbors
    )


def cross_validate_spatial_block(
    coordinates: np.ndarray,
    raw_values: np.ndarray,
    thresholds: tuple[float, ...],
    covariates: np.ndarray | None = None,
    block_size_km: float = 5.0,
    folds: int = 5,
    seed: int = 42,
    use_log1p: bool = True,
    max_lag_km: float = 28.0,
    lag_width_km: float = 2.0,
    max_neighbors: int | None = 36,
) -> ValidationResults:
    """空间分块交叉验证：按 block_size_km 划分空间大块并整块留出，消除近邻插值泄露。"""
    bx = np.floor(coordinates[:, 0] / block_size_km).astype(int)
    by = np.floor(coordinates[:, 1] / block_size_km).astype(int)
    block_ids = bx * 10000 + by
    uniq = np.unique(block_ids)
    rng = np.random.default_rng(seed)
    shuffled = rng.permutation(uniq)
    block_to_fold = {int(b): int(i % folds) for i, b in enumerate(shuffled)}
    groups = np.array([block_to_fold[int(b)] for b in block_ids])
    gkf = GroupKFold(n_splits=min(folds, len(np.unique(groups))))
    splits = list(gkf.split(coordinates, raw_values, groups=groups))
    return _run_kfold_cv(
        f"5-fold-block-{block_size_km:g}km",
        splits,
        coordinates,
        raw_values,
        thresholds,
        covariates,
        use_log1p,
        max_lag_km,
        lag_width_km,
        max_neighbors,
    )


def _local_loocv_krige(
    coordinates: np.ndarray,
    values: np.ndarray,
    fitted: FittedVariogram,
    anisotropic: bool = False,
    drift: str = "ordinary",
    covariates: np.ndarray | None = None,
    known_mean: float | None = None,
    max_neighbors: int = 36,
    chunk_size: int = 500,
) -> tuple[np.ndarray, np.ndarray]:
    """局部邻域留一法（基于 cKDTree 取除自身外最近的 k 个点批量求解）。"""
    n = len(coordinates)
    k = min(max_neighbors, n - 1)
    tree = cKDTree(coordinates)
    _, idx_all = tree.query(coordinates, k=k + 1)
    # idx_all[:, 0] 通常是自身；用 mask 保险排除 i
    nbr_indices = np.empty((n, k), dtype=int)
    for i in range(n):
        row = [j for j in idx_all[i] if j != i]
        nbr_indices[i] = row[:k]

    tr_design, _ = _build_design(coordinates, coordinates, drift=drift, train_cov=covariates, target_cov=covariates)
    p = tr_design.shape[1]
    reg = max(fitted.isotropic.sill * 1e-9, 1e-10)
    eye_k = np.eye(k) * reg

    means = np.empty(n, dtype=float)
    variances = np.empty(n, dtype=float)

    for start in range(0, n, chunk_size):
        end = min(start + chunk_size, n)
        b = end - start
        nbr_idx = nbr_indices[start:end]
        nbr_xy = coordinates[nbr_idx]
        nbr_val = values[nbr_idx]
        t_xy = coordinates[start:end]

        c_kk = _cov_pair(nbr_xy, nbr_xy, fitted, anisotropic) + eye_k[None, :, :]
        c_k0 = _cov_pair(nbr_xy, t_xy[:, None, :], fitted, anisotropic)[:, :, 0]

        if known_mean is not None:
            w_b = _solve_batch(c_kk, c_k0[:, :, None])
            means[start:end] = known_mean + np.sum(w_b * (nbr_val - known_mean), axis=1)
            variances[start:end] = fitted.isotropic.sill - np.sum(w_b * c_k0, axis=1)
        else:
            nbr_des = tr_design[nbr_idx]
            t_des = tr_design[start:end]
            sys_b = np.zeros((b, k + p, k + p), dtype=float)
            sys_b[:, :k, :k] = c_kk
            sys_b[:, :k, k:] = nbr_des
            sys_b[:, k:, :k] = np.swapaxes(nbr_des, 1, 2)
            rhs_b = np.zeros((b, k + p, 1), dtype=float)
            rhs_b[:, :k, 0] = c_k0
            rhs_b[:, k:, 0] = t_des
            sol_b = _solve_batch(sys_b, rhs_b)
            w_b = sol_b[:, :k]
            mu_b = sol_b[:, k:]
            means[start:end] = np.sum(w_b * nbr_val, axis=1)
            variances[start:end] = fitted.isotropic.sill - np.sum(w_b * c_k0, axis=1) - np.sum(mu_b * t_des, axis=1)

    return means, np.maximum(variances, 0.0)


def leave_one_out(
    coordinates: np.ndarray,
    raw_values: np.ndarray,
    thresholds: tuple[float, ...],
    models: ModelSet,
    indicator_models: dict[float, FittedVariogram],
    covariates: np.ndarray | None = None,
    use_log1p: bool = True,
    max_neighbors: int = 36,
) -> ValidationResults:
    """留一法交叉验证（模型固定，cKDTree 局部邻域向量化加速）。"""
    xy = np.asarray(coordinates, dtype=float)
    z = np.asarray(raw_values, dtype=float)
    work = np.log1p(np.maximum(z, 0.0)) if use_log1p else z
    n = len(z)
    methods = ALL_METHODS if covariates is not None else tuple(m for m in ALL_METHODS if m not in ("KED-metro", "KED-aniso"))
    predictions = {m: np.full(n, np.nan) for m in methods}
    log_means = {m: np.full(n, np.nan) for m in methods}
    log_variances = {m: np.full(n, np.nan) for m in methods}

    # 1. IDW LOOCV（分块避开 N^2 内存）
    idw_preds = np.empty(n, dtype=float)
    for s in range(0, n, 256):
        e = min(s + 256, n)
        d = np.linalg.norm(xy[s:e, None, :] - xy[None, :, :], axis=2)
        for ii in range(e - s):
            d[ii, s + ii] = np.inf
        w = np.maximum(d, 1e-10) ** (-2.0)
        idw_preds[s:e] = (w @ z) / np.sum(w, axis=1)
    predictions["IDW"] = idw_preds

    # 2. RBF LOOCV（大样本使用局部近邻 RBF 提速并防止奇异）
    tree = cKDTree(xy)
    k_rbf = min(48, n - 1)
    _, rbf_idx = tree.query(xy, k=k_rbf + 1)
    rbf_preds = np.empty(n, dtype=float)
    for i in range(n):
        nbrs = [j for j in rbf_idx[i] if j != i][:k_rbf]
        interp = RBFInterpolator(xy[nbrs], z[nbrs], kernel="thin_plate_spline", smoothing=0.01)
        rbf_preds[i] = interp(xy[i : i + 1])[0]
    predictions["RBF"] = rbf_preds

    # 3. 克里金家族 LOOCV
    specs = {
        "SK": (models.ordinary, False, "ordinary", None, float(np.mean(work))),
        "OK": (models.ordinary, False, "ordinary", None, None),
        "UK": (models.linear, False, "linear", None, None),
        "KED-radial": (models.radial, False, "radial", None, None),
    }
    if covariates is not None and models.external is not None:
        specs["KED-metro"] = (models.external, False, "external", covariates, None)
        specs["KED-aniso"] = (models.external, True, "external", covariates, None)

    for m, (fitted, aniso, drift, cov_arr, kmean) in specs.items():
        m_loo, v_loo = _local_loocv_krige(xy, work, fitted, aniso, drift, cov_arr, kmean, max_neighbors=max_neighbors)
        if use_log1p:
            pred, _ = lognormal_back_transform(m_loo, v_loo)
        else:
            pred = m_loo
        predictions[m] = pred
        log_means[m] = m_loo
        log_variances[m] = v_loo

    # 4. 指示克里金 LOOCV
    prob_preds = {}
    for t in thresholds:
        ind = (z > t).astype(float)
        m_loo, _ = _local_loocv_krige(xy, ind, indicator_models[t], False, "ordinary", None, None, max_neighbors=max_neighbors)
        prob_preds[t] = np.clip(m_loo, 0.0, 1.0)

    return _summarize("LOOCV", z, thresholds, methods, predictions, log_means, log_variances, prob_preds)


def metrics_as_dict(results: ValidationResults) -> dict[str, object]:
    return {
        "scheme": results.scheme,
        "continuous": [asdict(item) for item in results.continuous],
        "indicator": [asdict(item) for item in results.indicator],
    }
