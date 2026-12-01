"""测试 Moran's I 空间自相关模块。"""

from __future__ import annotations

import json

import pandas as pd
import pytest

from poi_business.analysis_modules.moran import step3_moran


@pytest.fixture
def moran_input(sample_grid_poi: pd.DataFrame) -> pd.DataFrame:
    df = sample_grid_poi.copy()
    df["cat"] = df["typecode"].str[:2]
    return df


class TestStep3Moran:
    """测试 Moran 步骤输出。"""

    def test_writes_summary_json(self, moran_input: pd.DataFrame, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr("poi_business.analysis_modules.moran.OUT_DIR", tmp_path)
        step3_moran(moran_input)
        summary_path = tmp_path / "moran_summary.json"
        assert summary_path.exists()

    def test_summary_contains_global_moran(self, moran_input: pd.DataFrame, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr("poi_business.analysis_modules.moran.OUT_DIR", tmp_path)
        step3_moran(moran_input)
        summary = json.loads((tmp_path / "moran_summary.json").read_text(encoding="utf-8"))
        assert "global_moran" in summary
        assert "I" in summary["global_moran"]
        assert "p_value" in summary["global_moran"]

    def test_writes_local_grid_csv(self, moran_input: pd.DataFrame, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr("poi_business.analysis_modules.moran.OUT_DIR", tmp_path)
        step3_moran(moran_input)
        local = pd.read_csv(tmp_path / "moran_local_grid.csv")
        assert {"lisa", "lisa_p", "lisa_q", "total"}.issubset(local.columns)
