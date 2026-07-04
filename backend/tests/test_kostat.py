"""통계청 기업생멸행정통계(KOSIS) 어댑터 테스트 — item×year 구조."""

from pathlib import Path

import pytest

from src.analysis import aggregate_top10
from src.data import aggregate_to_industry, load_aggregate, load_business_demography

FIX = Path(__file__).parent / "fixtures" / "kostat_demography_sample.csv"


def test_item_year_pivot_latest_year():
    # 항목(행)×연도(열) → 산업 단위 tidy. year 미지정 시 최신(2023) 선택.
    df = load_business_demography(FIX)
    assert set(df["industry"]) == {"도매 및 소매업", "숙박 및 음식점업", "전기, 가스, 증기업"}
    sosomae = df[df["industry"] == "도매 및 소매업"].iloc[0]
    # 신생→opening, 소멸→closure 매핑 + 콤마 제거.
    assert int(sosomae["store_count"]) == 1_210_000   # 활동기업수 2023.
    assert int(sosomae["closure_count"]) == 160_000   # 소멸기업수 2023.
    assert sosomae["closure_rate"] == pytest.approx(13.2)  # 소멸률 %.


def test_survival_normalized():
    df = load_business_demography(FIX)
    assert df["survival_3y"].between(0, 1).all()
    sukbak = df[df["industry"] == "숙박 및 음식점업"].iloc[0]
    assert sukbak["survival_3y"] == pytest.approx(0.364)  # 36.4% → 0.364(2023).


def test_select_specific_year():
    df = load_business_demography(FIX, year=2022)
    sukbak = df[df["industry"] == "숙박 및 음식점업"].iloc[0]
    assert sukbak["survival_3y"] == pytest.approx(0.38)  # 2022 코호트.


def test_quoted_industry_with_comma():
    # 따옴표로 감싼 '전기, 가스, 증기업'(쉼표 포함)도 단일 산업으로 처리.
    df = load_business_demography(FIX)
    elec = df[df["industry"] == "전기, 가스, 증기업"].iloc[0]
    assert elec["survival_1y"] == pytest.approx(0.88)


def test_via_load_aggregate_profile():
    # load_aggregate(profile='kostat')로도 동일 동작.
    df = load_aggregate(FIX, profile="kostat")
    summary = aggregate_to_industry(df)
    # 소멸률(=closure_rate) 최고 = 숙박음식.
    worst = aggregate_top10(summary, "closure_rate", n=1, ascending=False)
    assert worst.iloc[0]["industry"] == "숙박 및 음식점업"
    # 생존율 최저도 숙박음식.
    low_surv = aggregate_top10(summary, "survival_3y", n=1, ascending=True)
    assert low_surv.iloc[0]["industry"] == "숙박 및 음식점업"


def test_year_not_available():
    with pytest.raises(ValueError, match="연도"):
        load_business_demography(FIX, year=1999)


def test_missing_file():
    with pytest.raises(FileNotFoundError):
        load_business_demography("no/such/kostat.csv")
