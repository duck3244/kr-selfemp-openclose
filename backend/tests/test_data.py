"""합성 데이터 생성기 검증."""

import pytest

from src.data import (
    CLOSURE_REASONS,
    FOUNDING_TYPES,
    INDUSTRIES,
    MOTIVE_TYPES,
    generate_synthetic_panel,
    load_real_panel,
)

EXPECTED_COLS = {
    "store_id", "industry", "category", "region", "founding_type",
    "motive_type", "is_franchise", "rent", "loan_rate", "labor_cost",
    "local_population", "income_per_capita", "competitor_count",
    "duration_months", "closed", "closure_reason",
}


def test_panel_schema(panel):
    assert EXPECTED_COLS.issubset(panel.columns)
    assert len(panel) == 1500
    assert panel["store_id"].is_unique


def test_value_domains(panel):
    assert set(panel["industry"].unique()).issubset(INDUSTRIES)
    assert set(panel["founding_type"].unique()).issubset(set(FOUNDING_TYPES))
    assert set(panel["motive_type"].unique()).issubset(set(MOTIVE_TYPES))


def test_duration_window_and_event(panel):
    assert panel["duration_months"].min() >= 0
    assert panel["duration_months"].max() <= 60.0
    # 폐업한 경우에만 사유가 존재해야 한다.
    assert panel.loc[panel["closed"], "closure_reason"].notna().all()
    assert panel.loc[~panel["closed"], "closure_reason"].isna().all()
    assert set(panel.loc[panel["closed"], "closure_reason"]).issubset(set(CLOSURE_REASONS))


def test_reproducible():
    a = generate_synthetic_panel(n=200, seed=1)
    b = generate_synthetic_panel(n=200, seed=1)
    assert a.equals(b)


def test_franchise_lower_closure(panel):
    """프랜차이즈는 설계상 위험계수가 낮아 폐업률이 더 낮아야 한다."""
    fr = panel.loc[panel["is_franchise"], "closed"].mean()
    indep = panel.loc[~panel["is_franchise"], "closed"].mean()
    assert fr < indep


def test_load_real_missing_path():
    with pytest.raises(FileNotFoundError):
        load_real_panel("/nonexistent/panel.parquet")
