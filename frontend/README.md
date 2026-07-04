# frontend — 자영업 분석 대시보드 (Vue 3 + Vite + Tailwind)

단일 사용자 MVP. FastAPI 백엔드(`../backend`)와 **동일 오리진** 전략.

## 요구 환경
- Node ≥ 18.18 (현재 검증: v18.20). → Vite 5 / Vue 3.4 / Tailwind 3.4 고정.

## 실행
```bash
# 1) 백엔드(API) 먼저 기동 — 다른 터미널에서
cd ../backend && uvicorn src.api.app:app --reload   # :8000

# 2) 프런트 개발 서버 — /health,/industries,/typology,/predict,/models 를 :8000으로 프록시
cd frontend
npm install
npm run dev                                          # http://localhost:5173
```

## 프로덕션 빌드(동일 오리진)
```bash
npm run build      # 산출물 → ../backend/src/api/static_vue/
```
FastAPI가 `static_vue/`를 SPA로 서빙하도록 마운트(검토문서 `docs/FRONTEND_TECH_REVIEW.md` 7절 참고).
빌드 후엔 `uvicorn` 한 프로세스로 SPA + API가 같은 오리진에서 동작 → CORS 불필요.

## 구조
```
src/
  api/client.js        단일 fetch 래퍼(8개 엔드포인트)
  components/
    DataTable.vue      범용 표
    BarChart.vue       막대 차트 공용 래퍼(vue-chartjs Bar)
    TopIndustries.vue  업종 Top10(지표 선택, 가로 막대 + 표)
    SurvivalCurve.vue  KM 생존곡선(Chart.js Line)
    TypologyTable.vue  유형별 분해(폐업률·생존율 그룹 막대 + 표)
    PredictForm.vue    폐업 예측 폼(9피처)
    ModelCompare.vue   Cox/GBM/LSTM 비교
  App.vue              헤더 + 카드 그리드
```
