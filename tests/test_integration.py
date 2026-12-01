"""集成测试：验证完整分析流程。"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from poi_business.analysis_modules.kde import step2_kde
from poi_business.analysis_modules.moran import step3_moran
from poi_business.analysis_modules.dbscan import step4_dbscan, cluster_points
from poi_business.analysis_modules import utils, kde, moran, dbscan
from poi_business.analysis_modules.utils import CATEGORIES, make_grid


@pytest.fixture
def mini_poi() -> pd.DataFrame:
    """创建用于集成测试的小型 POI 数据集，模拟真实数据结构。"""
    n = 200
    import numpy as np
    rng = np.random.default_rng(42)

    lons = 116.35 + rng.uniform(0, 0.1, n)
    lats = 39.85 + rng.uniform(0, 0.1, n)

    typecodes = []
    cats = list(CATEGORIES)
    for i in range(n):
        typecodes.append(cats[i % len(cats)])

    df = pd.DataFrame({
        "id": range(n),
        "name": [f"POI_{i}" for i in range(n)],
        "typecode": typecodes,
        "lon": lons,
        "lat": lats,
        "adname": ["朝阳区"] * n,
    })
    df["cat"] = df["typecode"].str[:2]
    return df


@pytest.fixture(autouse=True)
def patch_out_dir(tmp_path: Path):
    """临时将所有模块的输出目录指向 tmp_path。"""
    original = utils.OUT_DIR
    utils.OUT_DIR = tmp_path
    kde.OUT_DIR = tmp_path
    moran.OUT_DIR = tmp_path
    dbscan.OUT_DIR = tmp_path
    yield
    utils.OUT_DIR = original
    kde.OUT_DIR = original
    moran.OUT_DIR = original
    dbscan.OUT_DIR = original


class TestPipelineKde:
    """集成测试：KDE 步骤。"""

    def test_kde_produces_output(self, mini_poi: pd.DataFrame, tmp_path: Path) -> None:
        df = make_grid(mini_poi)
        step2_kde(df)
        kde_files = list(tmp_path.glob("kde_*.csv"))
        assert len(kde_files) > 0


class TestPipelineMoran:
    """集成测试：Moran 步骤。"""

    def test_moran_produces_output(self, mini_poi: pd.DataFrame, tmp_path: Path) -> None:
        df = make_grid(mini_poi)
        step3_moran(df)
        assert (tmp_path / "moran_summary.json").exists()
        assert (tmp_path / "moran_local_grid.csv").exists()


class TestPipelineDbscan:
    """集成测试：DBSCAN 步骤。"""

    def test_dbscan_produces_output(self, mini_poi: pd.DataFrame, tmp_path: Path) -> None:
        df = make_grid(mini_poi)
        step4_dbscan(df)
        assert (tmp_path / "dbscan_clusters.csv").exists()
        assert (tmp_path / "dbscan_labeled.csv").exists()
        assert (tmp_path / "dbscan_sensitivity.csv").exists()


class TestPipelineEndToEnd:
    """端到端集成测试：验证完整流程。"""

    def test_full_pipeline(self, mini_poi: pd.DataFrame, tmp_path: Path) -> None:
        df = make_grid(mini_poi)

        step2_kde(df)
        step3_moran(df)
        step4_dbscan(df)

        clusters_file = tmp_path / "dbscan_clusters.csv"
        if clusters_file.exists():
            clusters = pd.read_csv(clusters_file)
            if not clusters.empty:
                labeled = pd.read_csv(tmp_path / "dbscan_labeled.csv")
                for col in ["cluster", "cat"]:
                    assert col in labeled.columns

        moran_file = tmp_path / "moran_summary.json"
        if moran_file.exists():
            moran_data = json.loads(moran_file.read_text(encoding="utf-8"))
            assert "global_moran" in moran_data
            assert "local_summary" in moran_data
