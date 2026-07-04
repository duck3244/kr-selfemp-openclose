"""데이터 로딩 — 합성 패널 생성기 + 실데이터 로더 스텁.

합성 패널은 조사에서 검증된 구조(한국은행 Cox 결정요인, 업종별 생존율 prior,
GEM 동기형, 프랜차이즈 폐점률 차이)를 반영해 파이프라인을 end-to-end 검증한다.
실데이터는 docs/DATASETS.md의 공공 소스를 `load_real_panel`로 연결한다.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .schema import CLOSURE_REASONS, FOUNDING_TYPES, INDUSTRIES, MOTIVE_TYPES

REGIONS = ("강남", "마포", "종로", "송파", "성동", "관악", "노원", "구로")


def generate_synthetic_panel(n: int = 3000, seed: int = 42) -> pd.DataFrame:
    """점포 단위 합성 패널 생성.

    폐업 위험은 업종 baseline 생존율, 임대료/대출금리/인건비(↑위험),
    동종업체수(↑위험), 인구·소득(↓위험), 프랜차이즈(↓위험)로 결정된다.
    영업기간은 위험에 반비례하는 지수분포로, 관측창(60개월) 우측절단을 적용.

    Returns:
        컬럼: store_id, industry, category, region, founding_type, motive_type,
        is_franchise, rent, loan_rate, labor_cost, local_population,
        income_per_capita, competitor_count, duration_months, closed, closure_reason.
    """
    rng = np.random.default_rng(seed)
    industries = list(INDUSTRIES.keys())
    obs_window = 60.0  # 관측창(개월) = 5년.

    rows = []
    for i in range(n):
        ind = rng.choice(industries)
        meta = INDUSTRIES[ind]
        is_fr = bool(rng.random() < 0.25)
        rent = float(np.clip(rng.normal(250, 90), 50, 800))
        loan_rate = float(np.clip(rng.normal(5.5, 1.5), 2.0, 12.0))
        labor_cost = float(np.clip(rng.normal(300, 120), 0, 900))
        pop = float(np.clip(rng.normal(120, 40), 20, 300))
        income = float(np.clip(rng.normal(350, 90), 150, 700))
        competitors = int(np.clip(rng.poisson(12), 0, 60))

        # 로그-위험 선형결합(부호는 한국은행 Cox 방향성과 일치).
        base = -np.log(max(float(meta["baseline_survival_3y"]), 1e-3)) / 36.0
        log_hr = (
            0.0015 * (rent - 250)
            + 0.05 * (loan_rate - 5.5)
            + 0.0008 * (labor_cost - 300)
            + 0.012 * (competitors - 12)
            - 0.004 * (pop - 120)
            - 0.0015 * (income - 350)
            + (-0.25 if is_fr else 0.0)
        )
        hazard = base * float(np.exp(log_hr))
        hazard = float(np.clip(hazard, 1e-5, 1.0))

        true_life = float(rng.exponential(1.0 / hazard))
        duration = min(true_life, obs_window)
        closed = true_life <= obs_window

        rows.append(
            {
                "store_id": f"S{i:06d}",
                "industry": ind,
                "category": str(meta["category"]),
                "region": str(rng.choice(REGIONS)),
                "founding_type": str(
                    rng.choice(FOUNDING_TYPES, p=[0.78, 0.17, 0.05])
                ),
                "motive_type": str(rng.choice(MOTIVE_TYPES, p=[0.33, 0.67])),
                "is_franchise": is_fr,
                "rent": round(rent, 1),
                "loan_rate": round(loan_rate, 2),
                "labor_cost": round(labor_cost, 1),
                "local_population": round(pop, 1),
                "income_per_capita": round(income, 1),
                "competitor_count": competitors,
                "duration_months": round(duration, 1),
                "closed": closed,
                "closure_reason": (
                    str(rng.choice(CLOSURE_REASONS, p=[0.55, 0.18, 0.15, 0.12]))
                    if closed
                    else None
                ),
            }
        )

    return pd.DataFrame(rows)


def load_real_panel(path: str | Path) -> pd.DataFrame:
    """실데이터 패널 로더(스텁).

    docs/DATASETS.md의 공공 소스(국세청 100대 업종 / 서울 골목상권 /
    소진공 상가정보 스냅샷 누적)를 `StoreRecord` 스키마로 정규화해 반환.
    스냅샷→이벤트 변환은 상가업소번호를 키로 시점간 매칭하여 폐업을 정의한다.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"실데이터 경로 없음: {path}. docs/DATASETS.md 참고하여 공공데이터 배치 필요."
        )
    raise NotImplementedError(
        "실데이터 로더 미구현 — 데이터 확보 후 컬럼 매핑 구현 필요(schema.StoreRecord 참조)."
    )
