"""plotting.py - 地统计学出版级可视化套件（10 幅 PNG + 矢量 PDF）。

用法:
  uv run python -m poi_business.geostats.plotting
输出目录: outputs/geostats/figures/
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.transforms import ScaledTranslation
import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy import stats

from poi_business.roi import ROIS, make_grids

from .methods import fit_models, idw_predict, predict_indicator, predict_surface
from .regionalized import GEOSTATS_DIR, TIANANMEN_WGS84
from .variography import (
    FittedVariogram,
    drift_fit,
    empirical_variogram,
    fit_model,
    fit_variogram,
    model_semivariance,
)

ROOT = Path(__file__).resolve().parents[3]
FIG_DIR = ROOT / "outputs" / "geostats" / "figures"
PROGRESS_JSON = ROOT / "data" / "raw" / "progress.json"

PALETTE = {
    "hero_red": "#B64342",
    "nature_blue": "#0F4D92",
    "blue_sec": "#3775BA",
    "teal": "#0D9488",
    "amber": "#D97706",
    "violet": "#6D28D9",
    "baseline_slate": "#64748B",
    "baseline_light": "#94A3B8",
    "ink": "#0F172A",
}
DIRECTION_NAMES = {
    0.0: "0° (南—北, N–S)",
    45.0: "45° (东北—西南, NE–SW)",
    90.0: "90° (东—西, E–W)",
    135.0: "135° (东南—西北, SE–NW)",
}
PANEL_LETTERS = ("a", "b", "c", "d", "e", "f")


def configure_style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "Arial", "DejaVu Sans"],
        "mathtext.fontset": "stixsans",
        "axes.unicode_minus": False,
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": "#1E293B",
        "axes.linewidth": 0.85,
        "axes.titleweight": "bold",
        "axes.titlesize": 12.0,
        "axes.labelsize": 11.0,
        "font.size": 10.5,
        "xtick.labelsize": 9.8,
        "ytick.labelsize": 9.8,
        "xtick.direction": "in",
        "ytick.direction": "in",
        "xtick.major.size": 4.0,
        "ytick.major.size": 4.0,
        "xtick.minor.visible": True,
        "ytick.minor.visible": True,
        "xtick.top": True,
        "ytick.right": True,
        "legend.fontsize": 9.5,
        "legend.frameon": False,
        "lines.linewidth": 1.8,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.08,
        "savefig.facecolor": "white",
    })


def style_open_axes(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.xaxis.set_ticks_position("bottom")
    ax.yaxis.set_ticks_position("left")


def add_panel_label(ax: plt.Axes, label: str, x: float = 0.0, y: float = 1.0, x_off: float = -6.0, y_off: float = 6.0) -> None:
    offset = ScaledTranslation(x_off / 72.0, y_off / 72.0, ax.figure.dpi_scale_trans)
    fn = getattr(ax, "text2D", ax.text)
    fn(x, y, label, transform=ax.transAxes + offset, fontsize=13.0, fontweight="bold", fontfamily="Arial",
       color=PALETTE["ink"], ha="right" if x_off < 0 else "left", va="bottom", zorder=20)


def save_figure(fig: plt.Figure, path: Path) -> None:
    logging.getLogger("fontTools").setLevel(logging.ERROR)
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor="white")
    try:
        fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight", facecolor="white")
    except Exception:
        pass
    plt.close(fig)


def _to_2d(grid: pd.DataFrame, values: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, tuple[float, float, float, float]]:
    nx = int(grid["gx"].max()) + 1
    ny = int(grid["gy"].max()) + 1
    step = float(grid["step_km"].iloc[0])
    x0 = float(grid["x_km"].min() - 0.5 * step)
    y0 = float(grid["y_km"].min() - 0.5 * step)
    arr = np.full((ny, nx), np.nan, dtype=float)
    arr[grid["gy"].to_numpy(dtype=int), grid["gx"].to_numpy(dtype=int)] = values
    xs = x0 + (np.arange(nx) + 0.5) * step
    ys = y0 + (np.arange(ny) + 0.5) * step
    extent = (x0, x0 + nx * step, y0, y0 + ny * step)
    return arr, xs, ys, extent


def _ceiling_boxes_km() -> list[tuple[float, float, float, float]]:
    if not PROGRESS_JSON.exists():
        return []
    prog = json.loads(PROGRESS_JSON.read_text(encoding="utf-8"))
    hit_gids = {k.split("_")[0] for k, v in prog.items() if isinstance(v, dict) and (v.get("count") or 0) >= 200}
    tr = Transformer.from_crs("EPSG:4326", "EPSG:32650", always_xy=True)
    ox, oy = tr.transform(*TIANANMEN_WGS84)
    boxes = []
    for g in make_grids(ROIS["city"], step=0.05):
        if g.id in hit_gids:
            x0, y0 = tr.transform(g.lon_min, g.lat_min)
            x1, y1 = tr.transform(g.lon_max, g.lat_max)
            boxes.append(((x0 - ox) / 1000.0, (y0 - oy) / 1000.0, (x1 - x0) / 1000.0, (y1 - y0) / 1000.0))
    return boxes


# ---------------------------------------------------------------------------
# Figures 01-10
# ---------------------------------------------------------------------------

def plot_study_area(grid: pd.DataFrame, metro: pd.DataFrame | None, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(15.4, 6.2))
    arr_d, _, _, extent = _to_2d(grid, np.maximum(grid["poi_density_km2"].to_numpy(), 0.5))

    # Panel a: 商业密度 + 地铁网 + 200 条抓取截断区
    ax = axes[0]
    im = ax.imshow(arr_d, origin="lower", extent=extent, cmap="turbo", norm=LogNorm(vmin=1.0, vmax=float(grid["poi_density_km2"].max())))
    if metro is not None and not metro.empty:
        m_in = metro[(metro["x_km"] >= extent[0]) & (metro["x_km"] <= extent[1]) & (metro["y_km"] >= extent[2]) & (metro["y_km"] <= extent[3])]
        ax.scatter(m_in["x_km"], m_in["y_km"], marker="^", s=16, color="#0F172A", edgecolor="white", linewidth=0.3, alpha=0.85, label=f"运营地铁站 (n={len(m_in)})", zorder=4)
    cboxes = _ceiling_boxes_km()
    for idx, (bx, by, bw, bh) in enumerate(cboxes):
        ax.add_patch(mpatches.Rectangle((bx, by), bw, bh, fill=False, edgecolor="#FFFFFF", linewidth=0.75, linestyle="--", alpha=0.80,
                                        label="高德 200 条上限触发格网" if idx == 0 else None, zorder=3))
    ax.scatter([0], [0], marker="*", s=180, color="white", edgecolor="#0F172A", linewidth=0.8, label="天安门原点 (0, 0)", zorder=6)
    ax.plot([13, 23], [-14.5, -14.5], color="white", linewidth=2.6, zorder=7)
    ax.text(18, -13.1, "10 km", color="white", ha="center", fontweight="bold", fontsize=9.2,
            bbox={"facecolor": "#0F172A", "alpha": 0.72, "edgecolor": "none", "pad": 1.6}, zorder=8)
    ax.set(title=f"商业 POI 密度、397 地铁站与 200 条截断分布 (1 km 格网, N={len(grid):,})", xlabel="东向局部坐标 X (km)", ylabel="北向局部坐标 Y (km)", aspect="equal")
    ax.legend(loc="upper left", fontsize=8.8, facecolor="white", framealpha=0.88, frameon=True, edgecolor="#CBD5E1")
    fig.colorbar(im, ax=ax, label="全业态 POI 密度 (个 km$^{-2}$, 对数色标)", shrink=0.84)
    add_panel_label(ax, "a")

    # Panel b: 餐饮人均消费稀疏观测分布
    ax = axes[1]
    occ_bg = np.where(grid["total_count"].to_numpy() > 0, 1.0, np.nan)
    bg_arr, _, _, _ = _to_2d(grid, occ_bg)
    ax.imshow(bg_arr, origin="lower", extent=extent, cmap="Greys", vmin=0, vmax=3, alpha=0.25)
    sub = grid[grid["is_cost_sampled"]]
    sc = ax.scatter(
        sub["x_km"], sub["y_km"], c=sub["food_cost_stable"], cmap="YlOrRd",
        norm=LogNorm(vmin=15, vmax=200), s=15, edgecolor="none", alpha=0.92, zorder=4,
    )
    ax.scatter([0], [0], marker="*", s=180, color="#0F4D92", edgecolor="white", linewidth=0.6, label="天安门原点 (0, 0)", zorder=6)
    ax.set(
        title=f"餐饮人均消费真实稀疏样本 (n={len(sub):,} / {len(grid):,} 格, 浅灰=待插值盲区)",
        xlabel="东向局部坐标 X (km)", ylabel="北向局部坐标 Y (km)", aspect="equal", xlim=extent[:2], ylim=extent[2:],
    )
    ax.grid(alpha=0.18, linestyle=":")
    fig.colorbar(sc, ax=ax, label="餐饮人均消费中位数 (元, 对数色标)", shrink=0.84)
    add_panel_label(ax, "b")

    fig.tight_layout()
    save_figure(fig, path)


def plot_eda_skewness(grid: pd.DataFrame, path: Path) -> None:
    sub = grid[grid["is_cost_sampled"]]
    raw = sub["food_cost_stable"].to_numpy()
    logv = sub["log_food_cost"].to_numpy()
    p75, p90 = float(np.quantile(raw, 0.75)), float(np.quantile(raw, 0.90))

    fig, axes = plt.subplots(2, 2, figsize=(12.4, 8.2))
    ax = axes[0, 0]
    style_open_axes(ax)
    ax.hist(raw, bins=42, color=PALETTE["hero_red"], alpha=0.86, edgecolor="white", linewidth=0.4)
    ax.axvline(p75, color=PALETTE["amber"], linestyle="--", linewidth=1.4, label=f"P75 = {p75:.1f} 元")
    ax.axvline(p90, color=PALETTE["nature_blue"], linestyle="-.", linewidth=1.4, label=f"P90 = {p90:.1f} 元")
    ax.legend(loc="upper right")
    ax.set(title=f"原始餐饮人均消费 (偏度 = {stats.skew(raw, bias=False):.2f}，极右偏)", xlabel="人均消费中位数 (元)", ylabel=f"格网频数 (n = {len(raw):,})")
    add_panel_label(ax, "a")

    ax = axes[0, 1]
    style_open_axes(ax)
    ax.hist(logv, bins=32, color=PALETTE["nature_blue"], alpha=0.86, edgecolor="white", linewidth=0.4)
    ax.axvline(np.mean(logv), color=PALETTE["ink"], linestyle="--", linewidth=1.3, label=f"均值 = {np.mean(logv):.2f}")
    ax.axvline(np.median(logv), color=PALETTE["hero_red"], linestyle="-", linewidth=1.4, label=f"中位数 = {np.median(logv):.2f}")
    ax.legend(loc="upper right")
    ax.set(title=f"变换变量 Y = ln(1+Cost) (偏度降至 {stats.skew(logv, bias=False):.2f})", xlabel="ln(1 + 人均消费)", ylabel=f"格网频数 (n = {len(raw):,})")
    add_panel_label(ax, "b")

    for ax, dat, ttl, lbl, col in (
        (axes[1, 0], raw, "原始餐饮人均消费正态 Q–Q 图", "c", PALETTE["hero_red"]),
        (axes[1, 1], logv, "变换变量 ln(1+Cost) 正态 Q–Q 图", "d", PALETTE["teal"]),
    ):
        th, ord_v = stats.probplot(dat, dist="norm", fit=False)
        ax.scatter(th, ord_v, s=14, alpha=0.65, color=col, edgecolors="none")
        sl, ic = np.polyfit(th, ord_v, 1)
        lx = np.array([np.min(th), np.max(th)])
        ax.plot(lx, sl * lx + ic, color=PALETTE["ink"], linestyle="--", linewidth=1.4, label="理论正态参考线")
        ax.set(title=ttl, xlabel="标准正态分位数", ylabel="样本分位数")
        ax.legend(loc="upper left")
        ax.grid(alpha=0.18, linestyle=":")
        add_panel_label(ax, lbl)

    fig.tight_layout()
    save_figure(fig, path)


def plot_trend_stationarity(grid: pd.DataFrame, path: Path) -> None:
    sub = grid[grid["is_cost_sampled"]]
    xy_c, log_c = sub[["x_km", "y_km"]].to_numpy(), sub["log_food_cost"].to_numpy()
    r_c = sub["r_center_km"].to_numpy()

    xy_d, log_d = grid[["x_km", "y_km"]].to_numpy(), grid["log_density"].to_numpy()
    r_d = grid["r_center_km"].to_numpy()

    fig, axes = plt.subplots(2, 2, figsize=(13.2, 8.8))

    # a: 餐饮消费径向散点
    ax = axes[0, 0]
    ax.scatter(r_c, log_c, s=12, alpha=0.35, color=PALETTE["amber"], edgecolors="none")
    b1, b0 = np.polyfit(np.log(np.maximum(r_c, 1.0)), log_c, 1)
    rx = np.linspace(1.0, float(r_c.max()), 200)
    ax.plot(rx, b0 + b1 * np.log(rx), color=PALETTE["hero_red"], linewidth=2.0, label="对数径向拟合 ($R^2$=0.023)")
    ax.set(title="餐饮消费 vs 离天安门距离：单中心衰减极弱 (多中心镶嵌)", xlabel="离天安门距离 r (km)", ylabel="ln(1 + Cost)")
    ax.legend(loc="upper right")
    ax.grid(alpha=0.18, linestyle=":")
    add_panel_label(ax, "a")

    # b: 商业密度径向散点
    ax = axes[0, 1]
    ax.scatter(r_d, log_d, s=10, alpha=0.25, color=PALETTE["nature_blue"], edgecolors="none")
    d1, d0 = np.polyfit(np.log(np.maximum(r_d, 1.0)), log_d, 1)
    rx2 = np.linspace(1.0, float(r_d.max()), 200)
    ax.plot(rx2, d0 + d1 * np.log(rx2), color=PALETTE["hero_red"], linewidth=2.0, label="单中心 ln r ($R^2$=0.209；含地铁 $R^2$=0.328)")
    ax.set(title="商业 POI 密度 vs 离天安门距离：明确中心衰减规律", xlabel="离天安门距离 r (km)", ylabel="ln(1 + Density)")
    ax.legend(loc="upper right")
    ax.grid(alpha=0.18, linestyle=":")
    add_panel_label(ax, "b")

    # c: 商业密度去趋势前后变异函数对比（恢复二阶平稳！）
    ax = axes[1, 0]
    line = np.linspace(0, 28.0, 250)
    _, lin_res_d, _ = drift_fit(xy_d, log_d, "linear")
    _, rad_res_d, _ = drift_fit(xy_d, log_d, "radial")
    cov_d = grid[["ln_d_metro", "metro_gravity", "ln_r"]].to_numpy()
    des_d = np.column_stack((np.ones(len(cov_d)), (cov_d - cov_d.mean(0)) / np.maximum(cov_d.std(0), 1e-6)))
    ext_res_d = log_d - des_d @ np.linalg.lstsq(des_d, log_d, rcond=None)[0]

    for lbl, val, col in (
        ("未去趋势 log_density (a≥84 km, 非平稳)", log_d, PALETTE["baseline_slate"]),
        ("扣一阶 XY 趋势残差", lin_res_d, PALETTE["blue_sec"]),
        ("扣单中心 ln r 残差 (a=11.7 km, 恢复平稳)", rad_res_d, PALETTE["nature_blue"]),
        ("扣地铁+中心外生漂移残差", ext_res_d, PALETTE["hero_red"]),
    ):
        exp = empirical_variogram(xy_d, val, max_lag=28.0, lag_width=2.0)
        mod = fit_model(exp, max_lag=28.0)
        ax.scatter(exp.distances, exp.semivariances, s=20, color=col, alpha=0.75)
        ax.plot(line, model_semivariance(line, mod), color=col, linewidth=1.9, label=lbl)
    ax.set(title="商业密度半变异函数：去趋势显著压缩半方差并恢复基台收敛", xlabel="滞后距离 h (km)", ylabel="半变异值 γ(h)", xlim=(0, 29), ylim=(0, None))
    ax.legend(loc="upper left", fontsize=8.8)
    ax.grid(alpha=0.18, linestyle=":")
    add_panel_label(ax, "c")

    # d: 餐饮消费变异函数对比
    ax = axes[1, 1]
    cov_c = sub[["ln_d_metro", "metro_gravity", "ln_r"]].to_numpy()
    des_c = np.column_stack((np.ones(len(cov_c)), (cov_c - cov_c.mean(0)) / np.maximum(cov_c.std(0), 1e-6)))
    ext_res_c = log_c - des_c @ np.linalg.lstsq(des_c, log_c, rcond=None)[0]
    for lbl, val, col in (
        ("ln(1+Cost) 原值 (块金比 76.2%, a=10.3 km)", log_c, PALETTE["amber"]),
        ("扣地铁+中心外生漂移残差 ($R^2$=0.044)", ext_res_c, PALETTE["teal"]),
    ):
        exp = empirical_variogram(xy_c, val, max_lag=28.0, lag_width=2.0)
        mod = fit_model(exp, max_lag=28.0)
        ax.scatter(exp.distances, exp.semivariances, s=22, color=col, alpha=0.8)
        ax.plot(line, model_semivariance(line, mod), color=col, linewidth=2.0, label=lbl)
    ax.set(title="餐饮消费半变异函数：高微观块金 (街区业态混杂) 与有限平滑结构", xlabel="滞后距离 h (km)", ylabel="半变异值 $\\gamma(h)$", xlim=(0, 29), ylim=(0, None))
    ax.legend(loc="lower right", fontsize=9.0)
    ax.grid(alpha=0.18, linestyle=":")
    add_panel_label(ax, "d")

    fig.tight_layout()
    save_figure(fig, path)


def plot_directional_variograms(fitted: FittedVariogram, title: str, path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(12.4, 8.6))
    line = np.linspace(0, 28.0, 300)
    top = max(float(np.max(e.semivariances)) for e in fitted.experiments) * 1.15
    for idx, (ax, exp, dmod) in enumerate(zip(axes.ravel(), fitted.experiments, fitted.directional_models)):
        ax.scatter(exp.distances, exp.semivariances, s=22 + exp.counts / 120, color=PALETTE["nature_blue"], alpha=0.8, label="方向实验半变异")
        ax.plot(line, model_semivariance(line, dmod), color=PALETTE["hero_red"], linewidth=2.1, label="方向拟合曲线")
        ax.plot(line, model_semivariance(line, fitted.isotropic), color=PALETTE["baseline_slate"], linestyle="--", linewidth=1.4, label="全向基准")
        rtxt = "≥84 (未收敛)" if dmod.range_km >= 80 else f"{dmod.range_km:.1f} km"
        ax.text(0.04, 0.94, f"变程 a = {rtxt}\n块金 C$_0$ = {dmod.nugget:.3f}\n偏基台 C$_1$ = {dmod.partial_sill:.3f}",
                transform=ax.transAxes, va="top", fontsize=9.5,
                bbox={"facecolor": "white", "alpha": 0.9, "edgecolor": "#CBD5E1", "boxstyle": "round,pad=0.3"})
        ax.set(title=DIRECTION_NAMES.get(exp.direction, f"{exp.direction}°"), xlabel="滞后距离 h (km)", ylabel="$\\gamma(h)$", xlim=(0, 29), ylim=(0, top))
        ax.grid(alpha=0.18, linestyle=":")
        add_panel_label(ax, PANEL_LETTERS[idx])
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=3, frameon=False)
    fig.suptitle(title, y=1.01, fontsize=13, fontweight="bold")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save_figure(fig, path)


def plot_anisotropy_compare(dens_res_fit: FittedVariogram, cost_fit: FittedVariogram, path: Path) -> None:
    fig = plt.figure(figsize=(13.6, 6.4))
    configs = (
        (1, dens_res_fit, "商业密度去趋势残差 (东西向主轴 91°\n对应长安街—CBD—金融街商业发展廊道)", PALETTE["hero_red"], "a"),
        (2, cost_fit, "餐饮消费 ln(1+Cost) (西北—东南主轴 142°\n对应海淀/中关村—西城—CBD—亦庄带)", PALETTE["amber"], "b"),
    )
    for idx, fitted, ttl, col, plabel in configs:
        ax = fig.add_subplot(1, 2, idx, projection="polar")
        an = fitted.anisotropy
        ang = np.deg2rad(an.ellipse_angles_deg)
        rngs = np.minimum(np.array(an.directional_ranges_km), 50.0)
        ax.scatter(ang, rngs, color=PALETTE["nature_blue"], s=38, zorder=4, label="15° 方向实验变程")
        ax.scatter(ang + np.pi, rngs, color=PALETTE["nature_blue"], s=38, zorder=4)
        th = np.arange(0, 361)
        d = np.deg2rad(th - an.major_azimuth_deg)
        maj, minr = min(an.major_range_km, 50.0), min(an.minor_range_km, 50.0)
        ell = (an.major_range_km * an.minor_range_km) / np.sqrt((an.minor_range_km * np.cos(d)) ** 2 + (an.major_range_km * np.sin(d)) ** 2)
        ax.plot(np.deg2rad(th), np.minimum(ell, 52.0), color=col, linewidth=2.2, label="几何各向异性拟合椭圆")
        ax.annotate("", xy=(np.deg2rad(an.major_azimuth_deg), maj), xytext=(0, 0), arrowprops={"arrowstyle": "-|>", "color": col, "lw": 2.0})
        ax.set_theta_zero_location("N")
        ax.set_theta_direction(-1)
        ax.set_rmax(55)
        ax.set_title(f"{ttl}\n长/短轴 {an.major_range_km:.1f} / {an.minor_range_km:.1f} km (比值 {an.ratio:.2f})", pad=18, fontsize=11.0)
        ax.grid(alpha=0.22, linestyle=":")
        add_panel_label(ax, plabel, x=-0.05, y=1.06, x_off=0, y_off=0)
    h, l = fig.axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=2, frameon=False)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    save_figure(fig, path)


def plot_cost_surfaces(grid: pd.DataFrame, npz: dict, thresholds: tuple[float, float], path: Path) -> None:
    methods = ("IDW", "RBF", "SK", "OK", "KED-radial", "KED-metro")
    titles = {
        "IDW": "反距离权重 IDW (p=2)",
        "RBF": "薄板样条 RBF (外推边缘过冲/下冲)",
        "SK": "简单克里金 SK (已知全局均值)",
        "OK": "普通克里金 OK (验证精度最优)",
        "KED-radial": "KED (单中心径向漂移 ln r)",
        "KED-metro": "KED (地铁可达性外生漂移)",
    }
    p75, p90 = thresholds
    fig, axes = plt.subplots(2, 3, figsize=(15.0, 9.2))
    cmap = plt.get_cmap("turbo").copy()
    cmap.set_under("#CBD5E1")
    norm = LogNorm(vmin=15.0, vmax=150.0)
    im = None
    for idx, (ax, m) in enumerate(zip(axes.ravel(), methods)):
        raw_surf = npz[f"cost_{m}"]
        clipped = np.where(raw_surf < 15.0, 10.0, raw_surf)
        arr, xs, ys, extent = _to_2d(grid, clipped)
        raw_2d, _, _, _ = _to_2d(grid, raw_surf)
        im = ax.imshow(arr, origin="lower", extent=extent, cmap=cmap, norm=norm, interpolation="nearest")
        ax.contour(xs, ys, raw_2d, levels=[p75], colors="white", linewidths=0.75, alpha=0.9)
        ax.contour(xs, ys, raw_2d, levels=[p90], colors="#0F172A", linewidths=0.9)
        ax.scatter([0], [0], marker="*", s=90, color="white", edgecolor="#0F172A", linewidth=0.5, zorder=5)
        ax.set_title(titles[m], fontsize=11.2, pad=8)
        ax.set(aspect="equal", xticks=[], yticks=[])
        for sp in ax.spines.values():
            sp.set_visible(False)
        add_panel_label(ax, PANEL_LETTERS[idx], x=0.0, y=1.01, x_off=-2.0, y_off=5.0)

    rbf_vals = npz["cost_RBF"]
    out_share = float(np.mean((rbf_vals < 15.0) | (rbf_vals > 250.0)))
    axes[0, 1].text(0.5, -0.02, f"灰斑/极端值占 {out_share:.1%}（5 km 分块 RMSE 恶化至 33.2 元）",
                    transform=axes[0, 1].transAxes, ha="center", va="top", fontsize=9.0, color=PALETTE["hero_red"], fontweight="bold")
    fig.colorbar(im, ax=axes.ravel().tolist(), label="餐饮人均消费预测值 (元, 统一对数色标)", shrink=0.78, extend="min")
    fig.text(0.43, 0.015, f"等值线图例：白实线 = P75 ({p75:.0f} 元)  |  黑实线 = P90 ({p90:.1f} 元高消费核心线)  |  ★ 天安门", ha="center", fontsize=10.2)
    save_figure(fig, path)


def plot_bullseye_zoom(grid: pd.DataFrame, npz: dict, thresholds: tuple[float, float], path: Path) -> None:
    sub = grid[grid["is_cost_sampled"]]
    in_core = (sub["x_km"].abs() <= 14.0) & (sub["y_km"].abs() <= 12.0)
    mask_g = (grid["x_km"].abs() <= 14.0) & (grid["y_km"].abs() <= 12.0)
    gx_vals = np.sort(grid.loc[mask_g, "x_km"].unique())
    gy_vals = np.sort(grid.loc[mask_g, "y_km"].unique())
    extent = (gx_vals[0] - 0.5, gx_vals[-1] + 0.5, gy_vals[0] - 0.5, gy_vals[-1] + 0.5)
    norm = LogNorm(vmin=18.0, vmax=150.0)
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 5.8))
    hubs = [("国贸CBD", 5.2, 0.0), ("中关村", -6.8, 8.2), ("金融街", -3.0, 0.5), ("三里屯", 4.9, 3.0)]
    im = None
    for idx, (ax, m, ttl) in enumerate((
        (axes[0], "IDW", "核心区 IDW (p=2)：孤立高价“牛眼伪影”"),
        (axes[1], "OK", "核心区 OK：高块金滤波去噪与连续渐变"),
    )):
        arr2d, xs, ys, _ = _to_2d(grid, npz[f"cost_{m}"])
        xi = np.where((xs >= gx_vals[0] - 1e-6) & (xs <= gx_vals[-1] + 1e-6))[0]
        yi = np.where((ys >= gy_vals[0] - 1e-6) & (ys <= gy_vals[-1] + 1e-6))[0]
        crop = arr2d[np.ix_(yi, xi)]
        im = ax.imshow(crop, origin="lower", extent=extent, cmap="turbo", norm=norm, interpolation="nearest")
        ax.contour(xs[xi], ys[yi], crop, levels=[thresholds[1]], colors="#0F172A", linewidths=1.05)
        ax.scatter(sub.loc[in_core, "x_km"], sub.loc[in_core, "y_km"], s=8, color="#0F172A", alpha=0.45, label="稳定消费样点")
        for nm, hx, hy in hubs:
            ax.scatter([hx], [hy], marker="D", s=38, color="white", edgecolor="#0F172A", linewidth=0.8, zorder=6)
            ax.text(hx + 0.4, hy + 0.4, nm, fontsize=8.8, fontweight="bold", color="white",
                    bbox={"facecolor": "#0F172A", "alpha": 0.65, "edgecolor": "none", "pad": 1.5}, zorder=7)
        ax.set(xlabel="东向局部坐标 X (km)", ylabel="北向局部坐标 Y (km)", aspect="equal")
        ax.set_title(ttl, fontsize=11.5, pad=8)
        add_panel_label(ax, PANEL_LETTERS[idx], x=0.0, y=1.01, x_off=-6.0, y_off=5.0)
    fig.colorbar(im, ax=axes.tolist(), label="餐饮人均消费 (元)", shrink=0.86)
    save_figure(fig, path)


def plot_probability_uncertainty(grid: pd.DataFrame, npz: dict, thresholds: tuple[float, float], path: Path) -> None:
    p75, p90 = thresholds
    sub = grid[grid["is_cost_sampled"]]
    fig, axes = plt.subplots(1, 3, figsize=(16.2, 5.2))
    for idx, (ax, th, title_txt) in enumerate((
        (axes[0], p75, f"指示克里金 P(消费 > {p75:.0f} 元 [P75])"),
        (axes[1], p90, f"指示克里金 P(消费 > {p90:.1f} 元 [P90] | Block AUC=0.670)"),
    )):
        arr, xs, ys, ext = _to_2d(grid, npz[f"cost_prob_gt_{th:.1f}"])
        im = ax.imshow(arr, origin="lower", extent=ext, cmap="magma", vmin=0.0, vmax=1.0)
        ax.contour(xs, ys, arr, levels=[0.5], colors="#22D3EE", linewidths=1.6)
        ax.scatter([0], [0], marker="*", s=90, color="#22D3EE", edgecolor="#0F172A", linewidth=0.5, zorder=5)
        ax.set_title(title_txt, fontsize=10.8, pad=8)
        ax.set(aspect="equal", xticks=[], yticks=[])
        for sp in ax.spines.values():
            sp.set_visible(False)
        fig.colorbar(im, ax=ax, label="超阈值条件概率 P", shrink=0.82)
        add_panel_label(ax, PANEL_LETTERS[idx], x=0.0, y=1.01, x_off=-2.0, y_off=5.0)

    arr_u, _, _, ext = _to_2d(grid, npz["cost_log_std_OK"])
    im_u = axes[2].imshow(arr_u, origin="lower", extent=ext, cmap="viridis")
    axes[2].scatter(sub["x_km"], sub["y_km"], s=2.5, color="white", alpha=0.45, label="观测格网")
    axes[2].set_title("OK 预测不确定性 $\\sigma_Y$ (ln(1+Cost) 尺度)\n清晰标出外围无观测盲区的高风险外推区", fontsize=10.6, pad=8)
    axes[2].set(aspect="equal", xticks=[], yticks=[])
    for sp in axes[2].spines.values():
        sp.set_visible(False)
    fig.colorbar(im_u, ax=axes[2], label="克里金标准差 $\\sigma_Y$", shrink=0.82)
    add_panel_label(axes[2], "c", x=0.0, y=1.01, x_off=-2.0, y_off=5.0)
    fig.tight_layout()
    save_figure(fig, path)


def plot_validation_comparison(summary: dict, path: Path) -> None:
    loocv = {x["method"]: x for x in summary["cv_food_cost"]["loocv"]["continuous"]}
    blk = {x["method"]: x for x in summary["cv_food_cost"]["spatial_block_5km"]["continuous"]}
    dens = {x["method"]: x for x in summary["density_holdout_500_to_2611"]}
    methods = ["IDW", "RBF", "SK", "OK", "UK", "KED-radial", "KED-metro", "KED-aniso"]
    short = ["IDW", "RBF", "SK", "OK", "UK", "KED-径向", "KED-地铁", "KED-各向"]
    cols = [PALETTE["baseline_light"], PALETTE["baseline_light"], PALETTE["teal"], PALETTE["nature_blue"],
            PALETTE["blue_sec"], PALETTE["violet"], PALETTE["hero_red"], PALETTE["amber"]]
    pos = np.arange(len(methods))
    fig, axes = plt.subplots(1, 3, figsize=(16.5, 5.2))

    # a: 餐饮消费 LOOCV vs 5 km Block CV RMSE
    ax = axes[0]
    style_open_axes(ax)
    v_loo = [loocv[m]["rmse"] for m in methods]
    v_blk = [blk[m]["rmse"] for m in methods]
    ax.bar(pos - 0.19, v_blk, 0.36, color=cols, edgecolor="#1E293B", linewidth=0.5, label="5 km 空间分块 CV (盲区外推)")
    ax.bar(pos + 0.19, v_loo, 0.36, color=cols, alpha=0.45, edgecolor="#1E293B", linewidth=0.5, hatch="//", label="LOOCV (近邻留一)")
    for i, val in enumerate(v_blk):
        hi = m_hi = methods[i] in ("SK", "OK", "RBF")
        ax.text(pos[i] - 0.19, val + 0.3, f"{val:.1f}", ha="center", va="bottom", fontsize=8.5,
                fontweight="bold" if hi else "normal", color=PALETTE["hero_red"] if methods[i] == "RBF" else PALETTE["ink"])
    ax.set_xticks(pos, short, rotation=24, ha="right")
    ax.set(title="餐饮消费预测误差 RMSE (元)", ylabel="RMSE (元，越低越优)", ylim=(18, 37))
    ax.legend(loc="upper left", fontsize=8.5)
    ax.grid(axis="y", alpha=0.22, linestyle=":")
    add_panel_label(ax, "a")

    # b: 商业密度 500 -> 2,611 盲区重建 log-RMSE
    ax = axes[1]
    style_open_axes(ax)
    v_dens = [dens[m]["rmse_log1p"] for m in methods]
    ax.bar(pos, v_dens, 0.56, color=cols, edgecolor="#1E293B", linewidth=0.5)
    for i, val in enumerate(v_dens):
        is_best = methods[i] == "KED-metro"
        ax.text(pos[i], val + 0.02, f"{val:.3f}", ha="center", va="bottom", fontsize=8.6,
                fontweight="bold" if is_best else "normal", color=PALETTE["hero_red"] if is_best else PALETTE["ink"])
    ax.annotate("KED-地铁 较 IDW 降 27%\n较 RBF 降 29%", xy=(6, v_dens[6] + 0.075), xytext=(3.6, 1.53),
                arrowprops={"arrowstyle": "-|>", "color": PALETTE["hero_red"], "lw": 1.4},
                fontsize=9.2, fontweight="bold", color=PALETTE["hero_red"],
                bbox={"facecolor": "#FEF2F2", "edgecolor": PALETTE["hero_red"], "boxstyle": "round,pad=0.3"})
    ax.set_xticks(pos, short, rotation=24, ha="right")
    ax.set(title="商业密度 500→2,611 盲区重建 log-RMSE", ylabel="log-RMSE (ln(1+Density))", ylim=(0.9, 1.85))
    ax.grid(axis="y", alpha=0.22, linestyle=":")
    add_panel_label(ax, "b")

    # c: RMSSE 不确定性校准
    ax = axes[2]
    style_open_axes(ax)
    k_methods = methods[2:]
    k_short = short[2:]
    k_cols = cols[2:]
    kp = np.arange(len(k_methods))
    r_cost = [blk[m]["rmsse_log1p"] for m in k_methods]
    r_dens = [dens[m]["rmsse_log1p"] for m in k_methods]
    ax.bar(kp - 0.18, r_cost, 0.34, color=k_cols, edgecolor="#1E293B", linewidth=0.5, label="餐饮消费 5 km Block CV")
    ax.bar(kp + 0.18, r_dens, 0.34, color=k_cols, alpha=0.48, edgecolor="#1E293B", linewidth=0.5, hatch="//", label="商业密度 500→2,611 重建")
    ax.axhline(1.0, color=PALETTE["ink"], linestyle="--", linewidth=1.3, label="理想校准基准 (RMSSE = 1.0)")
    for i, val in enumerate(r_cost):
        ax.text(kp[i] - 0.18, val + 0.015, f"{val:.2f}", ha="center", va="bottom", fontsize=8.3)
    ax.set_xticks(kp, k_short, rotation=24, ha="right")
    ax.set(title="不确定性校准 RMSSE (仅克里金具备)", ylabel="RMSSE (越接近 1.0 越可靠)", ylim=(0, 1.38))
    ax.legend(loc="upper left", fontsize=8.4)
    ax.grid(axis="y", alpha=0.22, linestyle=":")
    add_panel_label(ax, "c")

    fig.tight_layout()
    save_figure(fig, path)


def plot_maup_scale(step1: dict, summary: dict, path: Path) -> None:
    tags = ("500m", "1000m", "2000m")
    labels = ("500 m\n(12,342格)", "1000 m\n(3,111格)", "2000 m\n(806格)")
    x = np.arange(len(tags))
    v1 = step1["variograms"]

    nug_cost = [v1[t]["food_cost_raw_log1p"]["nugget_ratio"] for t in tags]
    nug_dens = [v1[t]["density_log1p"]["nugget_ratio"] for t in tags]
    rng_cost = [v1[t]["food_cost_raw_log1p"]["range_km"] for t in tags]
    rng_dens = [v1[t]["density_radial_res"]["range_km"] for t in tags]
    r2_cost = [v1[t]["food_cost_drift_r2"]["radial_ln_r"] for t in tags]
    r2_dens = [v1[t]["density_drift_r2"]["radial_ln_r"] for t in tags]

    fig, axes = plt.subplots(1, 3, figsize=(15.4, 4.8))

    for ax, yc, yd, ttl, ylab, lbl in (
        (axes[0], nug_cost, nug_dens, "MAUP 支持域效应：块金比单调下降", "块金比 $C_0 / (C_0 + C_1)$", "a"),
        (axes[1], rng_cost, rng_dens, "MAUP 支持域效应：有效变程放大", "有效变程 a (km)", "b"),
        (axes[2], r2_cost, r2_dens, "径向衰减漂移解释率 $R^2$ 尺度响应", "确定性漂移 $R^2$ (1 + ln r)", "c"),
    ):
        style_open_axes(ax)
        ax.plot(x, yc, marker="o", linewidth=2.2, color=PALETTE["amber"], label="餐饮人均消费 ln(1+Cost)")
        ax.plot(x, yd, marker="s", linewidth=2.2, color=PALETTE["nature_blue"], label="商业密度 (去趋势残差/原值)")
        span = max(max(yc), max(yd), 1e-6)
        for xi, vc, vd in zip(x, yc, yd):
            tc = f"{vc:.2f}" if vc >= 1 else f"{vc:.3f}"
            td = f"{vd:.2f}" if vd >= 1 else f"{vd:.3f}"
            if vc >= vd:
                ax.text(xi, vc + 0.03 * span, tc, ha="center", va="bottom", fontsize=9.0, color=PALETTE["amber"], fontweight="bold")
                ax.text(xi, vd - 0.04 * span, td, ha="center", va="top", fontsize=9.0, color=PALETTE["nature_blue"], fontweight="bold")
            else:
                ax.text(xi, vd + 0.03 * span, td, ha="center", va="bottom", fontsize=9.0, color=PALETTE["nature_blue"], fontweight="bold")
                ax.text(xi, vc - 0.04 * span, tc, ha="center", va="top", fontsize=9.0, color=PALETTE["amber"], fontweight="bold")
        ax.set_xticks(x, labels)
        ax.set(title=ttl, ylabel=ylab)
        ax.set_ylim(-0.08 * span, span * 1.24)
        ax.grid(axis="y", alpha=0.22, linestyle=":")
        ax.legend(loc="best", fontsize=8.8)
        add_panel_label(ax, lbl)

    fig.tight_layout()
    save_figure(fig, path)


def generate_all_figures() -> list[Path]:
    configure_style()
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    g1000 = pd.read_csv(GEOSTATS_DIR / "grid_1000m.csv")
    metro_path = GEOSTATS_DIR / "beijing_metro_stations.csv"
    metro = pd.read_csv(metro_path) if metro_path.exists() else None
    summary = json.loads((GEOSTATS_DIR / "analysis_summary.json").read_text(encoding="utf-8"))
    step1 = json.loads((GEOSTATS_DIR / "step1_diagnostics.json").read_text(encoding="utf-8"))
    npz = np.load(GEOSTATS_DIR / "interpolation_surfaces_1000m.npz")

    th = (summary["food_cost_thresholds_yuan"]["p75"], summary["food_cost_thresholds_yuan"]["p90"])
    xy_d, log_d = g1000[["x_km", "y_km"]].to_numpy(), g1000["log_density"].to_numpy()
    _, rad_res_d, _ = drift_fit(xy_d, log_d, "radial", min_radius_km=1.0)
    dens_res_fit = fit_variogram(xy_d, rad_res_d, max_lag=28.0, lag_width=2.0)

    sub = g1000[g1000["is_cost_sampled"]]
    cost_fit = fit_variogram(sub[["x_km", "y_km"]].to_numpy(), sub["log_food_cost"].to_numpy(), max_lag=28.0, lag_width=2.0)

    outputs = [
        FIG_DIR / "01_study_area_sampling.png",
        FIG_DIR / "02_eda_skewness_qq.png",
        FIG_DIR / "03_trend_and_stationarity.png",
        FIG_DIR / "04_directional_variograms.png",
        FIG_DIR / "05_anisotropy_compare.png",
        FIG_DIR / "06_cost_surfaces.png",
        FIG_DIR / "07_idw_bullseye_zoom.png",
        FIG_DIR / "08_probability_uncertainty.png",
        FIG_DIR / "09_validation_comparison.png",
        FIG_DIR / "10_maup_scale_effect.png",
    ]
    plot_study_area(g1000, metro, outputs[0])
    plot_eda_skewness(g1000, outputs[1])
    plot_trend_stationarity(g1000, outputs[2])
    plot_directional_variograms(dens_res_fit, "1000m 商业密度径向残差：四方向半变异函数与 90° 东西商业轴向延伸", outputs[3])
    plot_anisotropy_compare(dens_res_fit, cost_fit, outputs[4])
    plot_cost_surfaces(g1000, npz, th, outputs[5])
    plot_bullseye_zoom(g1000, npz, th, outputs[6])
    plot_probability_uncertainty(g1000, npz, th, outputs[7])
    plot_validation_comparison(summary, outputs[8])
    plot_maup_scale(step1, summary, outputs[9])
    print(f"[PLOTTING] 生成 {len(outputs)} 组高清图表 (PNG+PDF) -> {FIG_DIR}")
    return outputs


def main() -> int:
    generate_all_figures()
    return 0


if __name__ == "__main__":
    sys.exit(main())
