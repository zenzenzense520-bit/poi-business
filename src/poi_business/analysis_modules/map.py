"""Step 5: Folium 地图可视化

输出:
  - data/processed/map_heat_{code}.html (各大类热力图)
  - data/processed/map_cluster.html (商圈聚类图)
  - data/processed/map_lisa.html (LISA 显著性图)
"""

from __future__ import annotations

import time

import pandas as pd

from .utils import CATEGORIES, OUT_DIR


def step5_map(df: pd.DataFrame) -> None:
    """生成地图可视化。"""
    import folium
    from folium.plugins import HeatMap

    print("[Step 5] 等级体系专题图")
    t0 = time.time()

    # 中心点：全量 POI 均值
    center_lat, center_lon = df["lat"].mean(), df["lon"].mean()

    # ── 5a. 按大类热力图 ──
    for code, name in CATEGORIES.items():
        sub = df[df["cat"] == code]
        if len(sub) < 10:
            continue

        m = folium.Map(location=[center_lat, center_lon], zoom_start=12, tiles="CartoDB positron")
        heat_data = sub[["lat", "lon"]].values.tolist()
        HeatMap(heat_data, radius=8, blur=12, max_zoom=15).add_to(m)
        m.save(str(OUT_DIR / f"map_heat_{code}.html"))
        print(f"  [{name}] 热力图 -> map_heat_{code}.html ({len(sub)} points)")

    # ── 5b. 商圈聚类图 ──
    cluster_file = OUT_DIR / "dbscan_clusters.csv"
    if cluster_file.exists():
        clusters = pd.read_csv(cluster_file)
        m = folium.Map(location=[center_lat, center_lon], zoom_start=12, tiles="CartoDB positron")

        # 按大小着色
        max_n = clusters["n_points"].max()
        for _, row in clusters.iterrows():
            ratio = row["n_points"] / max_n
            color = "red" if ratio > 0.3 else "orange" if ratio > 0.1 else "blue"
            folium.CircleMarker(
                location=[row["lat_mean"], row["lon_mean"]],
                radius=max(3, min(20, row["n_points"] / max_n * 30)),
                popup=f"C{int(row['cluster_id'])}: {int(row['n_points'])} points\n"
                      f"主导: {row['dominant_name']}\nr≈{row['radius_m']:.0f}m",
                color=color, fill=True, fill_opacity=0.6,
            ).add_to(m)
        m.save(str(OUT_DIR / "map_cluster.html"))
        print(f"  聚类图 -> map_cluster.html ({len(clusters)} clusters)")

    # ── 5c. LISA 显著性图 ──
    lisa_file = OUT_DIR / "moran_local_grid.csv"
    if lisa_file.exists():
        grid = pd.read_csv(lisa_file)
        sig = grid[grid["lisa_p"] < 0.05]
        m = folium.Map(location=[center_lat, center_lon], zoom_start=12, tiles="CartoDB positron")
        colors = {1: "red", 2: "blue", 3: "green", 4: "purple"}
        labels_map = {1: "HH(热点)", 2: "LH(冷-热)", 3: "LL(冷点)", 4: "HL(热-冷)"}
        for _, row in sig.iterrows():
            q = int(row["lisa_q"])
            folium.CircleMarker(
                location=[row["gy_lat"], row["gx_lon"]],
                radius=4,
                popup=f"LISA q={q}({labels_map.get(q, '?')})\nI={row['lisa']:.3f}\np={row['lisa_p']:.4f}",
                color=colors.get(q, "gray"), fill=True, fill_opacity=0.7,
            ).add_to(m)
        m.save(str(OUT_DIR / "map_lisa.html"))
        print(f"  LISA 图 -> map_lisa.html ({len(sig)} significant grids)")

    print(f"  耗时: {time.time()-t0:.1f}s")
