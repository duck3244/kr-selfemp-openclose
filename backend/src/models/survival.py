"""생존분석 — Kaplan-Meier(의존성 無 numpy 구현) + Cox(lifelines 선택).

조사 근거: 통계청(2021), 한국은행(2017)이 KM·Cox로 자영업 폐업을 분석.
KM은 외부 의존성 없이 구현해 파이프라인 안정성을 확보하고,
Cox 비례위험모형은 lifelines가 설치된 경우에만 사용한다.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class KMResult:
    """Kaplan-Meier 추정 결과(계단함수)."""

    times: np.ndarray  # 이벤트 발생 시점(오름차순)
    survival: np.ndarray  # 각 시점의 S(t)


def kaplan_meier(durations: np.ndarray, events: np.ndarray) -> KMResult:
    """Kaplan-Meier 생존함수 추정.

    Args:
        durations: 관측 기간(개월 등). 길이 n.
        events: 이벤트(폐업) 발생 여부(1/True=폐업, 0/False=우측절단).

    Returns:
        KMResult(times, survival).
    """
    durations = np.asarray(durations, dtype=float)
    events = np.asarray(events).astype(bool)
    if durations.shape != events.shape:
        raise ValueError("durations and events must have the same shape")
    if durations.size == 0:
        return KMResult(np.array([0.0]), np.array([1.0]))

    uniq = np.unique(durations[events]) if events.any() else np.array([])
    times = [0.0]
    surv = [1.0]
    s = 1.0
    for t in uniq:
        at_risk = int(np.sum(durations >= t))
        d = int(np.sum((durations == t) & events))
        if at_risk > 0:
            s *= 1.0 - d / at_risk
        times.append(float(t))
        surv.append(s)
    return KMResult(np.array(times), np.array(surv))


def survival_at(km: KMResult, t: float) -> float:
    """시점 t에서의 생존확률 S(t)(계단함수, 직전 시점값 사용)."""
    idx = np.searchsorted(km.times, t, side="right") - 1
    idx = max(0, min(idx, len(km.survival) - 1))
    return float(km.survival[idx])


@dataclass(frozen=True)
class CoxResult:
    """Cox 비례위험모형 적합 결과(Breslow 동률 처리)."""

    covariates: list[str]
    coef: np.ndarray  # log hazard ratio (원 단위)
    hazard_ratio: np.ndarray  # exp(coef)
    se: np.ndarray  # 표준오차
    z: np.ndarray  # Wald z = coef/se
    log_likelihood: float
    n: int
    n_events: int

    def summary(self) -> pd.DataFrame:  # noqa: F821
        import pandas as pd

        return pd.DataFrame(
            {
                "covariate": self.covariates,
                "coef": np.round(self.coef, 4),
                "hazard_ratio": np.round(self.hazard_ratio, 4),
                "se": np.round(self.se, 4),
                "z": np.round(self.z, 3),
            }
        )


def cox_ph_fit(
    durations: np.ndarray,
    events: np.ndarray,
    x: np.ndarray,
    covariates: list[str] | None = None,
    max_iter: int = 50,
    tol: float = 1e-7,
) -> CoxResult:
    """Cox 비례위험모형 — Breslow 부분우도 + Newton-Raphson(의존성 없음).

    KM과 동일한 무의존성 철학으로 구현. 위험집합 R(t)={j: t_j>=t_i}는 시간
    오름차순 정렬 후 접미합(reverse cumsum)으로 계산. 수치안정 위해 내부에서
    공변량을 표준화하고 계수는 원 단위로 환산해 반환.

    Args:
        durations: 영업기간(개월). 길이 n.
        events: 폐업 여부(1=event, 0=censored).
        x: 공변량 행렬 (n, p).
        covariates: 공변량명(길이 p).

    Returns:
        CoxResult(coef=원단위 log HR, hazard_ratio, se, z, ...).
    """
    t = np.asarray(durations, dtype=float)
    d = np.asarray(events).astype(float)
    x = np.asarray(x, dtype=float)
    if x.ndim == 1:
        x = x.reshape(-1, 1)
    n, p = x.shape
    names = covariates or [f"x{i}" for i in range(p)]
    if d.sum() == 0:
        raise ValueError("이벤트(폐업)가 없어 Cox를 적합할 수 없음.")

    # 표준화(상수열 방지). std=0 컬럼은 1로 둬 계수 0 유도.
    mu, sd = x.mean(axis=0), x.std(axis=0)
    sd_safe = np.where(sd > 1e-12, sd, 1.0)
    xs = (x - mu) / sd_safe

    # 시간 오름차순 정렬 → 위험집합은 접미. 동률시 첫 인덱스 공유(Breslow).
    order = np.argsort(t, kind="stable")
    t_s, d_s, xs_s = t[order], d[order], xs[order]
    first_idx = {}  # 동률 death time → 최소 인덱스(위험집합 시작점).
    for i in range(n):
        first_idx.setdefault(t_s[i], i)
    risk_start = np.array([first_idx[t_s[i]] for i in range(n)])

    beta = np.zeros(p)
    ll = 0.0
    for _ in range(max_iter):
        eta = xs_s @ beta
        w = np.exp(eta)
        # 접미합: S0[r]=sum_{j>=r} w_j, S1[r]=sum_{j>=r} w_j x_j.
        s0 = np.cumsum(w[::-1])[::-1]
        s1 = np.cumsum((w[:, None] * xs_s)[::-1], axis=0)[::-1]
        grad = np.zeros(p)
        hess = np.zeros((p, p))
        ll = 0.0
        ev = d_s > 0
        for i in np.nonzero(ev)[0]:
            r = risk_start[i]
            denom = s0[r]
            mean_x = s1[r] / denom
            grad += xs_s[i] - mean_x
            # 2차항: 접미 가중 외적합 / denom - mean_x 외적.
            wx = w[r:, None] * xs_s[r:]
            cov_x = (wx.T @ xs_s[r:]) / denom - np.outer(mean_x, mean_x)
            hess -= cov_x
            ll += eta[i] - np.log(denom)
        # Newton: beta += I^{-1} U,  I = -hess.
        info = -hess
        step = np.linalg.solve(info + 1e-10 * np.eye(p), grad)
        beta += step
        if np.max(np.abs(step)) < tol:
            break

    # 표준오차: 정보행렬 역의 대각( 표준화 스케일 ).
    eta = xs_s @ beta
    w = np.exp(eta)
    s0 = np.cumsum(w[::-1])[::-1]
    s1 = np.cumsum((w[:, None] * xs_s)[::-1], axis=0)[::-1]
    info = np.zeros((p, p))
    for i in np.nonzero(d_s > 0)[0]:
        r = risk_start[i]
        denom = s0[r]
        mean_x = s1[r] / denom
        wx = w[r:, None] * xs_s[r:]
        info += (wx.T @ xs_s[r:]) / denom - np.outer(mean_x, mean_x)
    cov_beta = np.linalg.inv(info + 1e-10 * np.eye(p))
    se_std = np.sqrt(np.clip(np.diag(cov_beta), 0, None))

    # 표준화 계수 → 원 단위 환산(beta_orig = beta_std / sd).
    coef = beta / sd_safe
    se = se_std / sd_safe
    z = np.divide(coef, se, out=np.zeros_like(coef), where=se > 0)
    return CoxResult(
        covariates=list(names),
        coef=coef,
        hazard_ratio=np.exp(coef),
        se=se,
        z=z,
        log_likelihood=float(ll),
        n=n,
        n_events=int(d.sum()),
    )


def fit_cox(df, duration_col: str = "duration_months", event_col: str = "closed",
            covariates: list[str] | None = None):
    """Cox 비례위험모형 적합(lifelines 필요).

    lifelines 미설치 시 ImportError 안내. 반환은 lifelines CoxPHFitter.
    """
    try:
        from lifelines import CoxPHFitter
    except ImportError as e:  # pragma: no cover - optional dep
        raise ImportError(
            "Cox 모형은 lifelines가 필요합니다: pip install lifelines"
        ) from e

    cols = [duration_col, event_col] + (covariates or [])
    data = df[cols].copy()
    data[event_col] = data[event_col].astype(int)
    cph = CoxPHFitter()
    cph.fit(data, duration_col=duration_col, event_col=event_col)
    return cph
