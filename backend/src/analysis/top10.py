"""업종/유형 Top10 분석 — 서울 골목상권 '나도 곧 사장' 4기준 대응.

골목상권 4기준: ①점포수 증가율 ②매출 증가율 ③3년 생존율 ④폐업(건수) 증가율.
횡단면 합성패널에서는 증가율(시계열) 대신 다음 대응지표를 산출한다:
- store_count          : 점포수(규모)
- closure_rate         : 폐업률(= ④의 수준지표)
- survival_3y          : 3년 생존율(= ③, Kaplan-Meier S(36개월))
- avg_operating_months : 평균 영업기간
"""

from __future__ import annotations

import pandas as pd

from ..models.survival import kaplan_meier, survival_at

VALID_METRICS = {
    "store_count": False,  # 클수록 상위
    "closure_rate": True,  # 작을수록 '좋음' → 내림차순 정렬 시 위험순
    "survival_3y": False,
    "avg_operating_months": False,
}


def industry_summary(df: pd.DataFrame, horizon_months: float = 36.0) -> pd.DataFrame:
    """업종별 요약지표 테이블.

    Args:
        df: 점포 패널(duration_months, closed, industry 필요).
        horizon_months: 생존율 기준 시점(기본 36개월 = 3년).
    """
    _require(df, {"industry", "duration_months", "closed"})
    records = []
    for ind, g in df.groupby("industry"):
        km = kaplan_meier(g["duration_months"].to_numpy(), g["closed"].to_numpy())
        records.append(
            {
                "industry": ind,
                "store_count": int(len(g)),
                "closure_rate": round(float(g["closed"].mean()), 4),
                "survival_3y": round(survival_at(km, horizon_months), 4),
                "avg_operating_months": round(float(g["duration_months"].mean()), 1),
            }
        )
    return pd.DataFrame(records).sort_values("store_count", ascending=False).reset_index(
        drop=True
    )


def top10(
    df: pd.DataFrame, metric: str = "closure_rate", n: int = 10, ascending: bool = False
) -> pd.DataFrame:
    """지정 지표 기준 상위 N 업종 랭킹.

    Args:
        metric: VALID_METRICS 중 하나.
        ascending: True면 오름차순(예: 생존율 낮은 순 보려면 survival_3y + ascending).
    """
    if metric not in VALID_METRICS:
        raise ValueError(f"metric must be one of {sorted(VALID_METRICS)}, got {metric!r}")
    summary = industry_summary(df)
    ranked = summary.sort_values(metric, ascending=ascending).head(n).reset_index(
        drop=True
    )
    ranked.insert(0, "rank", range(1, len(ranked) + 1))
    return ranked


def aggregate_top10(
    summary: pd.DataFrame, metric: str = "closure_rate", n: int = 10,
    ascending: bool = False,
) -> pd.DataFrame:
    """집계 실데이터(이미 산출된 생존율/폐업률 테이블) 기준 상위 N 랭킹.

    개별 패널이 아니라 골목상권/국세청 집계(KM 재추정 불필요)에 사용.
    `data.aggregate_to_industry` 출력 또는 동일 컬럼 테이블을 입력으로 받는다.

    Args:
        summary: industry + (closure_rate/survival_3y/store_count/...) 컬럼 테이블.
        metric: summary에 존재하는 수치 컬럼명.
        ascending: True면 오름차순(예: 생존율 낮은 순).
    """
    if metric not in summary.columns:
        raise ValueError(
            f"metric {metric!r} not in columns {sorted(summary.columns)}"
        )
    ranked = (
        summary.dropna(subset=[metric])
        .sort_values(metric, ascending=ascending)
        .head(n)
        .reset_index(drop=True)
    )
    ranked.insert(0, "rank", range(1, len(ranked) + 1))
    return ranked


def typology_breakdown(df: pd.DataFrame, by: str = "founding_type") -> pd.DataFrame:
    """유형(창업형태/동기/프랜차이즈)별 폐업률·생존율 분해.

    프랜차이즈 vs 독립, 생계형 vs 기회형 비교에 사용.
    """
    if by not in df.columns:
        raise ValueError(f"column {by!r} not in dataframe")
    _require(df, {"duration_months", "closed"})
    records = []
    for key, g in df.groupby(by):
        km = kaplan_meier(g["duration_months"].to_numpy(), g["closed"].to_numpy())
        records.append(
            {
                by: key,
                "n": int(len(g)),
                "closure_rate": round(float(g["closed"].mean()), 4),
                "survival_3y": round(survival_at(km, 36.0), 4),
                "avg_operating_months": round(float(g["duration_months"].mean()), 1),
            }
        )
    return pd.DataFrame(records).sort_values("closure_rate", ascending=False).reset_index(
        drop=True
    )


def _require(df: pd.DataFrame, cols: set[str]) -> None:
    missing = cols - set(df.columns)
    if missing:
        raise ValueError(f"missing required columns: {sorted(missing)}")
