"""API 요청/응답 스키마 — M5(pydantic v1).

환경의 pydantic이 1.10이라 v1 패턴(Field, class Config)을 사용한다.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class StoreFeatures(BaseModel):
    """폐업 예측 입력 — 한국은행 Cox 결정요인 + 유형."""

    industry: str = Field(..., description="업종명(예: 한식음식점)")
    category: str = Field("음식", description="대분류(음식/소매/서비스)")
    region: str = Field("강남", description="지역")
    founding_type: str = Field("신규창업", description="신규창업|인수창업|가업승계")
    motive_type: str = Field("기회형", description="생계형|기회형")
    is_franchise: bool = Field(False, description="프랜차이즈 여부")
    rent: float = Field(250.0, ge=0, description="임대료(만원/월)")
    loan_rate: float = Field(5.5, ge=0, description="대출이자율(%)")
    labor_cost: float = Field(300.0, ge=0, description="고정인건비(만원/월)")
    local_population: float = Field(120.0, ge=0, description="지역 인구(천명)")
    income_per_capita: float = Field(350.0, ge=0, description="1인당 소득(만원)")
    competitor_count: int = Field(12, ge=0, description="동종업체수")

    class Config:
        schema_extra = {
            "example": {
                "industry": "주점",
                "category": "음식",
                "region": "마포",
                "is_franchise": False,
                "rent": 320.0,
                "loan_rate": 6.0,
                "labor_cost": 350.0,
                "local_population": 90.0,
                "income_per_capita": 300.0,
                "competitor_count": 20,
            }
        }


class ClosurePrediction(BaseModel):
    closure_probability: float
    risk_level: str = Field(..., description="low|medium|high")
    backend: str
    industry_survival_3y: float | None = Field(
        None, description="해당 업종 3년 생존율(KM, 동일 패널 기준)"
    )
    industry_closure_rate: float | None = Field(
        None, description="해당 업종 평균 폐업률(벤치마크)"
    )
    vs_industry: str | None = Field(
        None, description="업종 평균 대비 위험: above|below|near"
    )


class BatchPredictRequest(BaseModel):
    stores: list[StoreFeatures]


class ModelComparisonRow(BaseModel):
    model: str
    roc_auc: float | None = None
    pr_auc: float | None = None
    note: str | None = None


class IndustryRow(BaseModel):
    rank: int
    industry: str
    category: str | None = None
    store_count: int
    closure_rate: float
    survival_3y: float
    avg_operating_months: float


class TypologyRow(BaseModel):
    group: str
    n: int
    closure_rate: float
    survival_3y: float
    avg_operating_months: float


class SurvivalPoint(BaseModel):
    t_months: float
    survival: float


class SurvivalCurve(BaseModel):
    industry: str
    survival_3y: float
    points: list[SurvivalPoint]


class Health(BaseModel):
    status: str
    data_source: str
    n_stores: int
    classifier_backend: str
