"""methods.py - 空间插值统一调度器：IDW / RBF / SK / OK / UK / KED-radial / KED-metro / KED-aniso / IK。"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import RBFInterpolator

from .kriging import krige, lognormal_back_transform, simple_krige
from .variography import FittedVariogram, drift_fit, fit_variogram


@dataclass(frozen=True)
class SurfacePrediction:
    predicted: np.ndarray
    log_mean: np.ndarray | None = None
    log_variance: np.ndarray | None = None
    standard_error: np.ndarray | None = None


@dataclass(frozen=True)
class ModelSet:
    """各克里金方法的已拟合变异函数集合。"""

    ordinary: FittedVariogram
    linear: FittedVariogram
    radial: FittedVariogram
    external: FittedVariogram | None = None


ALL_METHODS = ("IDW", "RBF", "SK", "OK", "UK", "KED-radial", "KED-metro", "KED-aniso")
KRIGING_METHODS = ("SK", "OK", "UK", "KED-radial", "KED-metro", "KED-aniso")

METHOD_LABELS = {
    "IDW": "反距离权重 IDW",
    "RBF": "径向基函数 RBF（薄板样条）",
    "SK": "简单克里金 SK（已知全局均值）",
    "OK": "普通克里金 OK",
    "UK": "泛克里金 UK（一阶 XY 漂移）",
    "KED-radial": "KED（单中心径向漂移 ln r）",
    "KED-metro": "KED（地铁可达性外生漂移）",
    "KED-aniso": "KED（外生漂移 + 几何各向异性）",
}


def idw_predict(
    coordinates: np.ndarray,
    values: np.ndarray,
    targets: np.ndarray,
    power: float = 2.0,
    chunk_size: int = 1000,
) -> np.ndarray:
    coords = np.asarray(coordinates, dtype=float)
    vals = np.asarray(values, dtype=float)
    tgs = np.asarray(targets, dtype=float)
    preds = []
    for start in range(0, len(tgs), chunk_size):
        chunk = tgs[start : start + chunk_size]
        dist = np.linalg.norm(chunk[:, None, :] - coords[None, :, :], axis=2)
        safe = np.maximum(dist, 1e-10)
        w = safe ** (-power)
        pred = np.sum(w * vals[None, :], axis=1) / np.sum(w, axis=1)
        ei, ej = np.where(dist < 1e-10)
        pred[ei] = vals[ej]
        preds.append(pred)
    return np.concatenate(preds)


def rbf_predict(
    coordinates: np.ndarray,
    values: np.ndarray,
    targets: np.ndarray,
    smoothing: float = 0.01,
    max_neighbors: int | None = 64,
) -> np.ndarray:
    n = len(coordinates)
    nbrs = min(max_neighbors, n) if (max_neighbors is not None and n > 600) else None
    interp = RBFInterpolator(
        coordinates, values, kernel="thin_plate_spline", smoothing=smoothing, neighbors=nbrs
    )
    return interp(targets)


def fit_models(
    coordinates: np.ndarray,
    raw_values: np.ndarray,
    covariates: np.ndarray | None = None,
    use_log1p: bool = True,
    max_lag_km: float = 28.0,
    lag_width_km: float = 2.0,
) -> ModelSet:
    work = np.log1p(np.maximum(raw_values, 0.0)) if use_log1p else np.asarray(raw_values, dtype=float)
    ordinary = fit_variogram(coordinates, work, max_lag=max_lag_km, lag_width=lag_width_km)
    _, lin_res, _ = drift_fit(coordinates, work, "linear")
    _, rad_res, _ = drift_fit(coordinates, work, "radial")

    ext_fit = None
    if covariates is not None:
        cov_arr = np.atleast_2d(np.asarray(covariates, dtype=float))
        if cov_arr.shape[0] != len(coordinates):
            cov_arr = cov_arr.T
        mu = np.mean(cov_arr, axis=0)
        sd = np.maximum(np.std(cov_arr, axis=0), 1e-6)
        des = np.column_stack((np.ones((len(coordinates), 1)), (cov_arr - mu) / sd))
        beta = np.linalg.lstsq(des, work, rcond=None)[0]
        ext_res = work - des @ beta
        ext_fit = fit_variogram(coordinates, ext_res, max_lag=max_lag_km, lag_width=lag_width_km)

    return ModelSet(
        ordinary=ordinary,
        linear=fit_variogram(coordinates, lin_res, max_lag=max_lag_km, lag_width=lag_width_km),
        radial=fit_variogram(coordinates, rad_res, max_lag=max_lag_km, lag_width=lag_width_km),
        external=ext_fit,
    )


def predict_surface(
    method: str,
    coordinates: np.ndarray,
    raw_values: np.ndarray,
    targets: np.ndarray,
    models: ModelSet,
    train_covariates: np.ndarray | None = None,
    target_covariates: np.ndarray | None = None,
    use_log1p: bool = True,
    max_neighbors: int | None = 36,
) -> SurfacePrediction:
    if method == "IDW":
        return SurfacePrediction(idw_predict(coordinates, raw_values, targets))
    if method == "RBF":
        return SurfacePrediction(rbf_predict(coordinates, raw_values, targets))

    work = np.log1p(np.maximum(raw_values, 0.0)) if use_log1p else np.asarray(raw_values, dtype=float)

    if method == "SK":
        res = simple_krige(
            coordinates,
            work,
            targets,
            models.ordinary,
            known_mean=float(np.mean(work)),
            anisotropic=False,
            max_neighbors=max_neighbors,
        )
    elif method == "OK":
        res = krige(coordinates, work, targets, models.ordinary, anisotropic=False, drift="ordinary", max_neighbors=max_neighbors)
    elif method == "UK":
        res = krige(coordinates, work, targets, models.linear, anisotropic=False, drift="linear", max_neighbors=max_neighbors)
    elif method == "KED-radial":
        res = krige(coordinates, work, targets, models.radial, anisotropic=False, drift="radial", max_neighbors=max_neighbors)
    elif method in ("KED-metro", "KED-aniso"):
        if models.external is None or train_covariates is None or target_covariates is None:
            raise ValueError(f"{method} 需要提供外生协变量 train_covariates / target_covariates 及 models.external")
        aniso = method == "KED-aniso"
        res = krige(
            coordinates,
            work,
            targets,
            models.external,
            anisotropic=aniso,
            drift="external",
            train_covariates=train_covariates,
            target_covariates=target_covariates,
            max_neighbors=max_neighbors,
        )
    else:
        raise ValueError(f"未知插值方法: {method}")

    if use_log1p:
        pred, std_err = lognormal_back_transform(res.mean, res.variance)
        return SurfacePrediction(pred, res.mean, res.variance, std_err)
    return SurfacePrediction(res.mean, res.mean, res.variance, np.sqrt(np.maximum(res.variance, 0.0)))


def predict_indicator(
    coordinates: np.ndarray,
    raw_values: np.ndarray,
    targets: np.ndarray,
    threshold: float,
    fitted: FittedVariogram | None = None,
    max_lag_km: float = 28.0,
    lag_width_km: float = 2.0,
    max_neighbors: int | None = 36,
) -> tuple[np.ndarray, np.ndarray, FittedVariogram]:
    """指示克里金：I(x)=1[z > 阈值]，结果裁剪至 [0, 1] 解释为超阈值概率。"""
    indicator = (raw_values > threshold).astype(float)
    model = fitted or fit_variogram(coordinates, indicator, max_lag=max_lag_km, lag_width=lag_width_km)
    res = krige(coordinates, indicator, targets, model, anisotropic=False, drift="ordinary", max_neighbors=max_neighbors)
    return np.clip(res.mean, 0.0, 1.0), res.variance, model
