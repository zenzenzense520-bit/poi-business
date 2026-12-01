"""kriging.py - 移植并增强自 chernobyl-cs137-geostatistics 的克里金求解器。

支持：
- OK（普通克里金）、UK（一阶/二阶泛克里金）、SK（已知均值简单克里金 / 回归克里金）
- KED（外部漂移克里金：支持单中心 ln r、地铁可达性 ln d_metro 及任意外生协变量矩阵）
- 基于 cKDTree 的高效局部邻域克里金（支持数千至上万格网秒级批量求解，且 k>=n 时自动退化为全样本精确解）
- 对数正态克里金无偏反变换（lognormal_back_transform）
"""

from __future__ import annotations

from dataclasses import dataclass
import logging

import numpy as np
from scipy.spatial import cKDTree

from .variography import FittedVariogram, covariance

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class KrigingPrediction:
    mean: np.ndarray
    variance: np.ndarray


def _solve_batch(systems: np.ndarray, rhs: np.ndarray) -> np.ndarray:
    """批量求解形如 (B, M, M) @ x = (B, M, 1)，奇异子块自动回退 lstsq。"""
    try:
        return np.linalg.solve(systems, rhs)[..., 0]
    except np.linalg.LinAlgError:
        out = np.empty((systems.shape[0], systems.shape[1]), dtype=float)
        for i in range(len(systems)):
            try:
                out[i] = np.linalg.solve(systems[i], rhs[i, :, 0])
            except np.linalg.LinAlgError:
                out[i] = np.linalg.lstsq(systems[i], rhs[i, :, 0], rcond=1e-10)[0]
        return out


def _build_design(
    train_coords: np.ndarray,
    target_coords: np.ndarray,
    drift: str = "ordinary",
    train_cov: np.ndarray | None = None,
    target_cov: np.ndarray | None = None,
    min_radius_km: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """统一构造并数值标准化漂移矩阵 (n_train, p) 与 (n_target, p)。"""
    n_tr, n_tg = len(train_coords), len(target_coords)
    tr_ones = np.ones((n_tr, 1), dtype=float)
    tg_ones = np.ones((n_tg, 1), dtype=float)

    if drift == "ordinary":
        return tr_ones, tg_ones

    if drift == "linear":
        mu = np.mean(train_coords, axis=0)
        sd = np.maximum(np.std(train_coords, axis=0), 1e-6)
        return np.column_stack((tr_ones, (train_coords - mu) / sd)), np.column_stack((tg_ones, (target_coords - mu) / sd))

    if drift == "quadratic":
        mu = np.mean(train_coords, axis=0)
        sd = np.maximum(np.std(train_coords, axis=0), 1e-6)
        u0, v0 = ((train_coords - mu) / sd).T
        u1, v1 = ((target_coords - mu) / sd).T
        return (
            np.column_stack((tr_ones, u0, v0, u0 * u0, u0 * v0, v0 * v0)),
            np.column_stack((tg_ones, u1, v1, u1 * u1, u1 * v1, v1 * v1)),
        )

    if drift == "radial":
        r0 = np.log(np.maximum(np.linalg.norm(train_coords, axis=1), min_radius_km))
        r1 = np.log(np.maximum(np.linalg.norm(target_coords, axis=1), min_radius_km))
        mu, sd = float(np.mean(r0)), max(float(np.std(r0)), 1e-6)
        return np.column_stack((tr_ones, (r0 - mu) / sd)), np.column_stack((tg_ones, (r1 - mu) / sd))

    if drift == "external":
        if train_cov is None or target_cov is None:
            raise ValueError("drift='external' 必须同时传入 train_cov 与 target_cov")
        tc0 = np.atleast_2d(np.asarray(train_cov, dtype=float))
        tc1 = np.atleast_2d(np.asarray(target_cov, dtype=float))
        if tc0.shape[0] != n_tr:
            tc0 = tc0.T
        if tc1.shape[0] != n_tg:
            tc1 = tc1.T
        mu = np.mean(tc0, axis=0)
        sd = np.maximum(np.std(tc0, axis=0), 1e-6)
        return np.column_stack((tr_ones, (tc0 - mu) / sd)), np.column_stack((tg_ones, (tc1 - mu) / sd))

    raise ValueError(f"未知漂移类型: {drift}")


def _cov_pair(first: np.ndarray, second: np.ndarray, fitted: FittedVariogram, anisotropic: bool) -> np.ndarray:
    """支持 (..., N, 2) 批量协方差计算或标准 2D 矩阵计算。"""
    if first.ndim == 2 and second.ndim == 2:
        return covariance(first, second, fitted, anisotropic)
    # 批量局部邻域形态: first=(B, K, 2), second=(B, M, 2) -> (B, K, M)
    from .variography import structure

    delta = first[:, :, None, :] - second[:, None, :, :]
    params = fitted.isotropic
    if anisotropic:
        aniso = fitted.anisotropy
        angle = np.deg2rad(aniso.major_azimuth_deg)
        major = delta[..., 0] * np.sin(angle) + delta[..., 1] * np.cos(angle)
        minor = delta[..., 0] * np.cos(angle) - delta[..., 1] * np.sin(angle)
        normed = np.sqrt((major / aniso.major_range_km) ** 2 + (minor / aniso.minor_range_km) ** 2)
        spatial = structure(normed, 1.0, params.model)
    else:
        spatial = structure(np.linalg.norm(delta, axis=3), params.range_km, params.model)
    res = params.partial_sill * (1.0 - spatial)
    res[np.linalg.norm(delta, axis=3) == 0] += params.nugget
    return res


def krige(
    train_coordinates: np.ndarray,
    train_values: np.ndarray,
    target_coordinates: np.ndarray,
    fitted: FittedVariogram,
    anisotropic: bool = True,
    drift: str = "ordinary",
    train_covariates: np.ndarray | None = None,
    target_covariates: np.ndarray | None = None,
    max_neighbors: int | None = 36,
    min_radius_km: float = 1.0,
    chunk_size: int = 500,
) -> KrigingPrediction:
    """OK/UK/KED 统一克里金求解：小样本全局求解，大样本自动启用 cKDTree 局部邻域加速。"""
    tr_xy = np.asarray(train_coordinates, dtype=float)
    tr_val = np.asarray(train_values, dtype=float)
    tg_xy = np.asarray(target_coordinates, dtype=float)
    n = len(tr_xy)
    tr_design, tg_design = _build_design(
        tr_xy, tg_xy, drift=drift, train_cov=train_covariates, target_cov=target_covariates, min_radius_km=min_radius_km
    )
    p = tr_design.shape[1]
    reg = max(fitted.isotropic.sill * 1e-9, 1e-10)

    # 全样本精确解（点数较少或显式关闭局部搜索时）
    if max_neighbors is None or n <= max_neighbors:
        system = np.zeros((n + p, n + p), dtype=float)
        system[:n, :n] = covariance(tr_xy, tr_xy, fitted, anisotropic) + np.eye(n) * reg
        system[:n, n:] = tr_design
        system[n:, :n] = tr_design.T
        means, variances = [], []
        for start in range(0, len(tg_xy), chunk_size):
            end = start + chunk_size
            t_sub = tg_xy[start:end]
            td_sub = tg_design[start:end]
            cov = covariance(tr_xy, t_sub, fitted, anisotropic)
            right = np.vstack((cov, td_sub.T))
            try:
                sol = np.linalg.solve(system, right)
            except np.linalg.LinAlgError:
                sol = np.linalg.lstsq(system, right, rcond=1e-10)[0]
            w = sol[:n]
            mu_lag = sol[n:]
            means.append(w.T @ tr_val)
            var = fitted.isotropic.sill - np.sum(w * cov, axis=0) - np.sum(mu_lag * td_sub.T, axis=0)
            variances.append(var)
        return KrigingPrediction(np.concatenate(means), np.maximum(np.concatenate(variances), 0.0))

    # 大样本 cKDTree 局部邻域求解 O(M * k^3)
    k = min(max_neighbors, n)
    tree = cKDTree(tr_xy)
    means_all = np.empty(len(tg_xy), dtype=float)
    vars_all = np.empty(len(tg_xy), dtype=float)
    eye_k = np.eye(k) * reg

    for start in range(0, len(tg_xy), chunk_size):
        end = min(start + chunk_size, len(tg_xy))
        t_sub = tg_xy[start:end]
        td_sub = tg_design[start:end]
        b = len(t_sub)
        _, idx = tree.query(t_sub, k=k)
        nbr_xy = tr_xy[idx]          # (B, K, 2)
        nbr_val = tr_val[idx]        # (B, K)
        nbr_des = tr_design[idx]     # (B, K, P)

        c_kk = _cov_pair(nbr_xy, nbr_xy, fitted, anisotropic) + eye_k[None, :, :]
        c_k0 = _cov_pair(nbr_xy, t_sub[:, None, :], fitted, anisotropic)[:, :, 0]  # (B, K)

        sys_b = np.zeros((b, k + p, k + p), dtype=float)
        sys_b[:, :k, :k] = c_kk
        sys_b[:, :k, k:] = nbr_des
        sys_b[:, k:, :k] = np.swapaxes(nbr_des, 1, 2)

        rhs_b = np.zeros((b, k + p, 1), dtype=float)
        rhs_b[:, :k, 0] = c_k0
        rhs_b[:, k:, 0] = td_sub

        sol_b = _solve_batch(sys_b, rhs_b)
        w_b = sol_b[:, :k]
        mu_b = sol_b[:, k:]
        means_all[start:end] = np.sum(w_b * nbr_val, axis=1)
        vars_all[start:end] = fitted.isotropic.sill - np.sum(w_b * c_k0, axis=1) - np.sum(mu_b * td_sub, axis=1)

    return KrigingPrediction(means_all, np.maximum(vars_all, 0.0))


def simple_krige(
    train_coordinates: np.ndarray,
    train_residuals: np.ndarray,
    target_coordinates: np.ndarray,
    fitted: FittedVariogram,
    known_mean: float = 0.0,
    anisotropic: bool = False,
    max_neighbors: int | None = 36,
    chunk_size: int = 500,
) -> KrigingPrediction:
    """简单克里金（SK）：已知平稳均值（默认对残差=0），无拉格朗日无偏约束。"""
    tr_xy = np.asarray(train_coordinates, dtype=float)
    tr_res = np.asarray(train_residuals, dtype=float) - known_mean
    tg_xy = np.asarray(target_coordinates, dtype=float)
    n = len(tr_xy)
    reg = max(fitted.isotropic.sill * 1e-9, 1e-10)

    if max_neighbors is None or n <= max_neighbors:
        system = covariance(tr_xy, tr_xy, fitted, anisotropic) + np.eye(n) * reg
        means, variances = [], []
        for start in range(0, len(tg_xy), chunk_size):
            t_sub = tg_xy[start : start + chunk_size]
            cov = covariance(tr_xy, t_sub, fitted, anisotropic)
            try:
                w = np.linalg.solve(system, cov)
            except np.linalg.LinAlgError:
                w = np.linalg.lstsq(system, cov, rcond=1e-10)[0]
            means.append(known_mean + w.T @ tr_res)
            variances.append(fitted.isotropic.sill - np.sum(w * cov, axis=0))
        return KrigingPrediction(np.concatenate(means), np.maximum(np.concatenate(variances), 0.0))

    k = min(max_neighbors, n)
    tree = cKDTree(tr_xy)
    means_all = np.empty(len(tg_xy), dtype=float)
    vars_all = np.empty(len(tg_xy), dtype=float)
    eye_k = np.eye(k) * reg

    for start in range(0, len(tg_xy), chunk_size):
        end = min(start + chunk_size, len(tg_xy))
        t_sub = tg_xy[start:end]
        _, idx = tree.query(t_sub, k=k)
        nbr_xy = tr_xy[idx]
        nbr_res = tr_res[idx]
        c_kk = _cov_pair(nbr_xy, nbr_xy, fitted, anisotropic) + eye_k[None, :, :]
        c_k0 = _cov_pair(nbr_xy, t_sub[:, None, :], fitted, anisotropic)[:, :, 0]
        w_b = _solve_batch(c_kk, c_k0[:, :, None])
        means_all[start:end] = known_mean + np.sum(w_b * nbr_res, axis=1)
        vars_all[start:end] = fitted.isotropic.sill - np.sum(w_b * c_k0, axis=1)

    return KrigingPrediction(means_all, np.maximum(vars_all, 0.0))


def lognormal_back_transform(mean: np.ndarray, variance: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """对 log1p 尺度克里金结果做对数正态无偏反变换，恢复原始尺度均值与标准差。"""
    safe_var = np.maximum(variance, 0.0)
    log_mean = np.clip(mean + 0.5 * safe_var, -30.0, 30.0)
    prediction = np.expm1(log_mean)
    second_moment = np.exp(np.clip(2.0 * mean + safe_var, -30.0, 30.0))
    standard_deviation = np.sqrt(np.maximum(np.expm1(safe_var) * second_moment, 0.0))
    return prediction, standard_deviation
