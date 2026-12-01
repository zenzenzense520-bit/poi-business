"""diagnostics.py - 地统计 Step 1 前期诊断 CLI：生成多尺度区域化数据集与变异函数实证对比。

用法:
  uv run python -m poi_business.geostats.diagnostics
"""

from __future__ import annotations

from dataclasses import asdict
import json
import sys
import time

import numpy as np
import pandas as pd

from poi_business.analysis_modules.utils import load_data

from .regionalized import GEOSTATS_DIR, build_multi_scale_datasets
from .variography import drift_fit, fit_variogram


def _summarize_fit(label: str, coords: np.ndarray, values: np.ndarray, max_lag: float, lag_width: float) -> dict:
    fitted = fit_variogram(coords, values, max_lag=max_lag, lag_width=lag_width)
    iso = fitted.isotropic
    aniso = fitted.anisotropy
    sample_var = float(np.var(values))
    return {
        "label": label,
        "n": int(len(values)),
        "sample_variance": round(sample_var, 4),
        "sill_to_var_ratio": round(iso.sill / sample_var, 3) if sample_var > 0 else None,
        "model": iso.model,
        "nugget": round(iso.nugget, 4),
        "partial_sill": round(iso.partial_sill, 4),
        "sill": round(iso.sill, 4),
        "nugget_ratio": round(iso.nugget_ratio, 3),
        "range_km": round(iso.range_km, 2),
        "wrmse": round(iso.weighted_rmse, 4),
        "aniso_ratio": round(aniso.ratio, 2),
        "aniso_major_azimuth_deg": round(aniso.major_azimuth_deg, 1),
        "aniso_major_km": round(aniso.major_range_km, 2),
        "aniso_minor_km": round(aniso.minor_range_km, 2),
        "aniso_wrmse": round(aniso.anisotropic_weighted_rmse, 4),
        "iso_wrmse_dir": round(aniso.isotropic_weighted_rmse, 4),
    }


def run_step1(max_lag_km: float = 28.0) -> dict[str, object]:
    t0 = time.time()
    df = load_data()
    grids, audit = build_multi_scale_datasets(df, scales_km=(0.5, 1.0, 2.0), min_cost_samples=3)

    report: dict[str, object] = {"audit": audit, "variograms": {}}
    print("\n=== Step 1 地统计数据审计与多尺度变异函数诊断 ===")
    print(f"7大类 POI: {audit['n_poi_7cat']:,} | 投影范围(km): {audit['extent_km']}")

    for step_km, g in grids.items():
        tag = f"{int(round(step_km * 1000))}m"
        lag_w = max(1.5, step_km * 2.0)
        sc_res: dict[str, object] = {}

        # 1) 标记属性：餐饮人均消费 (n >= 3)
        sub_c = g[g["is_cost_sampled"]].copy()
        xy_c = sub_c[["x_km", "y_km"]].to_numpy()
        log_c = sub_c["log_food_cost"].to_numpy()
        _, lin_res_c, r2_lin_c = drift_fit(xy_c, log_c, "linear")
        _, rad_res_c, r2_rad_c = drift_fit(xy_c, log_c, "radial", min_radius_km=max(1.0, step_km))

        sc_res["food_cost_drift_r2"] = {"linear": round(r2_lin_c, 4), "radial_ln_r": round(r2_rad_c, 4)}
        sc_res["food_cost_raw_log1p"] = _summarize_fit(f"{tag}_cost_log1p", xy_c, log_c, max_lag_km, lag_w)
        sc_res["food_cost_linear_res"] = _summarize_fit(f"{tag}_cost_lin_res", xy_c, lin_res_c, max_lag_km, lag_w)
        sc_res["food_cost_radial_res"] = _summarize_fit(f"{tag}_cost_rad_res", xy_c, rad_res_c, max_lag_km, lag_w)

        # 2) 点过程聚合密度：全格网 poi_density_km2 (含 0 格网，与 Moran 口径一致)
        xy_d = g[["x_km", "y_km"]].to_numpy()
        log_d = g["log_density"].to_numpy()
        _, lin_res_d, r2_lin_d = drift_fit(xy_d, log_d, "linear")
        _, rad_res_d, r2_rad_d = drift_fit(xy_d, log_d, "radial", min_radius_km=max(1.0, step_km))

        sc_res["density_drift_r2"] = {"linear": round(r2_lin_d, 4), "radial_ln_r": round(r2_rad_d, 4)}
        sc_res["density_log1p"] = _summarize_fit(f"{tag}_dens_log1p", xy_d, log_d, max_lag_km, lag_w)
        sc_res["density_linear_res"] = _summarize_fit(f"{tag}_dens_lin_res", xy_d, lin_res_d, max_lag_km, lag_w)
        sc_res["density_radial_res"] = _summarize_fit(f"{tag}_dens_rad_res", xy_d, rad_res_d, max_lag_km, lag_w)

        report["variograms"][tag] = sc_res

        fc = sc_res["food_cost_raw_log1p"]
        fcr = sc_res["food_cost_radial_res"]
        dl = sc_res["density_log1p"]
        dr = sc_res["density_radial_res"]
        print(
            f"\n[{tag}] 餐饮消费(n={fc['n']}, P75={audit['scales'][tag]['food_cost_stable']['p75']:.1f}, "
            f"P90={audit['scales'][tag]['food_cost_stable']['p90']:.1f}) | "
            f"drift R2: lin={r2_lin_c:.3f}, rad={r2_rad_c:.3f}\n"
            f"   cost_log1p:   {fc['model']:11s} C0/(C0+C)={fc['nugget_ratio']:.3f} range={fc['range_km']:5.2f}km "
            f"aniso={fc['aniso_ratio']:.2f}@{fc['aniso_major_azimuth_deg']:.0f}deg\n"
            f"   cost_rad_res: {fcr['model']:11s} C0/(C0+C)={fcr['nugget_ratio']:.3f} range={fcr['range_km']:5.2f}km "
            f"aniso={fcr['aniso_ratio']:.2f}@{fcr['aniso_major_azimuth_deg']:.0f}deg\n"
            f"   dens(n={dl['n']}) drift R2: lin={r2_lin_d:.3f}, rad={r2_rad_d:.3f}\n"
            f"   dens_log1p:   {dl['model']:11s} C0/(C0+C)={dl['nugget_ratio']:.3f} range={dl['range_km']:5.2f}km "
            f"sill/var={dl['sill_to_var_ratio']:.2f} aniso={dl['aniso_ratio']:.2f}@{dl['aniso_major_azimuth_deg']:.0f}deg\n"
            f"   dens_rad_res: {dr['model']:11s} C0/(C0+C)={dr['nugget_ratio']:.3f} range={dr['range_km']:5.2f}km "
            f"sill/var={dr['sill_to_var_ratio']:.2f} aniso={dr['aniso_ratio']:.2f}@{dr['aniso_major_azimuth_deg']:.0f}deg"
        )

    out_path = GEOSTATS_DIR / "step1_diagnostics.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[DONE] 诊断输出 -> {out_path} (耗时 {time.time() - t0:.1f}s)")
    return report


def main() -> int:
    run_step1()
    return 0


if __name__ == "__main__":
    sys.exit(main())
