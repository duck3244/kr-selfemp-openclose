"""시계열 빌더 + LSTM 비교 트랙 테스트 — M3b."""

from pathlib import Path

import numpy as np
import pytest

from src.data import (
    build_sequences_from_snapshots,
    summarize_sequences,
    synthesize_sequences,
)
from src.data.aggregate import _read_table
from src.evaluation import compare_sequence_models

SNAP_DIR = Path(__file__).parent / "fixtures" / "snapshots"

torch = pytest.importorskip("torch", reason="LSTM 트랙은 torch 필요")


@pytest.fixture(scope="module")
def ds():
    # 작은 표본(빠른 LSTM 학습) — 신호는 충분히 강함.
    return synthesize_sequences(n=500, n_steps=6, seed=1)


def test_synthesize_shapes(ds):
    assert ds.seq.shape == (500, 6, 1)
    assert ds.y.shape == (500,)
    assert set(np.unique(ds.y)) <= {0, 1}
    assert ds.duration is not None and (ds.duration >= 0).all()
    assert {"rent", "income_per_capita", "local_population"} <= set(ds.static.columns)


def test_summarize_slope_sign():
    # 증가 궤적 → 양의 기울기, 감소 → 음.
    up = np.arange(5).reshape(1, 5, 1).astype(float)
    down = up[:, ::-1, :].copy()
    assert summarize_sequences(up)["comp_slope"].iloc[0] > 0
    assert summarize_sequences(down)["comp_slope"].iloc[0] < 0


def test_summary_combines_traj_and_static(ds):
    summ = ds.summary()
    assert {"comp_mean", "comp_last", "comp_std", "comp_slope", "rent"} <= set(
        summ.columns
    )
    assert len(summ) == ds.n


def test_lstm_model_predict_range(ds):
    from src.models.sequence import LSTMClosureModel

    m = LSTMClosureModel(epochs=20, seed=0).fit(
        ds.seq[:300], ds.static.iloc[:300], ds.y[:300]
    )
    p = m.predict_proba(ds.seq[300:], ds.static.iloc[300:])
    assert p.shape == (200,)
    assert ((p >= 0) & (p <= 1)).all()


def test_compare_three_models(ds):
    table = compare_sequence_models(ds, test_size=0.3, seed=0)
    models = set(table["model"])
    assert {"GBM(summary)", "Cox(survival)", "LSTM(sequence)"} == models
    # 추세 신호가 강해 세 모델 모두 무작위(0.5)보다 뚜렷이 우수.
    assert (table["roc_auc"] > 0.6).all()


def test_build_sequences_from_snapshots():
    snaps = {
        f.name[-10:-4]: _read_table(f, ("utf-8-sig", "cp949"))
        for f in sorted(SNAP_DIR.glob("*.csv"))
    }
    ds = build_sequences_from_snapshots(snaps, window=1, horizon=2)
    assert ds.seq.ndim == 3 and ds.seq.shape[1] == 1
    assert set(np.unique(ds.y)) <= {0, 1}
    assert ds.n >= 1


def test_build_sequences_horizon_guard():
    snaps = {
        f.name[-10:-4]: _read_table(f, ("utf-8-sig", "cp949"))
        for f in sorted(SNAP_DIR.glob("*.csv"))
    }
    with pytest.raises(ValueError, match="horizon"):
        build_sequences_from_snapshots(snaps, window=2, horizon=2)
