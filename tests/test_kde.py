"""测试 KDE 核密度估计模块。"""

from __future__ import annotations

import pandas as pd
import pytest

from poi_business.analysis_modules.kde import step2_kde


@pytest.fixture
def kde_input(sample_grid_poi: pd.DataFrame) -> pd.DataFrame:
    df = sample_grid_poi.copy()
    df["cat"] = df["typecode"].str[:2]
    return df


class TestStep2Kde:
    """测试 KDE 步骤输出。"""

    def test_writes_kde_csv(self, kde_input: pd.DataFrame, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr("poi_business.analysis_modules.kde.OUT_DIR", tmp_path)
        step2_kde(kde_input)
        outputs = list(tmp_path.glob("kde_*.csv"))
        assert outputs, "应至少输出一个大类的 KDE 结果"

    def test_kde_csv_has_density_column(self, kde_input: pd.DataFrame, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr("poi_business.analysis_modules.kde.OUT_DIR", tmp_path)
        step2_kde(kde_input)
        sample = pd.read_csv(next(tmp_path.glob("kde_*.csv")))
        assert {"gx_lon", "gy_lat", "density", "count"}.issubset(sample.columns)
