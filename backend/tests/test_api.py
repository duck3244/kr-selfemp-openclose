"""FastAPI 서비스 테스트 — M5."""

import pytest
from fastapi.testclient import TestClient

from src.api import AnalysisService, create_app


@pytest.fixture(scope="module")
def client():
    # 소형 서비스 주입(빠른 학습).
    svc = AnalysisService(n_samples=400, seed=1)
    return TestClient(create_app(svc))


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["n_stores"] == 400
    assert body["classifier_backend"] in ("catboost", "sklearn")


def test_industries_list(client):
    r = client.get("/industries")
    assert r.status_code == 200
    assert "한식음식점" in r.json()


def test_top10(client):
    r = client.get("/industries/top10", params={"metric": "closure_rate", "n": 5})
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 5
    assert [row["rank"] for row in rows] == [1, 2, 3, 4, 5]


def test_top10_bad_metric(client):
    r = client.get("/industries/top10", params={"metric": "nope"})
    assert r.status_code == 400


def test_survival_curve(client):
    r = client.get("/industries/한식음식점/survival")
    assert r.status_code == 200
    body = r.json()
    assert 0.0 <= body["survival_3y"] <= 1.0
    surv = [p["survival"] for p in body["points"]]
    assert all(b <= a + 1e-9 for a, b in zip(surv, surv[1:], strict=False))  # 비증가.


def test_survival_unknown_industry(client):
    r = client.get("/industries/없는업종/survival")
    assert r.status_code == 404


def test_typology(client):
    r = client.get("/typology", params={"by": "is_franchise"})
    assert r.status_code == 200
    assert len(r.json()) == 2


def test_typology_bad_by(client):
    r = client.get("/typology", params={"by": "rent"})
    assert r.status_code == 400


def test_predict_closure(client):
    payload = {
        "industry": "주점", "category": "음식", "region": "마포",
        "is_franchise": False, "rent": 320.0, "loan_rate": 6.0,
        "labor_cost": 350.0, "local_population": 90.0,
        "income_per_capita": 300.0, "competitor_count": 20,
    }
    r = client.post("/predict/closure", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert 0.0 <= body["closure_probability"] <= 1.0
    assert body["risk_level"] in ("low", "medium", "high")
    # 업종 벤치마크 컨텍스트 동봉.
    assert 0.0 <= body["industry_survival_3y"] <= 1.0
    assert body["vs_industry"] in ("above", "below", "near")


def test_predict_batch(client):
    payload = {"stores": [
        {"industry": "주점", "rent": 400, "competitor_count": 25},
        {"industry": "병의원", "is_franchise": True, "income_per_capita": 500},
    ]}
    r = client.post("/predict/closure/batch", json=payload)
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 2
    assert all(0.0 <= x["closure_probability"] <= 1.0 for x in rows)


def test_models_compare(client):
    r = client.get("/models/compare")
    assert r.status_code == 200
    models = {row["model"] for row in r.json()}
    assert "GBM(summary)" in models
    assert "LSTM(sequence)" in models


def test_vue_spa_served_when_built(client):
    # 루트는 prod Vue 빌드(static_vue)를 서빙. 빌드물은 gitignore 산출물이므로
    # 부재 시(예: `npm run build` 미실행) 스킵 — API 동작은 다른 테스트가 검증.
    from src.api.app import _VUE_DIR

    if not (_VUE_DIR / "index.html").exists():
        pytest.skip("Vue 빌드 부재 — `cd frontend && npm run build` 후 검증")
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert 'id="app"' in r.text


def test_predict_validation_error(client):
    # 음수 임대료 → 422.
    r = client.post("/predict/closure", json={"industry": "주점", "rent": -5})
    assert r.status_code == 422
