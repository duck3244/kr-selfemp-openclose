"""모델 비교 하베스트 — M3b.

동일 시계열 데이터(SequenceDataset) 위에서 Cox(생존회귀) · GBM(요약피처 분류) ·
LSTM(궤적 표현학습)을 같은 train/test 분할로 적합하고 폐업 식별력(AUC/PR-AUC)을
한 표로 비교한다. 조사 미해결질문 Q2(세 방법 직접 비교)에 대한 실행 가능한 답.

공정성: 세 모델 모두 동일 train/test 인덱스. GBM·Cox는 궤적 요약(mean/last/std/slope)+
정적공변량을, LSTM은 원궤적+정적공변량을 입력으로 받는다(피처엔지니어링 vs 표현학습).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split

from ..models.survival import cox_ph_fit

# Cox/GBM 공용 표 피처(요약 + 정적공변량).
_COX_FEATURES = ("comp_mean", "comp_slope", "rent", "income_per_capita",
                 "local_population")


def compare_sequence_models(dataset, test_size: float = 0.25, seed: int = 42) -> pd.DataFrame:
    """Cox vs GBM vs LSTM 폐업 식별력 비교표 반환(AUC/PR-AUC).

    Cox는 dataset.duration이 있을 때만 포함. LSTM은 torch 미설치 시 자동 제외.
    """
    summary = dataset.summary()
    y = dataset.y
    idx = np.arange(dataset.n)
    tr, te = train_test_split(idx, test_size=test_size, random_state=seed, stratify=y)
    rows: list[dict] = []

    # GBM — 요약피처 분류.
    gbm = HistGradientBoostingClassifier(
        max_iter=200, learning_rate=0.05, class_weight="balanced", random_state=seed
    )
    gbm.fit(summary.iloc[tr], y[tr])
    p_gbm = gbm.predict_proba(summary.iloc[te])[:, 1]
    rows.append(_score("GBM(summary)", y[te], p_gbm))

    # Cox — 요약 공변량 생존회귀 → 위험점수로 순위.
    if dataset.duration is not None:
        cov = [c for c in _COX_FEATURES if c in summary.columns]
        res = cox_ph_fit(
            dataset.duration[tr], y[tr], summary.iloc[tr][cov].to_numpy(float),
            covariates=cov,
        )
        risk = summary.iloc[te][cov].to_numpy(float) @ res.coef  # 로그위험 = 순위점수.
        rows.append(_score("Cox(survival)", y[te], risk, is_prob=False))

    # LSTM — 원궤적 표현학습(torch 있을 때만).
    try:
        from ..models.sequence import LSTMClosureModel

        model = LSTMClosureModel(seed=seed).fit(
            dataset.seq[tr], dataset.static.iloc[tr], y[tr]
        )
        p_lstm = model.predict_proba(dataset.seq[te], dataset.static.iloc[te])
        rows.append(_score("LSTM(sequence)", y[te], p_lstm))
    except ImportError:
        rows.append({"model": "LSTM(sequence)", "roc_auc": float("nan"),
                     "pr_auc": float("nan"), "note": "torch 미설치"})

    return pd.DataFrame(rows)


def _score(name: str, y_true, score, is_prob: bool = True) -> dict:
    auc = float(roc_auc_score(y_true, score))
    # PR-AUC는 확률 스케일이 필요 → 순위점수(Cox)는 PR-AUC 생략(NaN).
    pr = float(average_precision_score(y_true, score)) if is_prob else float("nan")
    return {"model": name, "roc_auc": round(auc, 4), "pr_auc": round(pr, 4)}
