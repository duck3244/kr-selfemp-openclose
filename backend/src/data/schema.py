"""도메인 스키마 — 업종 분류·창업/폐업 유형(typology).

조사 근거(docs/RESEARCH.md):
- 업종: 국세청 100대 생활업종 / 소진공 상권업종(대·중·소) 중 핵심 업종 발췌.
- 창업형태: 소상공인실태조사 공식 3분류(신규/인수/가업승계).
- 창업동기: GEM 생계형 vs 기회형.
- 폐업사유: 중기중앙회 2025 실태조사 항목.
"""

from __future__ import annotations

from dataclasses import dataclass

# 분석 대상 핵심 업종(생존율·진입량 편차가 큰 대표 업종 발췌).
# baseline_survival_3y: 국세청/통계청 공표 3년 생존율 근방을 사전(prior)으로 사용.
INDUSTRIES: dict[str, dict[str, float | str]] = {
    "한식음식점": {"category": "음식", "baseline_survival_3y": 0.46},
    "커피음료": {"category": "음식", "baseline_survival_3y": 0.49},
    "치킨전문": {"category": "음식", "baseline_survival_3y": 0.50},
    "분식": {"category": "음식", "baseline_survival_3y": 0.45},
    "주점": {"category": "음식", "baseline_survival_3y": 0.43},
    "통신판매업": {"category": "소매", "baseline_survival_3y": 0.46},
    "편의점": {"category": "소매", "baseline_survival_3y": 0.62},
    "의류소매": {"category": "소매", "baseline_survival_3y": 0.52},
    "미용업": {"category": "서비스", "baseline_survival_3y": 0.60},
    "교육서비스": {"category": "서비스", "baseline_survival_3y": 0.58},
    "부동산중개": {"category": "서비스", "baseline_survival_3y": 0.55},
    "병의원": {"category": "서비스", "baseline_survival_3y": 0.85},
}

# 소상공인실태조사 공식 창업형태 3분류.
FOUNDING_TYPES: tuple[str, ...] = ("신규창업", "인수창업", "가업승계")

# GEM 창업동기형.
MOTIVE_TYPES: tuple[str, ...] = ("생계형", "기회형")

# 중기중앙회 2025 폐업사유(복수응답 → 단일 주사유로 단순화).
CLOSURE_REASONS: tuple[str, ...] = (
    "수익성악화_매출부진",  # 86.7%
    "개인사정",  # 28.7%
    "업종전환_신규창업",  # 26.0%
    "임대만료_행정처분",  # 21.8%
)


@dataclass(frozen=True)
class StoreRecord:
    """점포 단위 레코드(생존분석·분류 공용 스키마)."""

    store_id: str
    industry: str
    region: str
    founding_type: str
    motive_type: str
    is_franchise: bool
    # 한국은행 Cox 검증 결정요인.
    rent: float  # 임대료(만원/월)
    loan_rate: float  # 대출이자율(%)
    labor_cost: float  # 고정인건비(만원/월)
    local_population: float  # 지역 인구(천명)
    income_per_capita: float  # 1인당 소득(만원)
    competitor_count: int  # 동종업체수
    # 생존/이벤트.
    duration_months: float  # 영업기간(개월)
    closed: bool  # 폐업 여부(event)
    closure_reason: str | None
