"""행안부 인허가데이터(LOCALDATA) 어댑터 테스트 — 직접 이벤트 패널."""

from pathlib import Path

import pytest

from src.analysis import industry_summary, typology_breakdown
from src.data import load_localdata

FIX = Path(__file__).parent / "fixtures" / "localdata_sample.csv"


@pytest.fixture(scope="module")
def panel():
    return load_localdata(FIX, observation_end="2020-01-01")


def test_panel_columns(panel):
    for col in ("store_id", "industry", "region", "open_date", "close_date",
                "duration_months", "closed"):
        assert col in panel.columns
    assert len(panel) == 8


def test_closed_from_state_and_date(panel):
    # 폐업일자/영업상태명 '폐업' → closed. 8건 중 4건 폐업.
    assert panel["closed"].sum() == 4
    m1 = panel[panel["store_id"] == "M0001"].iloc[0]
    assert bool(m1["closed"])


def test_duration_open_to_close(panel):
    # M0001: 2015-03-10 → 2018-06-20 ≈ 39.3개월.
    m1 = panel[panel["store_id"] == "M0001"].iloc[0]
    assert m1["duration_months"] == pytest.approx(39.3, abs=0.5)


def test_censored_uses_observation_end(panel):
    # M0002(영업): 2016-01-05 → 관측종료 2020-01-01 ≈ 48개월, 미폐업.
    m2 = panel[panel["store_id"] == "M0002"].iloc[0]
    assert not bool(m2["closed"])
    assert m2["duration_months"] == pytest.approx(48.0, abs=1.0)


def test_date_format_yyyymmdd(panel):
    # M0003 폐업일자가 'YYYYMMDD'(20170815)로 들어와도 파싱.
    m3 = panel[panel["store_id"] == "M0003"].iloc[0]
    assert bool(m3["closed"])
    assert m3["duration_months"] > 0


def test_region_extracted_from_address(panel):
    # 도로명주소에서 시군구 추출.
    assert set(panel["region"]) == {"강남구", "마포구", "종로구"}


def test_feeds_analysis_layer(panel):
    # 인허가 패널이 KM 기반 industry_summary·typology와 호환.
    summary = industry_summary(panel)
    assert {"industry", "survival_3y", "closure_rate"} <= set(summary.columns)
    tb = typology_breakdown(panel, by="region")
    assert len(tb) == 3


def test_missing_file():
    with pytest.raises(FileNotFoundError):
        load_localdata("no/such/localdata.csv")
