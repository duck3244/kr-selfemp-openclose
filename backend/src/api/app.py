"""FastAPI 앱 — M5.

검증된 분석/예측 파이프라인을 HTTP로 노출한다. 무거운 학습은 서비스 인스턴스에
1회 수행하고 캐시한다. 실행: `uvicorn src.api.app:app --reload`(backend/에서).
"""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from .schemas import (
    BatchPredictRequest,
    ClosurePrediction,
    Health,
    IndustryRow,
    ModelComparisonRow,
    StoreFeatures,
    SurvivalCurve,
    TypologyRow,
)
from .service import AnalysisService

_VALID_METRICS = ("store_count", "closure_rate", "survival_3y", "avg_operating_months")
_VALID_TYPOLOGY = ("is_franchise", "motive_type", "founding_type", "region", "category")
_VUE_DIR = Path(__file__).parent / "static_vue"          # prod Vue 빌드(frontend `vite build`)


def create_app(service: AnalysisService | None = None) -> FastAPI:
    """앱 팩토리. 테스트는 소형 service를 주입할 수 있다."""
    app = FastAPI(
        title="한국 자영업 창업·폐업 분석·예측 API",
        version="0.1.0",
        description="업종 Top10·생존분석·폐업예측(연구 검증 파이프라인, M1~M3).",
    )
    # 지연 초기화: 주입 없으면 첫 요청 시점에 1회 생성.
    state: dict[str, AnalysisService | None] = {"svc": service}

    def get_service() -> AnalysisService:
        if state["svc"] is None:
            state["svc"] = AnalysisService()
        return state["svc"]

    @app.get("/health", response_model=Health)
    def health(svc: AnalysisService = Depends(get_service)):
        return svc.health()

    @app.get("/industries", response_model=list[str])
    def industries(svc: AnalysisService = Depends(get_service)):
        return svc.available_industries()

    @app.get("/industries/top10", response_model=list[IndustryRow])
    def top10_route(
        metric: str = Query("closure_rate"),
        n: int = Query(10, ge=1, le=100),
        ascending: bool = Query(False),
        svc: AnalysisService = Depends(get_service),
    ):
        if metric not in _VALID_METRICS:
            raise HTTPException(400, f"metric must be one of {_VALID_METRICS}")
        return svc.top_industries(metric=metric, n=n, ascending=ascending)

    @app.get("/industries/{industry}/survival", response_model=SurvivalCurve)
    def survival_route(industry: str, svc: AnalysisService = Depends(get_service)):
        try:
            return svc.survival_curve(industry)
        except KeyError as e:
            raise HTTPException(404, f"unknown industry: {industry}") from e

    @app.get("/typology", response_model=list[TypologyRow])
    def typology_route(
        by: str = Query("is_franchise"),
        svc: AnalysisService = Depends(get_service),
    ):
        if by not in _VALID_TYPOLOGY:
            raise HTTPException(400, f"by must be one of {_VALID_TYPOLOGY}")
        return svc.typology(by=by)

    @app.post("/predict/closure", response_model=ClosurePrediction)
    def predict_route(
        features: StoreFeatures, svc: AnalysisService = Depends(get_service)
    ):
        return svc.predict_closure(features.dict())

    @app.post("/predict/closure/batch", response_model=list[ClosurePrediction])
    def predict_batch_route(
        req: BatchPredictRequest, svc: AnalysisService = Depends(get_service)
    ):
        return svc.predict_closure_batch([s.dict() for s in req.stores])

    @app.get("/models/compare", response_model=list[ModelComparisonRow])
    def compare_route(svc: AnalysisService = Depends(get_service)):
        return svc.model_comparison()

    # 대시보드 동일 오리진 서빙 — prod Vue 빌드(static_vue)를 루트에 마운트.
    # 모든 API 라우트는 위에서 먼저 등록되므로 루트(/) 마운트가 이를 가리지 않는다
    # (Starlette는 등록 순서대로 매칭). 빌드 전이면 디렉토리 부재 → SPA 미서빙(API만 동작).
    # SPA 자산(index.html + /assets/*)은 `cd frontend && npm run build`로 생성한다.
    if (_VUE_DIR / "index.html").exists():
        app.mount("/", StaticFiles(directory=str(_VUE_DIR), html=True), name="spa")

    return app


app = create_app()
