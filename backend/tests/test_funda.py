"""DACON FUNDA 매출 어댑터 테스트 — M4."""

from pathlib import Path

import numpy as np
import pytest

from src.data import funda_to_sequences, load_funda_transactions

FIX = Path(__file__).parent / "fixtures" / "funda_sample.csv"


@pytest.fixture(scope="module")
def tx():
    return load_funda_transactions(FIX)


def test_load_normalizes(tx):
    assert {"store_id", "month", "amount", "region"} <= set(tx.columns)
    # 월 인덱스 = year*12+month.
    assert tx["month"].min() == 2019 * 12 + 1
    assert tx["amount"].dtype.kind == "f"


def test_sequences_shape_and_label(tx):
    ds = funda_to_sequences(tx, window=3, horizon=6)
    # 3개 점포 모두 호라이즌 관측 가능.
    assert ds.n == 3
    assert ds.seq.shape == (3, 3, 1)
    assert ds.feature_names == ("monthly_sales",)
    # 주점(store 1)은 2019-05 이후 거래중단 → 폐업 프록시=1, 나머지=0.
    assert ds.y.sum() == 1


def test_monthly_sales_aggregated(tx):
    ds = funda_to_sequences(tx, window=3, horizon=6)
    # 첫 점포 첫 달 매출은 양수(거래 합).
    assert (ds.seq[:, 0, 0] > 0).all()
    assert np.isfinite(ds.seq).all()


def test_horizon_guard(tx):
    with pytest.raises(ValueError, match="horizon"):
        funda_to_sequences(tx, window=6, horizon=6)


def test_missing_file():
    with pytest.raises(FileNotFoundError):
        load_funda_transactions("no/such/funda.csv")
