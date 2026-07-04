"""평가 지표 — 불균형 분류 + 생존 순위 일치도."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


def classification_report_dict(
    y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5
) -> dict[str, float]:
    """확률 예측에 대한 요약 지표(불균형 폐업예측에 적합한 AUC/PR-AUC 포함)."""
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    y_pred = (y_prob >= threshold).astype(int)
    return {
        "roc_auc": float(roc_auc_score(y_true, y_prob)),
        "pr_auc": float(average_precision_score(y_true, y_prob)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
    }


def concordance_proxy(
    durations: np.ndarray, events: np.ndarray, risk_scores: np.ndarray
) -> float:
    """간이 일치도(C-index 근사) — 위험점수와 생존기간의 순위 일치율.

    비절단 i와 (생존기간이 더 긴) j 쌍에 대해 risk_i > risk_j 이면 일치.
    lifelines 없이 Cox/분류 위험점수의 식별력을 점검하는 용도.
    """
    durations = np.asarray(durations, dtype=float)
    events = np.asarray(events).astype(bool)
    risk = np.asarray(risk_scores, dtype=float)
    n = len(durations)
    concordant = 0.0
    comparable = 0.0
    for i in range(n):
        if not events[i]:
            continue
        for j in range(n):
            if durations[j] > durations[i]:
                comparable += 1
                if risk[i] > risk[j]:
                    concordant += 1
                elif risk[i] == risk[j]:
                    concordant += 0.5
    return float(concordant / comparable) if comparable > 0 else float("nan")
