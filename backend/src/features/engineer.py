"""피처 엔지니어링 — 분류 모델용 설계행렬 구성.

한국은행 Cox 검증 결정요인(수요·비용·경쟁) + typology(창업형태·동기·프랜차이즈)
+ 파생지표(비용부담률, 경쟁밀도)를 생성한다.
"""

from __future__ import annotations

import pandas as pd

NUMERIC_COLS = [
    "rent",
    "loan_rate",
    "labor_cost",
    "local_population",
    "income_per_capita",
    "competitor_count",
    "cost_burden_ratio",
    "competition_density",
]

CATEGORICAL_COLS = [
    "industry",
    "category",
    "region",
    "founding_type",
    "motive_type",
    "is_franchise",
]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """원자료 → 모델 입력 피처프레임.

    파생: cost_burden_ratio = (임대료+인건비) / 1인당소득,
          competition_density = 동종업체수 / 지역인구.
    """
    out = df.copy()
    out["cost_burden_ratio"] = (out["rent"] + out["labor_cost"]) / (
        out["income_per_capita"].clip(lower=1.0)
    )
    out["competition_density"] = out["competitor_count"] / (
        out["local_population"].clip(lower=1.0)
    )
    cols = [c for c in NUMERIC_COLS + CATEGORICAL_COLS if c in out.columns]
    return out[cols]
