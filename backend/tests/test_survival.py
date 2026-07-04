"""Kaplan-Meier + Cox PH 구현 검증."""

import numpy as np
import pytest

from src.models.survival import cox_ph_fit, kaplan_meier, survival_at

_COX_COVS = [
    "rent",
    "loan_rate",
    "labor_cost",
    "local_population",
    "income_per_capita",
    "competitor_count",
]


def test_km_monotone_decreasing(panel):
    km = kaplan_meier(panel["duration_months"].to_numpy(), panel["closed"].to_numpy())
    # 생존함수는 비증가.
    assert np.all(np.diff(km.survival) <= 1e-12)
    assert km.survival[0] == 1.0
    assert 0.0 <= km.survival[-1] <= 1.0


def test_km_no_events():
    # 전부 절단 → S(t)는 1로 유지.
    d = np.array([10.0, 20.0, 30.0])
    e = np.array([False, False, False])
    km = kaplan_meier(d, e)
    assert np.allclose(km.survival, 1.0)


def test_km_all_events_known_value():
    # 시점 1,2,3에서 각 1건씩 폐업(n=3) → S(1)=2/3, S(2)=1/3, S(3)=0.
    d = np.array([1.0, 2.0, 3.0])
    e = np.array([True, True, True])
    km = kaplan_meier(d, e)
    assert np.isclose(survival_at(km, 1.0), 2 / 3)
    assert np.isclose(survival_at(km, 2.0), 1 / 3)
    assert np.isclose(survival_at(km, 3.0), 0.0)


def test_survival_at_before_first_event():
    km = kaplan_meier(np.array([5.0]), np.array([True]))
    assert survival_at(km, 0.0) == 1.0


def test_empty_input():
    km = kaplan_meier(np.array([]), np.array([]))
    assert survival_at(km, 10.0) == 1.0


def test_cox_recovers_synthetic_signs(panel):
    # 합성 패널은 한국은행 Cox 방향성으로 위험을 생성 → 부호를 복원해야 한다.
    x = panel[_COX_COVS].to_numpy(dtype=float)
    res = cox_ph_fit(
        panel["duration_months"].to_numpy(),
        panel["closed"].to_numpy(),
        x,
        covariates=_COX_COVS,
    )
    coef = dict(zip(res.covariates, res.coef, strict=True))
    # 강한 신호 공변량: 비용(임대료·금리) ↑위험(coef>0), 수요(인구·소득) ↓위험(coef<0).
    assert coef["rent"] > 0
    assert coef["loan_rate"] > 0
    assert coef["income_per_capita"] < 0
    assert coef["local_population"] < 0
    # hazard_ratio = exp(coef), 차원 정합.
    assert np.allclose(res.hazard_ratio, np.exp(res.coef))
    assert res.n_events > 0


def test_cox_two_group_hazard_ratio():
    # 단일 이진 공변량 + 무절단. 군별로 위험이 뚜렷이 다르면 HR 부호가 일관.
    rng = np.random.default_rng(0)
    n = 400
    g = np.r_[np.zeros(n // 2), np.ones(n // 2)]
    # 그룹1의 위험을 높임 → 더 짧은 생존(작은 duration).
    base = rng.exponential(scale=np.where(g == 1, 5.0, 15.0))
    res = cox_ph_fit(base, np.ones(n), g.reshape(-1, 1), covariates=["grp"])
    assert res.hazard_ratio[0] > 1.0  # 그룹1 위험비 > 1
    assert res.z[0] > 1.96  # 유의


def test_cox_no_events_raises():
    with pytest.raises(ValueError, match="이벤트"):
        cox_ph_fit(np.array([1.0, 2.0]), np.array([0.0, 0.0]),
                   np.array([[1.0], [2.0]]))
