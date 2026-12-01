"""测试商圈评级模块。"""

from __future__ import annotations

import pandas as pd
import pytest

from poi_business.rating import _percentile_score, rate_clusters


class TestPercentileScore:
    """测试分位排名函数。"""

    def test_returns_series(self) -> None:
        values = pd.Series([1, 2, 3, 4, 5])
        result = _percentile_score(values)
        assert isinstance(result, pd.Series)

    def test_values_between_0_and_100(self) -> None:
        values = pd.Series([10, 20, 30, 40, 50])
        result = _percentile_score(values)
        assert result.min() >= 0
        assert result.max() <= 100

    def test_single_value_returns_50(self) -> None:
        values = pd.Series([5, 5, 5])
        result = _percentile_score(values)
        assert all(result == 50.0)

    def test_monotonic_increasing(self) -> None:
        values = pd.Series([1, 2, 3, 4, 5])
        result = _percentile_score(values)
        assert result.is_monotonic_increasing


class TestRateClusters:
    """测试商圈评级函数。"""

    @pytest.fixture
    def sample_clusters(self) -> pd.DataFrame:
        return pd.DataFrame({
            "cluster_id": range(5),
            "n_points": [100, 80, 60, 40, 20],
            "lon_mean": [116.4, 116.41, 116.42, 116.43, 116.44],
            "lat_mean": [39.9, 39.91, 39.92, 39.93, 39.94],
            "radius_m": [500, 600, 700, 800, 900],
            "dominant_type": ["05", "06", "08", "09", "10"],
            "dominant_name": ["餐饮", "购物", "体育", "医疗", "住宿"],
            "category_count": [3, 4, 2, 5, 1],
        })

    def test_adds_score_column(self, sample_clusters: pd.DataFrame) -> None:
        result = rate_clusters(sample_clusters)
        assert "score" in result.columns

    def test_adds_grade_column(self, sample_clusters: pd.DataFrame) -> None:
        result = rate_clusters(sample_clusters)
        assert "grade" in result.columns

    def test_grades_are_abcde(self, sample_clusters: pd.DataFrame) -> None:
        result = rate_clusters(sample_clusters)
        valid_grades = {"A", "B", "C", "D", "E"}
        assert set(result["grade"].unique()).issubset(valid_grades)

    def test_scores_between_0_and_100(self, sample_clusters: pd.DataFrame) -> None:
        result = rate_clusters(sample_clusters)
        assert result["score"].min() >= 0
        assert result["score"].max() <= 100

    def test_sorted_by_score_desc(self, sample_clusters: pd.DataFrame) -> None:
        result = rate_clusters(sample_clusters)
        assert result["score"].is_monotonic_decreasing
