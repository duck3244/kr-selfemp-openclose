"""공변량 조인 — M3a.

상가정보 스냅샷 패널에는 한국은행(2017) Cox 검증 결정요인 중 동종업체수만 있다.
나머지(지역인구·1인당소득·임대료=지역 단위 / 대출금리·고정인건비=전국 단위)는
외부 지표를 지역키로 조인해 복원한다. 이로써 합성 데이터의 순환성 없이
실데이터 위에서 Cox·분류기를 적합할 수 있다.

지역 단위 외부지표 출처(docs/DATASETS.md):
    local_population   행안부 주민등록인구(시군구)
    income_per_capita  통계청 지역소득/개인소득(시군구·시도)
    rent               한국부동산원 상업용부동산 임대동향(지역 평균임대료)
전국 단위(지역 변동 없음 → Cox에선 제외, 분류기엔 상수로 전달):
    loan_rate          한국은행 예금은행 가중평균 대출금리
    labor_cost         최저임금 기반 고정인건비 프록시
"""

from __future__ import annotations

import warnings
from pathlib import Path

import pandas as pd

from .aggregate import _pick, _read_table

_ENCODINGS = ("utf-8-sig", "cp949")

# 지역 공변량 원본 → 정규 컬럼 후보(공백 무시 매칭).
REGION_COV_MAPPING: dict[str, list[str]] = {
    "region": ["시군구명", "자치구", "지역", "시도명", "지역명"],
    "local_population": ["인구", "주민등록인구", "총인구수", "총인구", "인구수"],
    "income_per_capita": ["1인당개인소득", "1인당소득", "개인소득", "소득"],
    "rent": ["임대료", "평균임대료", "상가임대료", "임대료수준"],
}

# 한국은행 Cox 검증 공변량 전체(features.NUMERIC_COLS와 정합).
BOK_COVARIATES = (
    "rent",
    "loan_rate",
    "labor_cost",
    "local_population",
    "income_per_capita",
    "competitor_count",
)
# 지역 변동이 있어 Cox 회귀에 쓸 수 있는 공변량(전국 상수 loan_rate/labor_cost 제외).
COX_COVARIATES = ("local_population", "income_per_capita", "rent", "competitor_count")


def load_region_covariates(path: str | Path) -> pd.DataFrame:
    """지역 공변량 표를 정규 스키마로 적재(region 키 + 지표들)."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"지역 공변량 경로 없음: {path}. docs/DATASETS.md M3 안내 참고."
        )
    raw = _read_table(path, _ENCODINGS)
    out = pd.DataFrame()
    for canon, candidates in REGION_COV_MAPPING.items():
        src = _pick(raw, candidates)
        if src is not None:
            out[canon] = raw[src]
    if "region" not in out.columns:
        raise ValueError(
            f"지역 컬럼을 찾지 못함. 후보={REGION_COV_MAPPING['region']}, "
            f"원본={list(raw.columns)[:12]}..."
        )
    out["region"] = out["region"].astype(str).str.strip()
    for col in ("local_population", "income_per_capita", "rent"):
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    return out.drop_duplicates(subset="region").reset_index(drop=True)


def attach_covariates(
    panel: pd.DataFrame,
    region_table: pd.DataFrame | None = None,
    national: dict[str, float] | None = None,
) -> pd.DataFrame:
    """스냅샷 패널에 한국은행 Cox 공변량을 조인.

    Args:
        panel: snapshot 패널(region, competitor_count 포함).
        region_table: load_region_covariates 결과(지역별 인구·소득·임대료).
        national: 전국 상수 {loan_rate, labor_cost}(없으면 미부여).

    Returns:
        BOK_COVARIATES를 가능한 만큼 채운 패널(복사본). 미매칭 지역은 NaN + 경고.
    """
    out = panel.copy()
    if "competitor_count" not in out.columns:
        # 스냅샷 미산출 시 지역×업종 밀도 프록시로 대체.
        out["competitor_count"] = out.groupby(["region", "industry"])[
            "store_id"
        ].transform("count")

    if region_table is not None:
        cov_cols = [c for c in ("local_population", "income_per_capita", "rent")
                    if c in region_table.columns]
        out = out.merge(region_table[["region", *cov_cols]], on="region", how="left")
        miss = out[cov_cols].isna().any(axis=1).sum() if cov_cols else 0
        if miss:
            unmatched = sorted(
                set(out.loc[out[cov_cols[0]].isna(), "region"])
            )[:5]
            warnings.warn(
                f"{miss}개 점포의 지역 공변량 미매칭(예: {unmatched}). "
                f"지역명 표기 정합 확인 필요.",
                stacklevel=2,
            )

    if national:
        for col in ("loan_rate", "labor_cost"):
            if col in national:
                out[col] = float(national[col])

    return out
