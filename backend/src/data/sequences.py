"""시계열 입력 빌더 — M3b(LSTM 비교 트랙).

조사 미해결질문 Q2(동일 데이터셋에서 Cox vs ML vs LSTM 직접 비교)에 답하기 위한
방법론 하베스트의 데이터층. 두 경로를 제공한다:

1) synthesize_sequences: 점포별 동종업체수 **궤적**을 합성. 폐업 위험에 추세(slope)를
   심어, 요약통계만 보는 표 기반 모델과 순서를 보는 LSTM의 차이를 검증할 수 있게 한다.
2) build_sequences_from_snapshots: 실 상가정보 스냅샷에서 관측창 내 동종업체수 궤적과
   미래 호라이즌 생존 라벨을 구성(라벨 누수 방지: 피처는 관측창, 라벨은 그 이후).

표 기반 베이스라인과의 공정 비교를 위해 동일 정보를 두 표현으로 제공한다:
    seq      : (n, T, 1) 동종업체수 궤적(LSTM 입력)
    summary  : 궤적 요약(mean/last/std/slope) + 정적 공변량(표 기반 입력)
    static   : 정적 공변량(rent, income_per_capita, local_population)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .snapshot import period_to_month

_STATIC_COLS = ("rent", "income_per_capita", "local_population")


@dataclass
class SequenceDataset:
    """LSTM/표 기반 모델 공용 시계열 데이터셋."""

    seq: np.ndarray  # (n, T, 1) 동종업체수 궤적
    static: pd.DataFrame  # (n, k) 정적 공변량
    y: np.ndarray  # (n,) 폐업(호라이즌 내) 라벨
    duration: np.ndarray | None = None  # (n,) 생존시간(개월); Cox 비교용, 없으면 None
    feature_names: tuple[str, ...] = ("competitor_count",)

    def __post_init__(self) -> None:
        if self.seq.ndim != 3:
            raise ValueError(f"seq는 (n,T,F) 3차원이어야 함, got {self.seq.shape}")
        if len(self.seq) != len(self.y) or len(self.seq) != len(self.static):
            raise ValueError("seq/static/y 길이 불일치")

    @property
    def n(self) -> int:
        return len(self.y)

    @property
    def n_steps(self) -> int:
        return self.seq.shape[1]

    def summary(self) -> pd.DataFrame:
        """궤적 요약통계(mean/last/std/slope) + 정적 공변량 → 표 기반 입력."""
        return pd.concat(
            [summarize_sequences(self.seq), self.static.reset_index(drop=True)], axis=1
        )


def summarize_sequences(seq: np.ndarray) -> pd.DataFrame:
    """(n,T,1) 궤적 → 점포별 요약통계. slope는 최소제곱 기울기."""
    s = seq[:, :, 0].astype(float)  # (n,T)
    t = np.arange(s.shape[1], dtype=float)
    t_c = t - t.mean()
    denom = (t_c**2).sum() or 1.0
    slope = ((s - s.mean(axis=1, keepdims=True)) * t_c).sum(axis=1) / denom
    return pd.DataFrame(
        {
            "comp_mean": s.mean(axis=1),
            "comp_last": s[:, -1],
            "comp_std": s.std(axis=1),
            "comp_slope": slope,
        }
    )


def synthesize_sequences(
    n: int = 2000, n_steps: int = 8, seed: int = 42
) -> SequenceDataset:
    """동종업체수 궤적 + 추세 기반 생존시간/폐업 라벨 합성(위험기반).

    로그위험 = 0.04·(평균경쟁−10) + 0.7·추세 + 0.003·임대료 − 0.003·소득.
    추세(slope) 계수를 크게 둬 경쟁 '증가' 점포가 더 위험하도록 한다(시간 패턴) →
    요약통계만 보는 표 기반 모델 대비 순서를 보는 LSTM의 이득 여지를 만든다.
    생존시간은 지수분포, 호라이즌(n_steps 분기=3·n_steps개월)에서 우측절단.
    """
    rng = np.random.default_rng(seed)
    base = rng.poisson(10, size=n).astype(float)
    slope = rng.normal(0.0, 1.2, size=n)  # 분기당 경쟁 증감.
    t = np.arange(n_steps, dtype=float)
    noise = rng.normal(0.0, 0.8, size=(n, n_steps))
    traj = np.clip(base[:, None] + slope[:, None] * t[None, :] + noise, 0, None)

    rent = np.clip(rng.normal(250, 90, size=n), 50, 800)
    income = np.clip(rng.normal(350, 90, size=n), 150, 700)
    pop = np.clip(rng.normal(120, 40, size=n), 20, 300)

    linpred = (
        0.04 * (traj.mean(axis=1) - 10.0)
        + 0.7 * slope
        + 0.003 * (rent - 250)
        - 0.003 * (income - 350)
    )
    hazard = np.clip(0.025 * np.exp(linpred), 1e-4, 1.0)
    horizon_months = float(n_steps * 3)  # 분기 스텝 → 개월.
    t_event = rng.exponential(1.0 / hazard)
    y = (t_event <= horizon_months).astype(int)
    duration = np.minimum(t_event, horizon_months)

    static = pd.DataFrame(
        {"rent": rent, "income_per_capita": income, "local_population": pop}
    )
    return SequenceDataset(seq=traj[:, :, None], static=static, y=y, duration=duration)


def build_sequences_from_snapshots(
    snapshots: dict[str, pd.DataFrame],
    window: int = 2,
    horizon: int = 3,
) -> SequenceDataset:
    """실 상가정보 스냅샷 → 관측창 동종업체수 궤적 + 호라이즌 생존 라벨.

    각 점포의 진입분기부터 `window`개 스냅샷의 동종업체수(지역×업종 활성수)를 피처로,
    진입+`horizon` 스냅샷 시점의 생존을 라벨로 한다(라벨 누수 방지). 관측창 또는
    호라이즌 추적이 부족한 점포는 제외(우측절단 미관측 → 라벨 불명).

    Args:
        snapshots: {분기라벨: 스냅샷 DataFrame}. window+horizon 이상 분기 필요.
        window: 피처 관측 스냅샷 수.
        horizon: 라벨 판정까지의 스냅샷 수(>window).
    """
    if horizon <= window:
        raise ValueError("horizon은 window보다 커야 함(라벨 누수 방지).")
    from .snapshot import _normalize_store_df

    months, frames = [], []
    for label, df in snapshots.items():
        norm = _normalize_store_df(df)
        m = period_to_month(label)
        norm["m"] = m
        months.append(m)
        frames.append(norm)
    months = sorted(set(months))
    if len(months) < horizon + 1:
        raise ValueError(
            f"스냅샷이 부족함: {len(months)}개, horizon+1={horizon + 1} 이상 필요."
        )
    allrows = pd.concat(frames, ignore_index=True)
    step = int(np.median(np.diff(months))) if len(months) > 1 else 3

    # (월,지역,업종) → 활성 점포수.
    active = (
        allrows.groupby(["m", "region", "industry"]).size().rename("cc").reset_index()
    )
    cc_lookup = {
        (r.m, r.region, r.industry): int(r.cc) for r in active.itertuples(index=False)
    }
    present = allrows.groupby("store_id")["m"].agg(["min", "max"]).to_dict("index")
    attrs = allrows.sort_values("m").groupby("store_id").first()

    seqs, statics, ys = [], [], []
    for sid, mm in present.items():
        entry = mm["min"]
        last = mm["max"]
        label_month = entry + horizon * step
        if label_month > months[-1]:
            continue  # 호라이즌 미관측 → 라벨 불명.
        region = attrs.loc[sid, "region"]
        industry = attrs.loc[sid, "industry"]
        traj = [
            float(cc_lookup.get((entry + k * step, region, industry), 0))
            for k in range(window)
        ]
        # 라벨: label_month 시점 이전 소멸 = 폐업.
        ys.append(int(last < label_month))
        seqs.append(traj)
        statics.append({"rent": np.nan, "income_per_capita": np.nan,
                        "local_population": np.nan, "store_id": sid})

    if not seqs:
        raise ValueError("구성된 시퀀스 없음 — 스냅샷 분기 수/호라이즌 확인.")
    seq = np.asarray(seqs, dtype=float)[:, :, None]
    static = pd.DataFrame(statics).drop(columns="store_id")
    return SequenceDataset(seq=seq, static=static, y=np.asarray(ys, dtype=int))
