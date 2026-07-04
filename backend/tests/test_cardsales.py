"""카드사·캐시노트 매출 어댑터 테스트."""

from pathlib import Path

import pytest

from src.data import funda_to_sequences, load_card_sales

FIX = Path(__file__).parent / "fixtures"
CARD = FIX / "card_sample.csv"
CASHNOTE = FIX / "cashnote_sample.csv"


def test_card_autodetect_and_normalize():
    df = load_card_sales(CARD)  # source="auto"
    assert {"store_id", "month", "amount", "region", "business"} <= set(df.columns)
    assert df["store_id"].nunique() == 3
    # 월집계 YYYYMM → 절대 월 인덱스.
    assert df["month"].min() == 2024 * 12 + 1
    # 시군구·업종 흡수.
    assert set(df["region"]) == {"강남구", "마포구", "종로구"}


def test_card_cancel_netting():
    df = load_card_sales(CARD, source="card")
    # M0001 2024-01: 매출 1,000,000 − 취소 200,000 = 순매출 800,000.
    row = df[(df["store_id"] == "M0001") & (df["month"] == 2024 * 12 + 1)]
    assert row["amount"].iloc[0] == pytest.approx(800_000.0)


def test_card_to_sequences_closure_proxy():
    df = load_card_sales(CARD)
    ds = funda_to_sequences(df, window=3, horizon=6)
    assert ds.n == 3
    assert ds.seq.shape == (3, 3, 1)
    # 주점(M0002)은 202404 이후 매출중단 → 폐업 프록시=1, 나머지 0.
    assert ds.y.sum() == 1


def test_cashnote_autodetect_single_store():
    df = load_card_sales(CASHNOTE)  # auto → cashnote
    assert df["store_id"].nunique() == 1
    assert (df["store_id"] == "행복카페").all()
    # 일집계 YYYY-MM-DD → 월 인덱스.
    assert df["month"].min() == 2024 * 12 + 1


def test_cashnote_cancel_kind_nets_out():
    df = load_card_sales(CASHNOTE, source="cashnote")
    jan = df[df["month"] == 2024 * 12 + 1]["amount"].sum()
    # 50,000 + 30,000 − 20,000(취소) + 40,000 = 100,000.
    assert jan == pytest.approx(100_000.0)


def test_bad_source_raises():
    with pytest.raises(ValueError, match="source"):
        load_card_sales(CARD, source="nope")


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        load_card_sales("no/such/card.csv")
