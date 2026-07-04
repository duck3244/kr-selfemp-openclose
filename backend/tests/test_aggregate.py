"""집계(aggregate) 실데이터 로더·랭킹 테스트 — M2a.

golmok 픽스처는 실제 OA-15577(점포-상권) 스키마(개업_율/폐업_률/프랜차이즈_점포_수,
생존율 無). nts100 픽스처는 국세청 100대(생존율 有).
"""

from pathlib import Path

import pandas as pd
import pytest

from src.analysis import aggregate_top10
from src.data import aggregate_to_industry, load_aggregate

FIX = Path(__file__).parent / "fixtures"
GOLMOK = FIX / "golmok_sample.csv"
NTS100 = FIX / "nts100_newbiz_sample.csv"
NTS_SURVIVAL = FIX / "nts_survival_sample.csv"


@pytest.fixture(scope="module")
def raw():
    return load_aggregate(GOLMOK, profile="golmok")


def test_golmok_maps_real_columns(raw):
    # OA-15577 실제 컬럼이 정규 스키마로 매핑된다(개업_율/폐업_률/프랜차이즈/유사업종).
    for col in ("industry", "store_count", "closure_rate", "opening_rate",
                "franchise_count", "similar_count"):
        assert col in raw.columns
    # OA-15577엔 생존율 없음 → 매핑 결과에도 없어야 한다.
    assert "survival_3y" not in raw.columns
    assert len(raw) == 12


def test_golmok_opening_rate_yul_spelling(raw):
    # '개업_율'(율) 표기를 정확히 흡수.
    assert raw["opening_rate"].notna().all()
    assert raw["opening_rate"].between(0, 100).all()


def test_franchise_share_derived(raw):
    # 프랜차이즈_점포_수 / 점포_수.
    assert "franchise_share" in raw.columns
    row = raw[(raw["industry"] == "편의점")].iloc[0]
    assert row["franchise_share"] == pytest.approx(row["franchise_count"] / row["store_count"])


def test_category_backfilled_from_prior(raw):
    han = raw.loc[raw["industry"] == "한식음식점", "category"].iloc[0]
    assert han == "음식"


def test_aggregate_counts_summed_rates_weighted(raw):
    summary = aggregate_to_industry(raw)
    assert summary["industry"].nunique() == len(summary) == 6
    # 개수는 합산.
    han = summary[summary["industry"] == "한식음식점"].iloc[0]
    assert han["store_count"] == 120 + 95 + 60
    assert han["franchise_count"] == 18 + 12 + 9
    # franchise_share는 합산 개수에서 재계산.
    assert han["franchise_share"] == pytest.approx(39 / 275, abs=1e-3)
    # 폐업률은 store_count 가중평균 → 구성값 사이.
    assert 8.0 <= han["closure_rate"] <= 10.5


def test_top10_by_closure_rate(raw):
    summary = aggregate_to_industry(raw)
    worst = aggregate_top10(summary, "closure_rate", n=3, ascending=False)
    assert list(worst["rank"]) == [1, 2, 3]
    # 주점이 폐업률 최상위.
    assert worst.iloc[0]["industry"] == "주점"


def test_top10_by_franchise_share(raw):
    summary = aggregate_to_industry(raw)
    top_fr = aggregate_top10(summary, "franchise_share", n=2, ascending=False)
    # 편의점이 프랜차이즈 비중 최상위.
    assert top_fr.iloc[0]["industry"] == "편의점"


# ── nts100(국세청 신규사업자, wide 피벗) ──────────────────────
def test_nts100_wide_store_count_summed():
    # 업종(행)×시도(열) wide → store_count = 시도열 합(업종코드는 제외).
    raw = load_aggregate(NTS100, profile="nts100")
    assert {"industry", "store_count"} <= set(raw.columns)
    assert "survival_3y" not in raw.columns  # 신규사업자 파일엔 생존율 없음.
    han = raw[raw["industry"] == "한식음식점"].iloc[0]
    assert han["store_count"] == 1200 + 640 + 300 + 280  # 업종코드 제외 합.


def test_nts100_top_entry_volume():
    raw = load_aggregate(NTS100, profile="nts100")
    summary = aggregate_to_industry(raw)
    top = aggregate_top10(summary, "store_count", n=2, ascending=False)
    assert top.iloc[0]["industry"] == "통신판매업"  # 진입 최다.


# ── nts_survival(국세청 생존율 별도 파일) ─────────────────────
def test_nts_survival_normalized():
    raw = load_aggregate(NTS_SURVIVAL, profile="nts_survival")
    assert {"industry", "survival_3y", "survival_1y"} <= set(raw.columns)
    assert raw["survival_3y"].between(0, 1).all()  # 46.0 → 0.46.
    han = raw[raw["industry"] == "한식음식점"].iloc[0]
    assert han["survival_3y"] == pytest.approx(0.46)


def test_nts_survival_ranking():
    raw = load_aggregate(NTS_SURVIVAL, profile="nts_survival")
    summary = aggregate_to_industry(raw)
    worst = aggregate_top10(summary, "survival_3y", n=3, ascending=True)
    assert worst.iloc[0]["industry"] == "주점"  # 3년 생존율 최하위.


# ── nicebizmap(나이스비즈맵 행정동×업종×월 추정매출) ──────────
NICEBIZMAP = FIX / "nicebizmap_sample.csv"


def test_nicebizmap_maps_sales_columns():
    raw = load_aggregate(NICEBIZMAP, profile="nicebizmap")
    for col in ("industry", "store_count", "sales_amount", "sales_count", "avg_ticket"):
        assert col in raw.columns
    # NICE 상권정보는 매출/수요 신호 → 폐업/생존 없음.
    assert "closure_rate" not in raw.columns
    assert "survival_3y" not in raw.columns


def test_nicebizmap_sales_summed_across_dong():
    raw = load_aggregate(NICEBIZMAP, profile="nicebizmap")
    summary = aggregate_to_industry(raw)
    # 편의점 추정매출 = 역삼1동 900M + 서교동 850M.
    conv = summary[summary["industry"] == "편의점"].iloc[0]
    assert conv["sales_amount"] == 900_000_000 + 850_000_000
    assert conv["store_count"] == 45


def test_nicebizmap_avg_ticket_recomputed():
    raw = load_aggregate(NICEBIZMAP, profile="nicebizmap")
    summary = aggregate_to_industry(raw)
    han = summary[summary["industry"] == "한식음식점"].iloc[0]
    # 합산 매출/건수로 재계산: 1.5B / 190,000.
    assert han["avg_ticket"] == pytest.approx(1_500_000_000 / 190_000, abs=1.0)


def test_nicebizmap_top_by_sales_and_stores():
    raw = load_aggregate(NICEBIZMAP, profile="nicebizmap")
    summary = aggregate_to_industry(raw)
    assert aggregate_top10(summary, "sales_amount", n=1, ascending=False).iloc[0][
        "industry"] == "편의점"  # 추정매출 최상위.
    assert aggregate_top10(summary, "store_count", n=1, ascending=False).iloc[0][
        "industry"] == "한식음식점"  # 점포수 최다.


def test_unknown_profile_raises():
    with pytest.raises(ValueError):
        load_aggregate(GOLMOK, profile="nonexistent")


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        load_aggregate("does/not/exist.csv", profile="golmok")


def test_aggregate_top10_bad_metric():
    df = pd.DataFrame({"industry": ["a"], "closure_rate": [0.1]})
    with pytest.raises(ValueError):
        aggregate_top10(df, metric="survival_3y")
