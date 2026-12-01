"""Step 6: 地统计学克里金空间插值 (Kriging Spatial Interpolation)

基于 POI 连续商业属性（如人均消费 cost、商户评分 rating）或网格化商业活力指标
（如格网对数商业密度 log_density、Shannon 商业业态多样性指数 shannon_diversity），
自动拟合实验变差函数（球状 Spherical / 指数 Exponential / 高斯 Gaussian），
通过 K 折交叉验证遴选最优理论变差函数模型，并执行普通克里金 (Ordinary Kriging)
与泛克里金 (Universal Kriging) 空间插值，输出连续空间预测场与克里金估计方差场。

输出:
  - data/processed/kriging_summary.json (变差函数参数、块基比、交叉验证精度与分类统计)
  - data/processed/kriging_grid.csv (插值预测值与克里金方差/标准误网格数据)
  - data/processed/kriging_map.html (Folium 交互式克里金预测场与不确定性专题图)
"""

from __future__ import annotations

import json
import time
from typing import Literal

import numpy as np
import pandas as pd
from pyproj import Transformer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold

from .utils import CATEGORIES, GRID_STEP, OUT_DIR, make_grid

VariogramModel = Literal["spherical", "exponential", "gaussian", "linear"]
CANDIDATE_MODELS: tuple[VariogramModel, ...] = ("spherical", "exponential", "gaussian")


def build_regionalized_variables(
    df: pd.DataFrame,
    target_col: str | None = None,
    grid_step: float = GRID_STEP,
) -> tuple[pd.DataFrame, str, str]:
    """构建满足地统计学二阶平稳假定的区域化变量 (Regionalized Variable)。

    支持两种模式:
      1. 连续属性模式: 当指定 target_col (如 'cost', 'rating') 且数据中存在有效正值时，
         提取空间点位 (或同位置均值聚合) 的连续商业属性作为区域化变量 Z(x)。
      2. 网格活力模式 (默认): 将离散 POI 聚合至空间格网，提取:
         - log_density: 对数商业密度 ln(POI_count + 1)，消除幂律偏态以符合高斯平稳场假定
         - shannon_diversity: Shannon 商业业态多样性指数 H' = -sum(p_i * ln(p_i))
         - raw_count: 原始格网 POI 数量

    Args:
        df: 原始或已网格化的 POI DataFrame
        target_col: 目标连续属性列名；若为 None 或列不存在，则自动使用网格活力指标
        grid_step: 空间网格步长（经纬度）

    Returns:
        tuple: (samples_df, active_var_name, mode_description)
               samples_df 至少包含 ['lon', 'lat', active_var_name]
    """
    if target_col and target_col in df.columns:
        sub = df.dropna(subset=["lon", "lat", target_col]).copy()
        sub[target_col] = pd.to_numeric(sub[target_col], errors="coerce")
        sub = sub[sub[target_col] > 0]
        if len(sub) >= 15:
            # 合并完全重合的坐标点，避免克里金矩阵奇异
            grouped = (
                sub.groupby(["lon", "lat"], as_index=False)[target_col]
                .mean()
            )
            return grouped, target_col, f"point_attribute:{target_col}"

    # 确保已完成网格化
    if "gx" not in df.columns or "gy" not in df.columns:
        df = make_grid(df, step=grid_step)

    # 统计每个格网的总 POI 数与各类别分布
    grid_counts = (
        df.groupby(["gx", "gy", "gx_lon", "gy_lat", "cat"])
        .size()
        .unstack(fill_value=0)
    )
    total_counts = grid_counts.sum(axis=1)

    # 计算对数商业密度 Z1 = ln(count + 1)
    log_density = np.log1p(total_counts.to_numpy(dtype=float))

    # 计算 Shannon 业态多样性指数 Z2 = -sum(p_i * ln(p_i))
    probs = grid_counts.div(total_counts, axis=0).to_numpy(dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        log_probs = np.where(probs > 0, np.log(probs), 0.0)
    shannon = -np.sum(probs * log_probs, axis=1)

    grid_df = grid_counts.reset_index()[["gx", "gy", "gx_lon", "gy_lat"]].copy()
    grid_df = grid_df.rename(columns={"gx_lon": "lon", "gy_lat": "lat"})
    grid_df["raw_count"] = total_counts.to_numpy(dtype=int)
    grid_df["log_density"] = log_density
    grid_df["shannon_diversity"] = shannon

    # 附加各大类的格网对数密度
    for code in CATEGORIES:
        if code in grid_counts.columns:
            grid_df[f"log_cat_{code}"] = np.log1p(grid_counts[code].to_numpy(dtype=float))

    active_col = target_col if (target_col in grid_df.columns) else "log_density"
    return grid_df, active_col, f"grid_vitality:{active_col}"


def _deduplicate_and_subsample(
    coords: np.ndarray,
    values: np.ndarray,
    max_samples: int = 1200,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """去除重复坐标并控制在克里金矩阵最佳求解规模内。"""
    # 按厘米级精度去重，防止协方差矩阵奇异
    rounded = np.round(coords, 2)
    _, unique_idx = np.unique(rounded, axis=0, return_index=True)
    unique_idx = np.sort(unique_idx)
    coords = coords[unique_idx]
    values = values[unique_idx]

    if len(coords) > max_samples:
        rng = np.random.default_rng(seed)
        choice = rng.choice(len(coords), size=max_samples, replace=False)
        choice = np.sort(choice)
        coords = coords[choice]
        values = values[choice]

    return coords, values


def extract_variogram_params(ok_model, model_name: str) -> dict:
    """从拟合好的 PyKrige 模型中提取地统计学理论变差函数参数。

    地统计指标说明:
      - Nugget (块金值 C0): 微观随机变异与测量误差
      - Partial Sill (偏基台值 C): 结构性空间自相关引起的变异
      - Sill (基台值 C0 + C): 系统总空间变异
      - Range (变程 a, 单位: 米): 空间自相关作用的最大有效距离
      - Nugget-to-Sill Ratio (块基比 C0 / (C0 + C)):
          < 0.25 → 强空间自相关（受宏观商业中心结构主导）
          0.25 ~ 0.75 → 中等空间自相关
          > 0.75 → 弱空间自相关（受随机微观因素主导）
    """
    params = np.asarray(ok_model.variogram_model_parameters, dtype=float)
    if model_name in ("spherical", "exponential", "gaussian"):
        partial_sill = float(params[0])
        vario_range = float(params[1])
        nugget = float(params[2])
        sill = partial_sill + nugget
    elif model_name == "linear":
        slope = float(params[0])
        nugget = float(params[1])
        vario_range = float(np.max(ok_model.lags)) if len(ok_model.lags) else 0.0
        partial_sill = slope * vario_range
        sill = partial_sill + nugget
    else:
        partial_sill = float(params[0]) if len(params) > 0 else 0.0
        vario_range = float(params[1]) if len(params) > 1 else 0.0
        nugget = float(params[-1]) if len(params) > 2 else 0.0
        sill = partial_sill + nugget

    nugget_ratio = nugget / sill if sill > 1e-12 else np.nan
    if np.isnan(nugget_ratio):
        corr_class = "unknown"
    elif nugget_ratio < 0.25:
        corr_class = "strong (强空间自相关)"
    elif nugget_ratio <= 0.75:
        corr_class = "moderate (中等空间自相关)"
    else:
        corr_class = "weak (弱空间自相关)"

    fitted_semivar = ok_model.variogram_function(params, ok_model.lags)

    return {
        "model": model_name,
        "nugget": round(nugget, 6),
        "partial_sill": round(partial_sill, 6),
        "sill": round(sill, 6),
        "range_m": round(vario_range, 2),
        "nugget_sill_ratio": round(float(nugget_ratio), 4) if not np.isnan(nugget_ratio) else None,
        "spatial_correlation_strength": corr_class,
        "lags_m": [round(float(v), 2) for v in ok_model.lags],
        "experimental_semivariance": [round(float(v), 6) for v in ok_model.semivariance],
        "fitted_semivariance": [round(float(v), 6) for v in fitted_semivar],
    }


def evaluate_variogram_cv(
    coords: np.ndarray,
    values: np.ndarray,
    variogram_model: VariogramModel = "spherical",
    nlags: int = 15,
    n_splits: int = 5,
    max_cv_samples: int = 300,
) -> dict:
    """使用 K 折交叉验证评估特定变差函数模型的克里金插值精度。

    评估指标:
      - RMSE: 均方根误差 (越小越好)
      - MAE: 平均绝对误差 (越小越好)
      - R2: 决定系数 (越接近 1 越好)
      - ME: 平均误差 (无偏性检验，越接近 0 越好)
      - MSDR: 标准化均方误差 Mean([(z - z_hat)^2 / sigma_k^2])，理想值 ≈ 1.0
    """
    from pykrige.ok import OrdinaryKriging

    if len(coords) > max_cv_samples:
        rng = np.random.default_rng(42)
        idx = np.sort(rng.choice(len(coords), size=max_cv_samples, replace=False))
        coords = coords[idx]
        values = values[idx]

    n = len(coords)
    actual_splits = min(n_splits, max(2, n // 5))
    kf = KFold(n_splits=actual_splits, shuffle=True, random_state=42)

    y_true_all: list[float] = []
    y_pred_all: list[float] = []
    y_var_all: list[float] = []

    for train_idx, test_idx in kf.split(coords):
        x_tr, y_tr = coords[train_idx, 0], coords[train_idx, 1]
        z_tr = values[train_idx]
        x_te, y_te = coords[test_idx, 0], coords[test_idx, 1]
        z_te = values[test_idx]

        ok = OrdinaryKriging(
            x_tr,
            y_tr,
            z_tr,
            variogram_model=variogram_model,
            nlags=nlags,
            weight=True,
            verbose=False,
            enable_plotting=False,
        )
        z_hat, ss_hat = ok.execute("points", x_te, y_te)
        y_true_all.extend(np.asarray(z_te, dtype=float).tolist())
        y_pred_all.extend(np.asarray(z_hat, dtype=float).tolist())
        y_var_all.extend(np.asarray(ss_hat, dtype=float).tolist())

    y_true_arr = np.asarray(y_true_all, dtype=float)
    y_pred_arr = np.asarray(y_pred_all, dtype=float)
    y_var_arr = np.maximum(np.asarray(y_var_all, dtype=float), 1e-9)

    rmse = float(np.sqrt(mean_squared_error(y_true_arr, y_pred_arr)))
    mae = float(mean_absolute_error(y_true_arr, y_pred_arr))
    r2 = float(r2_score(y_true_arr, y_pred_arr)) if len(y_true_arr) > 2 else 0.0
    me = float(np.mean(y_pred_arr - y_true_arr))
    msdr = float(np.mean(((y_true_arr - y_pred_arr) ** 2) / y_var_arr))

    return {
        "variogram_model": variogram_model,
        "cv_folds": actual_splits,
        "rmse": round(rmse, 5),
        "mae": round(mae, 5),
        "r2": round(r2, 5),
        "mean_error": round(me, 6),
        "msdr": round(msdr, 4),
    }


def compute_kriging(
    coords: np.ndarray,
    values: np.ndarray,
    grid_res: int = 80,
    variogram_model: VariogramModel | Literal["auto"] = "auto",
    method: Literal["ordinary", "universal"] = "ordinary",
    nlags: int = 15,
    max_samples: int = 500,
    run_cv: bool = True,
) -> dict:
    """执行克里金空间插值并返回变差函数分析、交叉验证结果与预测网格。

    Args:
        coords: (n, 2) 投影坐标数组（单位: 米，EPSG:32650）
        values: (n,) 区域化变量观测值数组
        grid_res: 输出插值网格分辨率 (grid_res x grid_res)
        variogram_model: 变差函数模型 ('spherical', 'exponential', 'gaussian' 或 'auto')
        method: 克里金方法 ('ordinary'=普通克里金, 'universal'=泛克里金带区域线性趋势)
        nlags: 变差函数实验滞后距分组数
        max_samples: 最大参与矩阵求逆的样本点数
        run_cv: 是否执行 K 折交叉验证

    Returns:
        dict: 包含 variogram, cv_results, best_model, grid_x, grid_y, z_pred, z_var, stats
    """
    from pykrige.ok import OrdinaryKriging
    from pykrige.uk import UniversalKriging

    coords_clean, values_clean = _deduplicate_and_subsample(
        coords, values, max_samples=max_samples
    )
    n = len(coords_clean)
    if n < 10:
        return {"n_points": n, "error": "有效样本点不足 10 个，无法拟合变差函数"}

    # 若值完全恒定，无法拟合变差函数
    if float(np.std(values_clean)) < 1e-12:
        return {"n_points": n, "error": "观测值方差为 0，无法执行克里金插值"}

    x = coords_clean[:, 0]
    y = coords_clean[:, 1]

    # 1. K 折交叉验证对比各理论变差函数模型
    cv_benchmarks: dict[str, dict] = {}
    if run_cv or variogram_model == "auto":
        models_to_test = CANDIDATE_MODELS if variogram_model == "auto" else (variogram_model,)
        for m in models_to_test:
            try:
                cv_benchmarks[m] = evaluate_variogram_cv(
                    coords_clean, values_clean, variogram_model=m, nlags=nlags
                )
            except Exception as exc:
                cv_benchmarks[m] = {"variogram_model": m, "error": str(exc), "rmse": float("inf")}

        valid_models = [m for m, r in cv_benchmarks.items() if np.isfinite(r.get("rmse", np.inf))]
        best_model: VariogramModel = (
            min(valid_models, key=lambda m: cv_benchmarks[m]["rmse"])  # type: ignore[assignment]
            if valid_models
            else "spherical"
        )
    else:
        best_model = variogram_model

    # 2. 用全量有效样本拟合最优普通克里金以提取标准理论变差函数参数
    ok = OrdinaryKriging(
        x,
        y,
        values_clean,
        variogram_model=best_model,
        nlags=nlags,
        weight=True,
        verbose=False,
        enable_plotting=False,
    )
    vario_info = extract_variogram_params(ok, best_model)

    # 3. 构建预测网格
    grid_x = np.linspace(float(x.min()), float(x.max()), grid_res)
    grid_y = np.linspace(float(y.min()), float(y.max()), grid_res)

    if method == "universal":
        # 对坐标做中心化归一化以改善泛克里金漂移项矩阵条件数（不改变相对距离与线性趋势空间）
        x0, y0 = float(x.mean()), float(y.mean())
        uk = UniversalKriging(
            x - x0,
            y - y0,
            values_clean,
            variogram_model=best_model,
            drift_terms=["regional_linear"],
            nlags=nlags,
            weight=True,
            verbose=False,
            enable_plotting=False,
        )
        z_grid, ss_grid = uk.execute("grid", grid_x - x0, grid_y - y0)
    else:
        z_grid, ss_grid = ok.execute("grid", grid_x, grid_y)

    z_arr = np.asarray(z_grid, dtype=float)
    ss_arr = np.maximum(np.asarray(ss_grid, dtype=float), 0.0)

    return {
        "n_points": n,
        "method": method,
        "best_model": best_model,
        "variogram": vario_info,
        "cross_validation": cv_benchmarks,
        "best_cv": cv_benchmarks.get(best_model, {}),
        "grid_x": grid_x,
        "grid_y": grid_y,
        "z_pred": z_arr,
        "z_var": ss_arr,
        "prediction_stats": {
            "grid_shape": [int(z_arr.shape[0]), int(z_arr.shape[1])],
            "pred_min": round(float(np.nanmin(z_arr)), 5),
            "pred_max": round(float(np.nanmax(z_arr)), 5),
            "pred_mean": round(float(np.nanmean(z_arr)), 5),
            "pred_std": round(float(np.nanstd(z_arr)), 5),
            "var_min": round(float(np.nanmin(ss_arr)), 6),
            "var_max": round(float(np.nanmax(ss_arr)), 6),
            "var_mean": round(float(np.nanmean(ss_arr)), 6),
        },
    }


def _export_kriging_map(
    grid_df: pd.DataFrame,
    samples_df: pd.DataFrame,
    var_name: str,
    vario_info: dict,
    best_cv: dict,
    out_html,
) -> None:
    """生成 Folium 交互式克里金预测场与不确定性专题地图。"""
    import folium
    from folium.plugins import HeatMap

    center_lat = float(grid_df["lat"].mean())
    center_lon = float(grid_df["lon"].mean())

    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=11,
        tiles="OpenStreetMap",
        control_scale=True,
    )

    # 1. 克里金预测值热力图层
    z_min = float(grid_df["z_pred"].min())
    z_max = float(grid_df["z_pred"].max())
    z_span = max(z_max - z_min, 1e-9)
    pred_points = [
        [float(r.lat), float(r.lon), float((r.z_pred - z_min) / z_span)]
        for r in grid_df.itertuples()
    ]
    fg_pred = folium.FeatureGroup(name=f"克里金预测场 ({var_name})", show=True)
    HeatMap(
        pred_points,
        min_opacity=0.35,
        radius=16,
        blur=14,
        max_zoom=13,
    ).add_to(fg_pred)
    fg_pred.add_to(m)

    # 2. 克里金估计标准误 (Uncertainty) 图层
    s_min = float(grid_df["kriging_std"].min())
    s_max = float(grid_df["kriging_std"].max())
    s_span = max(s_max - s_min, 1e-9)
    std_points = [
        [float(r.lat), float(r.lon), float((r.kriging_std - s_min) / s_span)]
        for r in grid_df.itertuples()
    ]
    fg_std = folium.FeatureGroup(name="克里金估计标准误 (不确定性分布)", show=False)
    HeatMap(
        std_points,
        min_opacity=0.30,
        radius=16,
        blur=14,
        max_zoom=13,
        gradient={0.2: "#2b83ba", 0.5: "#ffffbf", 0.8: "#fdae61", 1.0: "#d7191c"},
    ).add_to(fg_std)
    fg_std.add_to(m)

    # 3. 采样控制点图层（抽样展示前 300 个高值代表格网/点）
    fg_pts = folium.FeatureGroup(name="空间采样控制点 (Top 300)", show=False)
    top_samples = samples_df.nlargest(min(300, len(samples_df)), var_name)
    for r in top_samples.itertuples():
        val = getattr(r, var_name)
        folium.CircleMarker(
            location=[float(r.lat), float(r.lon)],
            radius=3.5,
            color="#e31a1c",
            fill=True,
            fill_opacity=0.7,
            popup=f"{var_name}: {val:.3f} (lon={r.lon:.4f}, lat={r.lat:.4f})",
        ).add_to(fg_pts)
    fg_pts.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)

    # 4. 浮动地统计学信息面板
    ratio_val = vario_info.get("nugget_sill_ratio")
    ratio_str = f"{ratio_val * 100:.1f}%" if ratio_val is not None else "N/A"
    panel_html = f"""
    <div style="position: fixed; bottom: 25px; left: 25px; z-index: 9999;
                background: rgba(255, 255, 255, 0.94); padding: 12px 16px;
                border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.18);
                font-family: 'Microsoft YaHei', sans-serif; font-size: 12.5px;
                line-height: 1.6; border-left: 4px solid #2b83ba;">
        <b>地统计学克里金插值诊断面板</b><br>
        • 区域化变量: <code>{var_name}</code><br>
        • 最优变差函数: <b>{vario_info.get('model')}</b><br>
        • 块金值 (Nugget C₀): {vario_info.get('nugget')}<br>
        • 基台值 (Sill C₀+C): {vario_info.get('sill')}<br>
        • 变程 (Range a): <b>{vario_info.get('range_m'):.0f} m</b><br>
        • 块基比 C₀/(C₀+C): <b>{ratio_str}</b> ({vario_info.get('spatial_correlation_strength')})<br>
        • 5-Fold CV: RMSE={best_cv.get('rmse', 'N/A')} | R²={best_cv.get('r2', 'N/A')} | MSDR={best_cv.get('msdr', 'N/A')}
    </div>
    """
    m.get_root().html.add_child(folium.Element(panel_html))
    m.save(str(out_html))


def step6_kriging(
    df: pd.DataFrame,
    target_col: str | None = None,
    grid_res: int = 80,
) -> dict:
    """执行 Step 6: 地统计学克里金空间插值全流程。"""
    print("[Step 6] 地统计学克里金空间插值 (Ordinary & Universal Kriging)")
    t0 = time.time()

    # 1. 构建区域化变量
    samples_df, active_var, mode_desc = build_regionalized_variables(df, target_col=target_col)
    print(f"  [变量模式] {mode_desc} (有效空间观测单元={len(samples_df)})")

    # 2. 坐标投影: WGS84 -> UTM Zone 50N (米制坐标，保证变差函数变程具有真实物理距离意义)
    fwd_transformer = Transformer.from_crs("EPSG:4326", "EPSG:32650", always_xy=True)
    inv_transformer = Transformer.from_crs("EPSG:32650", "EPSG:4326", always_xy=True)

    x_m, y_m = fwd_transformer.transform(
        samples_df["lon"].to_numpy(dtype=float),
        samples_df["lat"].to_numpy(dtype=float),
    )
    coords_m = np.column_stack([x_m, y_m])
    z_vals = samples_df[active_var].to_numpy(dtype=float)

    # 3. 主变量普通克里金插值 (含自动变差函数遴选与 5 折交叉验证)
    res_ok = compute_kriging(
        coords_m,
        z_vals,
        grid_res=grid_res,
        variogram_model="auto",
        method="ordinary",
    )
    if "error" in res_ok:
        print(f"  [ERROR] 克里金插值中止: {res_ok['error']}")
        return res_ok

    vario = res_ok["variogram"]
    best_cv = res_ok["best_cv"]
    print(
        f"  [变差函数] 最优模型={res_ok['best_model']}  "
        f"Nugget={vario['nugget']:.4f}  Sill={vario['sill']:.4f}  "
        f"Range={vario['range_m']:.0f}m  "
        f"块基比={vario['nugget_sill_ratio'] if vario['nugget_sill_ratio'] is not None else float('nan'):.4f} "
        f"({vario['spatial_correlation_strength']})"
    )
    print(
        f"  [交叉验证] RMSE={best_cv['rmse']:.4f}  MAE={best_cv['mae']:.4f}  "
        f"R²={best_cv['r2']:.4f}  ME={best_cv['mean_error']:.5f}  MSDR={best_cv['msdr']:.4f}"
    )

    # 4. 泛克里金 (Universal Kriging) 对比实验 (考虑城市中心-外围宏观线性趋势项)
    uk_summary = {}
    try:
        res_uk = compute_kriging(
            coords_m,
            z_vals,
            grid_res=min(grid_res, 25),
            variogram_model=res_ok["best_model"],
            method="universal",
            max_samples=180,
            run_cv=False,
        )
        if "prediction_stats" in res_uk:
            uk_summary = res_uk["prediction_stats"]
            print(
                f"  [泛克里金] 预测均值={uk_summary['pred_mean']:.4f}  "
                f"平均方差={uk_summary['var_mean']:.5f}"
            )
    except Exception as exc:
        uk_summary = {"error": str(exc)}

    # 5. 若处于网格活力模式，同时对 Shannon 商业业态多样性指数拟合变差函数并插值
    diversity_summary = {}
    z_div_grid = None
    if "shannon_diversity" in samples_df.columns and active_var != "shannon_diversity":
        div_vals = samples_df["shannon_diversity"].to_numpy(dtype=float)
        if float(np.std(div_vals)) > 1e-9:
            res_div = compute_kriging(
                coords_m,
                div_vals,
                grid_res=grid_res,
                variogram_model="auto",
                method="ordinary",
                max_samples=400,
            )
            if "variogram" in res_div:
                z_div_grid = res_div["z_pred"]
                diversity_summary = {
                    "best_model": res_div["best_model"],
                    "variogram": res_div["variogram"],
                    "best_cv": res_div["best_cv"],
                    "prediction_stats": res_div["prediction_stats"],
                }
                dv = res_div["variogram"]
                print(
                    f"  [业态多样性] 模型={res_div['best_model']}  "
                    f"Range={dv['range_m']:.0f}m  "
                    f"块基比={dv['nugget_sill_ratio'] if dv['nugget_sill_ratio'] is not None else float('nan'):.4f}  "
                    f"CV_R²={res_div['best_cv']['r2']:.4f}"
                )

    # 6. 各商业大类的空间变差函数特征对比 (变程与块基比)
    results_cat = {}
    for code, name in CATEGORIES.items():
        col_name = f"log_cat_{code}"
        if col_name not in samples_df.columns:
            continue
        sub_df = samples_df[samples_df[col_name] > 0]
        if len(sub_df) < 20:
            print(f"  [SKIP] {name}: 有效非零格网仅 {len(sub_df)} 个")
            continue
        sx, sy = fwd_transformer.transform(
            sub_df["lon"].to_numpy(dtype=float),
            sub_df["lat"].to_numpy(dtype=float),
        )
        sub_coords = np.column_stack([sx, sy])
        sub_vals = sub_df[col_name].to_numpy(dtype=float)
        if float(np.std(sub_vals)) < 1e-9:
            continue
        r_cat = compute_kriging(
            sub_coords,
            sub_vals,
            grid_res=30,
            variogram_model=res_ok["best_model"],
            method="ordinary",
            max_samples=300,
            run_cv=True,
        )
        if "variogram" in r_cat:
            v_cat = r_cat["variogram"]
            cv_cat = r_cat["best_cv"]
            results_cat[code] = {
                "category_name": name,
                "n_active_grids": r_cat["n_points"],
                "best_model": r_cat["best_model"],
                "nugget": v_cat["nugget"],
                "sill": v_cat["sill"],
                "range_m": v_cat["range_m"],
                "nugget_sill_ratio": v_cat["nugget_sill_ratio"],
                "spatial_correlation_strength": v_cat["spatial_correlation_strength"],
                "cv_rmse": cv_cat.get("rmse"),
                "cv_r2": cv_cat.get("r2"),
            }
            print(
                f"  [{name}] 模型={r_cat['best_model']}  "
                f"变程={v_cat['range_m']:.0f}m  "
                f"块基比={v_cat['nugget_sill_ratio'] if v_cat['nugget_sill_ratio'] is not None else float('nan'):.4f}  "
                f"RMSE={cv_cat.get('rmse', float('nan')):.4f}"
            )

    # 7. 保存克里金预测网格 CSV (反投影回经纬度坐标)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    gx_mesh, gy_mesh = np.meshgrid(res_ok["grid_x"], res_ok["grid_y"])
    lon_mesh, lat_mesh = inv_transformer.transform(gx_mesh.ravel(), gy_mesh.ravel())

    grid_records = {
        "lon": np.round(lon_mesh, 6),
        "lat": np.round(lat_mesh, 6),
        "x_m": np.round(gx_mesh.ravel(), 2),
        "y_m": np.round(gy_mesh.ravel(), 2),
        "z_pred": np.round(res_ok["z_pred"].ravel(), 5),
        "kriging_variance": np.round(res_ok["z_var"].ravel(), 6),
        "kriging_std": np.round(np.sqrt(res_ok["z_var"].ravel()), 5),
    }
    if z_div_grid is not None:
        grid_records["shannon_diversity_pred"] = np.round(z_div_grid.ravel(), 5)

    out_grid_df = pd.DataFrame(grid_records)
    out_csv = OUT_DIR / "kriging_grid.csv"
    out_grid_df.to_csv(out_csv, index=False, encoding="utf-8")

    # 8. 生成交互式克里金专题地图 HTML
    out_html = OUT_DIR / "kriging_map.html"
    try:
        _export_kriging_map(
            out_grid_df,
            samples_df,
            active_var,
            vario,
            best_cv,
            out_html,
        )
    except Exception as exc:
        print(f"  [WARN] 交互式地图生成跳过: {exc}")

    # 9. 保存 JSON 汇总报告
    summary = {
        "mode": mode_desc,
        "target_variable": active_var,
        "n_samples": res_ok["n_points"],
        "ordinary_kriging": {
            "best_model": res_ok["best_model"],
            "variogram": vario,
            "cross_validation": res_ok["cross_validation"],
            "best_cv": best_cv,
            "prediction_stats": res_ok["prediction_stats"],
        },
        "universal_kriging": uk_summary,
        "shannon_diversity_kriging": diversity_summary,
        "by_category": results_cat,
    }
    out_json = OUT_DIR / "kriging_summary.json"
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"  耗时: {time.time() - t0:.1f}s -> "
        f"{out_json.name}, {out_csv.name}, {out_html.name}"
    )
    return summary
