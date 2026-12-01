"""地统计学扩展包：基于 EPSG:32650 区域化变量构建与多尺度半变异函数分析。"""

from __future__ import annotations

from .regionalized import (
    TIANANMEN_WGS84,
    build_multi_scale_datasets,
    build_scale_grid,
    project_to_local_km,
)
from .variography import (
    AnisotropyParameters,
    ExperimentalVariogram,
    FittedVariogram,
    VariogramParameters,
    covariance,
    drift_fit,
    drift_matrix,
    empirical_variogram,
    fit_variogram,
)

__all__ = [
    "TIANANMEN_WGS84",
    "AnisotropyParameters",
    "ExperimentalVariogram",
    "FittedVariogram",
    "VariogramParameters",
    "build_multi_scale_datasets",
    "build_scale_grid",
    "covariance",
    "drift_fit",
    "drift_matrix",
    "empirical_variogram",
    "fit_variogram",
    "project_to_local_km",
]
