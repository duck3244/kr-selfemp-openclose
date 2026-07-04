"""피처 엔지니어링 + 폐업 분류기 검증."""

import numpy as np

from src.evaluation import classification_report_dict, concordance_proxy
from src.features import build_features
from src.models import ClosureClassifier


def test_build_features_derived(panel):
    f = build_features(panel)
    assert "cost_burden_ratio" in f.columns
    assert "competition_density" in f.columns
    assert len(f) == len(panel)
    assert f["cost_burden_ratio"].notna().all()


def test_classifier_fit_predict(panel):
    clf = ClosureClassifier(backend="sklearn").fit(panel)
    p = clf.predict_proba(panel)
    assert p.shape == (len(panel),)
    assert np.all((p >= 0) & (p <= 1))


def test_classifier_evaluate_better_than_random(panel):
    clf = ClosureClassifier(backend="sklearn")
    m = clf.evaluate(panel)
    # 폐업은 설계상 확률적 성분이 크지만, Cox 결정요인 신호로 무작위(0.5)보다 높아야 한다.
    assert m["roc_auc"] > 0.55
    assert 0.0 <= m["pr_auc"] <= 1.0


def test_classification_report():
    y = np.array([0, 0, 1, 1])
    p = np.array([0.1, 0.4, 0.6, 0.9])
    r = classification_report_dict(y, p)
    assert r["roc_auc"] == 1.0
    assert set(r) == {"roc_auc", "pr_auc", "precision", "recall", "f1"}


def test_concordance_proxy_perfect():
    # 위험점수가 생존기간과 완벽히 역순 → C=1.
    dur = np.array([1.0, 2.0, 3.0])
    ev = np.array([True, True, True])
    risk = np.array([3.0, 2.0, 1.0])
    assert concordance_proxy(dur, ev, risk) == 1.0
