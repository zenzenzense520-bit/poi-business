"""pytest 配置和共享 fixtures。"""

from __future__ import annotations

import pandas as pd
import pytest


@pytest.fixture
def sample_poi() -> pd.DataFrame:
    """创建用于测试的小型 POI 数据集。"""
    return pd.DataFrame({
        "id": range(100),
        "name": [f"POI_{i}" for i in range(100)],
        "typecode": ["050000"] * 30 + ["060000"] * 25 + ["080000"] * 15 +
                    ["090000"] * 12 + ["100000"] * 10 + ["160000"] * 5 + ["170000"] * 3,
        "lon": [116.4 + (i % 10) * 0.01 for i in range(100)],
        "lat": [39.9 + (i // 10) * 0.01 for i in range(100)],
        "adname": ["朝阳区"] * 100,
    })


@pytest.fixture
def sample_grid_poi(sample_poi: pd.DataFrame) -> pd.DataFrame:
    """创建已网格化的 POI 数据集。"""
    from poi_business.analysis_modules.utils import make_grid
    return make_grid(sample_poi)
