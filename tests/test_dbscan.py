"""测试 DBSCAN 商圈聚类模块。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from poi_business.analysis_modules.dbscan import cluster_points, project_coordinates


class TestProjectCoordinates:
    """测试坐标投影函数。"""

    def test_returns_numpy_array(self, sample_poi: pd.DataFrame) -> None:
        result = project_coordinates(sample_poi)
        assert isinstance(result, np.ndarray)

    def test_shape_matches_input(self, sample_poi: pd.DataFrame) -> None:
        result = project_coordinates(sample_poi)
        assert result.shape == (len(sample_poi), 2)

    def test_coordinates_are_meters(self, sample_poi: pd.DataFrame) -> None:
        result = project_coordinates(sample_poi)
        assert result[:, 0].std() > 0
        assert result[:, 1].std() > 0


class TestClusterPoints:
    """测试 DBSCAN 聚类函数。"""

    def test_returns_two_dataframes(self, sample_grid_poi: pd.DataFrame) -> None:
        clusters, labeled = cluster_points(sample_grid_poi)
        assert isinstance(clusters, pd.DataFrame)
        assert isinstance(labeled, pd.DataFrame)

    def test_labeled_has_cluster_column(self, sample_grid_poi: pd.DataFrame) -> None:
        _, labeled = cluster_points(sample_grid_poi)
        assert "cluster" in labeled.columns

    def test_clusters_has_expected_columns(self, sample_grid_poi: pd.DataFrame) -> None:
        clusters, _ = cluster_points(sample_grid_poi)
        expected = {"cluster_id", "n_points", "lon_mean", "lat_mean", "radius_m"}
        assert expected.issubset(clusters.columns)

    def test_noise_points_labeled_negative(self, sample_grid_poi: pd.DataFrame) -> None:
        _, labeled = cluster_points(sample_grid_poi, eps_m=100, min_samples=50)
        assert (labeled["cluster"] == -1).any()

    def test_custom_params(self, sample_grid_poi: pd.DataFrame) -> None:
        clusters, labeled = cluster_points(sample_grid_poi, eps_m=500, min_samples=10)
        assert len(clusters) >= 0
        assert len(labeled) == len(sample_grid_poi)
