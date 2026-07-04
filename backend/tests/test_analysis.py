"""Top10 / 유형 분해 검증."""

import pytest

from src.analysis import industry_summary, top10, typology_breakdown


def test_industry_summary_columns(panel):
    s = industry_summary(panel)
    assert {"industry", "store_count", "closure_rate", "survival_3y",
            "avg_operating_months"}.issubset(s.columns)
    assert (s["closure_rate"].between(0, 1)).all()
    assert (s["survival_3y"].between(0, 1)).all()


def test_top10_length_and_rank(panel):
    t = top10(panel, metric="closure_rate", n=5)
    assert len(t) == 5
    assert list(t["rank"]) == [1, 2, 3, 4, 5]
    # 내림차순 정렬 확인.
    assert t["closure_rate"].is_monotonic_decreasing


def test_top10_survival_ascending(panel):
    t = top10(panel, metric="survival_3y", n=5, ascending=True)
    assert t["survival_3y"].is_monotonic_increasing


def test_top10_invalid_metric(panel):
    with pytest.raises(ValueError):
        top10(panel, metric="nonexistent")


def test_typology_franchise(panel):
    b = typology_breakdown(panel, by="is_franchise")
    assert len(b) == 2
    assert {"closure_rate", "survival_3y", "n"}.issubset(b.columns)


def test_typology_invalid_column(panel):
    with pytest.raises(ValueError):
        typology_breakdown(panel, by="not_a_col")
