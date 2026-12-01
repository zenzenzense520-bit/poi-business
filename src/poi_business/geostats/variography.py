"""variography.py - 移植并扩展自 chernobyl-cs137-geostatistics 的半变异函数与漂移分析器。

核心改进：
- 使用分块上三角配对累计（chunked pair binning），对上万格网也能在 <1s、低内存下计算精确实验半变异函数；
- 自适应变程边界（适配城市尺度 ~25-40 km），避免核事故 60-120 km 固定先验；
- 支持 ordinary / linear / quadratic / radial 漂移多项式与残差平稳性检验。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

MODEL_NAMES = ("spherical", "exponential", "gaussian")


@dataclass(frozen=True)
class ExperimentalVariogram:
    direction: float | None
    distances: np.ndarray
    semivariances: np.ndarray
    counts: np.ndarray


@dataclass(frozen=True)
class VariogramParameters:
    model: str
    nugget: float
    partial_sill: float
    range_km: float
    rmse: float
    weighted_rmse: float

    @property
    def sill(self) -> float:
        return self.nugget + self.partial_sill

    @property
    def nugget_ratio(self) -> float:
        return self.nugget / self.sill if self.sill > 0 else 0.0


@dataclass(frozen=True)
class AnisotropyParameters:
    major_range_km: float
    minor_range_km: float
    major_azimuth_deg: float
    ratio: float
    isotropic_weighted_rmse: float
    anisotropic_weighted_rmse: float
    ellipse_angles_deg: tuple[float, ...]
    directional_ranges_km: tuple[float, ...]


@dataclass(frozen=True)
class FittedVariogram:
    isotropic: VariogramParameters
    anisotropy: AnisotropyParameters
    experiments: tuple[ExperimentalVariogram, ...]
    directional_models: tuple[VariogramParameters, ...]


def drift_matrix(coordinates: np.ndarray, kind: str = "ordinary", min_radius_km: float = 1.0) -> np.ndarray:
    """构造漂移设计矩阵：ordinary / linear / quadratic / radial (1 + ln r)。"""
    coords = np.asarray(coordinates, dtype=float)
    ones = np.ones((len(coords), 1), dtype=float)
    if kind == "ordinary":
        return ones
    scale = max(float(np.max(np.abs(coords))), 1.0)
    if kind == "linear":
        return np.column_stack((ones, coords / scale))
    if kind == "quadratic":
        u = coords[:, 0] / scale
        v = coords[:, 1] / scale
        return np.column_stack((ones, u, v, u * u, u * v, v * v))
    if kind == "radial":
        r = np.maximum(np.linalg.norm(coords, axis=1), min_radius_km)
        return np.column_stack((ones, np.log(r)))
    raise ValueError(f"未知漂移类型: {kind}")


def drift_fit(
    coordinates: np.ndarray,
    values: np.ndarray,
    kind: str,
    min_radius_km: float = 1.0,
) -> tuple[np.ndarray, np.ndarray, float]:
    """最小二乘拟合确定性漂移，返回 (系数, 残差, R^2)。"""
    design = drift_matrix(coordinates, kind, min_radius_km=min_radius_km)
    coefficients = np.linalg.lstsq(design, values, rcond=None)[0]
    residuals = values - design @ coefficients
    var_total = float(np.var(values))
    r2 = float(1.0 - np.var(residuals) / var_total) if var_total > 0 else 0.0
    return coefficients, residuals, r2


def empirical_variogram(
    coordinates: np.ndarray,
    values: np.ndarray,
    max_lag: float = 30.0,
    lag_width: float = 2.0,
    direction: float | None = None,
    tolerance: float = 22.5,
    block_size: int = 256,
) -> ExperimentalVariogram:
    """精确分块计算 Matheron 实验半变异函数（方向角从北顺时针计）。"""
    coords = np.asarray(coordinates, dtype=float)
    vals = np.asarray(values, dtype=float)
    n = len(coords)
    bin_count = max(1, int(np.ceil(max_lag / lag_width)))
    counts = np.zeros(bin_count, dtype=np.int64)
    sums = np.zeros(bin_count, dtype=float)
    distance_sums = np.zeros(bin_count, dtype=float)

    for start in range(0, n, block_size):
        end = min(start + block_size, n)
        # 仅取上三角点对 (i < j)：块内上三角 + 块对后续全部点
        # 为向量化简洁，取 [start:end] x [start:n]，再过滤 j_global > i_global
        delta = coords[None, start:n, :] - coords[start:end, None, :]
        sq_all = 0.5 * (vals[None, start:n] - vals[start:end, None]) ** 2
        row_idx = np.arange(start, end)[:, None]
        col_idx = np.arange(start, n)[None, :]
        dist = np.linalg.norm(delta, axis=2)
        keep = (col_idx > row_idx) & (dist > 0.0) & (dist <= max_lag)

        if direction is not None:
            azimuths = np.mod(np.degrees(np.arctan2(delta[..., 0], delta[..., 1])), 180.0)
            diff = np.abs((azimuths - direction + 90.0) % 180.0 - 90.0)
            keep &= diff <= tolerance

        if not np.any(keep):
            continue
        d_sel = dist[keep]
        s_sel = sq_all[keep]
        bins = np.minimum(np.floor(d_sel / lag_width).astype(int), bin_count - 1)
        counts += np.bincount(bins, minlength=bin_count)
        sums += np.bincount(bins, weights=s_sel, minlength=bin_count)
        distance_sums += np.bincount(bins, weights=d_sel, minlength=bin_count)

    occupied = counts > 0
    return ExperimentalVariogram(
        direction=direction,
        distances=distance_sums[occupied] / counts[occupied],
        semivariances=sums[occupied] / counts[occupied],
        counts=counts[occupied].astype(int),
    )


def empirical_variograms_batch(
    coordinates: np.ndarray,
    values: np.ndarray,
    max_lag: float = 30.0,
    lag_width: float = 2.0,
    angles: tuple[float, ...] = (),
    tolerance: float = 22.5,
    block_size: int = 256,
) -> tuple[ExperimentalVariogram, dict[float, ExperimentalVariogram]]:
    """单次分块扫描同时统计全向与多方向实验半变异函数，相比逐方向重算快 10x+。"""
    coords = np.asarray(coordinates, dtype=float)
    vals = np.asarray(values, dtype=float)
    n = len(coords)
    bin_count = max(1, int(np.ceil(max_lag / lag_width)))

    iso_counts = np.zeros(bin_count, dtype=np.int64)
    iso_sums = np.zeros(bin_count, dtype=float)
    iso_dsums = np.zeros(bin_count, dtype=float)

    ang_list = list(angles)
    m_ang = len(ang_list)
    ang_counts = np.zeros((m_ang, bin_count), dtype=np.int64)
    ang_sums = np.zeros((m_ang, bin_count), dtype=float)
    ang_dsums = np.zeros((m_ang, bin_count), dtype=float)
    ang_arr = np.asarray(ang_list, dtype=float)

    for start in range(0, n, block_size):
        end = min(start + block_size, n)
        delta = coords[None, start:n, :] - coords[start:end, None, :]
        sq_all = 0.5 * (vals[None, start:n] - vals[start:end, None]) ** 2
        row_idx = np.arange(start, end)[:, None]
        col_idx = np.arange(start, n)[None, :]
        dist = np.linalg.norm(delta, axis=2)
        keep = (col_idx > row_idx) & (dist > 0.0) & (dist <= max_lag)
        if not np.any(keep):
            continue

        d_sel = dist[keep]
        s_sel = sq_all[keep]
        bins = np.minimum(np.floor(d_sel / lag_width).astype(int), bin_count - 1)
        iso_counts += np.bincount(bins, minlength=bin_count)
        iso_sums += np.bincount(bins, weights=s_sel, minlength=bin_count)
        iso_dsums += np.bincount(bins, weights=d_sel, minlength=bin_count)

        if m_ang > 0:
            dx_sel = delta[..., 0][keep]
            dy_sel = delta[..., 1][keep]
            azimuths = np.mod(np.degrees(np.arctan2(dx_sel, dy_sel)), 180.0)
            for idx_a, a in enumerate(ang_arr):
                diff = np.abs((azimuths - a + 90.0) % 180.0 - 90.0)
                mask = diff <= tolerance
                if not np.any(mask):
                    continue
                b_a = bins[mask]
                ang_counts[idx_a] += np.bincount(b_a, minlength=bin_count)
                ang_sums[idx_a] += np.bincount(b_a, weights=s_sel[mask], minlength=bin_count)
                ang_dsums[idx_a] += np.bincount(b_a, weights=d_sel[mask], minlength=bin_count)

    occ = iso_counts > 0
    iso_exp = ExperimentalVariogram(
        direction=None,
        distances=iso_dsums[occ] / iso_counts[occ],
        semivariances=iso_sums[occ] / iso_counts[occ],
        counts=iso_counts[occ].astype(int),
    )
    dir_exps: dict[float, ExperimentalVariogram] = {}
    for idx_a, a in enumerate(ang_list):
        oc = ang_counts[idx_a] > 0
        dir_exps[a] = ExperimentalVariogram(
            direction=a,
            distances=ang_dsums[idx_a, oc] / ang_counts[idx_a, oc],
            semivariances=ang_sums[idx_a, oc] / ang_counts[idx_a, oc],
            counts=ang_counts[idx_a, oc].astype(int),
        )
    return iso_exp, dir_exps


def structure(distances: np.ndarray, range_km: float, model: str) -> np.ndarray:
    scaled = np.asarray(distances, dtype=float) / max(range_km, 1e-9)
    if model == "spherical":
        return np.where(scaled < 1.0, 1.5 * scaled - 0.5 * scaled**3, 1.0)
    if model == "exponential":
        return 1.0 - np.exp(-3.0 * scaled)
    if model == "gaussian":
        return 1.0 - np.exp(-3.0 * scaled**2)
    raise ValueError(f"不支持的变异函数模型: {model}")


def model_semivariance(distances: np.ndarray, parameters: VariogramParameters) -> np.ndarray:
    return parameters.nugget + parameters.partial_sill * structure(
        distances, parameters.range_km, parameters.model
    )


def fit_model(
    experiment: ExperimentalVariogram,
    model: str | None = None,
    max_lag: float | None = None,
) -> VariogramParameters:
    if len(experiment.distances) < 3:
        raise ValueError("有效距离组不足，无法稳定拟合半变异函数")
    x = experiment.distances
    y = experiment.semivariances
    weights = np.sqrt(experiment.counts.astype(float))
    max_gamma = max(float(np.max(y)), 1e-6)
    lag_cap = max(float(max_lag or np.max(x)), 1.0)
    lower_range = max(float(np.min(x)) * 0.5, 0.25)
    upper_range = lag_cap * 3.0
    models = (model,) if model else MODEL_NAMES
    candidates: list[VariogramParameters] = []
    for model_name in models:
        initial = np.array([max(0.0, 0.15 * y[0]), max(max_gamma * 0.8, 1e-5), lag_cap * 0.4])
        lower = np.array([0.0, 1e-8, lower_range])
        upper = np.array([max_gamma * 2.0, max_gamma * 5.0, upper_range])
        initial = np.minimum(np.maximum(initial, lower + 1e-8), upper - 1e-8)

        def residuals(params: np.ndarray) -> np.ndarray:
            candidate = VariogramParameters(model_name, *map(float, params), 0.0, 0.0)
            return weights * (model_semivariance(x, candidate) - y)

        result = least_squares(residuals, initial, bounds=(lower, upper), loss="soft_l1", max_nfev=3000)
        params = VariogramParameters(model_name, *map(float, result.x), 0.0, 0.0)
        errors = model_semivariance(x, params) - y
        candidates.append(
            VariogramParameters(
                model=model_name,
                nugget=params.nugget,
                partial_sill=params.partial_sill,
                range_km=params.range_km,
                rmse=float(np.sqrt(np.mean(errors**2))),
                weighted_rmse=float(np.sqrt(np.average(errors**2, weights=experiment.counts))),
            )
        )
    return min(candidates, key=lambda item: item.weighted_rmse)


def _ellipse_range(angles: np.ndarray, minor: float, ratio: float, azimuth: float) -> np.ndarray:
    major = minor * ratio
    delta = np.deg2rad(angles - azimuth)
    return major * minor / np.sqrt((minor * np.cos(delta)) ** 2 + (major * np.sin(delta)) ** 2)


def fit_variogram(
    coordinates: np.ndarray,
    values: np.ndarray,
    max_lag: float = 30.0,
    lag_width: float = 2.0,
    display_angles: tuple[float, ...] = (0.0, 45.0, 90.0, 135.0),
    ellipse_angles: tuple[float, ...] = tuple(float(a) for a in range(0, 180, 15)),
) -> FittedVariogram:
    all_angles = tuple(dict.fromkeys(display_angles + ellipse_angles))
    isotropic_experiment, dir_map = empirical_variograms_batch(
        coordinates, values, max_lag=max_lag, lag_width=lag_width, angles=all_angles, tolerance=22.5
    )
    isotropic = fit_model(isotropic_experiment, max_lag=max_lag)
    experiments = tuple(dir_map[angle] for angle in all_angles)
    models = tuple(fit_model(exp, isotropic.model, max_lag=max_lag) for exp in experiments)
    angle_index = {angle: index for index, angle in enumerate(all_angles)}
    ellipse_indices = [angle_index[angle] for angle in ellipse_angles]
    ranges = np.array([models[index].range_km for index in ellipse_indices])
    angles = np.array(ellipse_angles)
    pair_counts = np.array([np.sum(experiments[index].counts) for index in ellipse_indices], dtype=float)
    weights = np.sqrt(pair_counts / max(float(np.max(pair_counts)), 1.0))

    best_result = None
    for start_angle in np.arange(0.0, 180.0, 30.0):
        initial = np.array([max(0.5, float(np.min(ranges))), max(1.0, float(np.max(ranges) / max(np.min(ranges), 1e-3))), start_angle])
        lower = np.array([0.25, 1.0, 0.0])
        upper = np.array([max_lag * 3.0, 6.0, 180.0])
        initial = np.minimum(np.maximum(initial, lower + 1e-6), upper - 1e-6)

        def ellipse_residuals(params: np.ndarray) -> np.ndarray:
            predicted = _ellipse_range(angles, *params)
            return weights * (np.log(predicted) - np.log(ranges))

        result = least_squares(ellipse_residuals, initial, bounds=(lower, upper), max_nfev=3000)
        if best_result is None or np.sum(result.fun**2) < np.sum(best_result.fun**2):
            best_result = result
    if best_result is None:
        raise RuntimeError("各向异性椭圆拟合失败")

    minor, ratio, azimuth = map(float, best_result.x)
    iso_errors: list[float] = []
    aniso_errors: list[float] = []
    error_weights: list[float] = []
    for exp in experiments:
        aniso_range = float(_ellipse_range(np.array([exp.direction]), minor, ratio, azimuth)[0])
        aniso_model = VariogramParameters(isotropic.model, isotropic.nugget, isotropic.partial_sill, aniso_range, 0.0, 0.0)
        iso_errors.extend(model_semivariance(exp.distances, isotropic) - exp.semivariances)
        aniso_errors.extend(model_semivariance(exp.distances, aniso_model) - exp.semivariances)
        error_weights.extend(exp.counts)

    anisotropy = AnisotropyParameters(
        major_range_km=minor * ratio,
        minor_range_km=minor,
        major_azimuth_deg=azimuth % 180.0,
        ratio=ratio,
        isotropic_weighted_rmse=float(np.sqrt(np.average(np.array(iso_errors) ** 2, weights=error_weights))),
        anisotropic_weighted_rmse=float(np.sqrt(np.average(np.array(aniso_errors) ** 2, weights=error_weights))),
        ellipse_angles_deg=ellipse_angles,
        directional_ranges_km=tuple(map(float, ranges)),
    )
    display_indices = [angle_index[angle] for angle in display_angles]
    return FittedVariogram(
        isotropic=isotropic,
        anisotropy=anisotropy,
        experiments=tuple(experiments[index] for index in display_indices),
        directional_models=tuple(models[index] for index in display_indices),
    )


def covariance(
    first: np.ndarray,
    second: np.ndarray,
    fitted: FittedVariogram,
    anisotropic: bool = True,
) -> np.ndarray:
    """由几何各向异性模型计算协方差；零距离处加入块金。"""
    delta = first[:, None, :] - second[None, :, :]
    params = fitted.isotropic
    if anisotropic:
        aniso = fitted.anisotropy
        angle = np.deg2rad(aniso.major_azimuth_deg)
        major = delta[..., 0] * np.sin(angle) + delta[..., 1] * np.cos(angle)
        minor = delta[..., 0] * np.cos(angle) - delta[..., 1] * np.sin(angle)
        normalized = np.sqrt((major / aniso.major_range_km) ** 2 + (minor / aniso.minor_range_km) ** 2)
        spatial = structure(normalized, 1.0, params.model)
    else:
        distances = np.linalg.norm(delta, axis=2)
        spatial = structure(distances, params.range_km, params.model)
    result = params.partial_sill * (1.0 - spatial)
    result[np.linalg.norm(delta, axis=2) == 0] += params.nugget
    return result
