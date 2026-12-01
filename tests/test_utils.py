"""测试分析工具模块。"""

from __future__ import annotations

import pandas as pd
import pytest

from poi_business.analysis_modules.utils import CATEGORIES, make_grid


class TestCategories:
    """测试 CATEGORIES 常量。"""

    def test_has_seven_categories(self) -> None:
        assert len(CATEGORIES) == 7

    def test_contains_expected_codes(self) -> None:
        expected = {"05", "06", "08", "09", "10", "16", "17"}
        assert set(CATEGORIES.keys()) == expected


class TestMakeGrid:
    """测试网格化函数。"""

    def test_adds_grid_columns(self, sample_poi: pd.DataFrame) -> None:
        result = make_grid(sample_poi)
        assert "gx" in result.columns
        assert "gy" in result.columns
        assert "gx_lon" in result.columns
        assert "gy_lat" in result.columns

    def test_preserves_row_count(self, sample_poi: pd.DataFrame) -> None:
        result = make_grid(sample_poi)
        assert len(result) == len(sample_poi)

    def test_grid_coords_are_center(self, sample_poi: pd.DataFrame) -> None:
        result = make_grid(sample_poi, step=0.01)
        assert all(result["gx_lon"] > result["lon"] - 0.01)
        assert all(result["gx_lon"] < result["lon"] + 0.01)

    def test_custom_step(self, sample_poi: pd.DataFrame) -> None:
        result = make_grid(sample_poi, step=0.001)
        n_grids = result.groupby(["gx", "gy"]).ngroups
        assert n_grids > 0
