# kr-selfemp-openclose — 한국 자영업자 창업·폐업 분석·예측

![대시보드 화면 — 업종 Top10·KM 생존곡선·유형분해·폐업예측](demo.png)

> Vue 3 SPA 대시보드(FastAPI 동일 오리진 서빙) — 업종 Top10 막대·Kaplan-Meier 생존곡선·유형별 분해·폐업 예측.

소상공인(자영업) **업종/유형 Top10 분석 + 생존분석 + 폐업 예측**을 다루는 MVP 스캐폴드.
3회 딥리서치(웹검색 → 1차출처 검증 → 적대적 검증)로 확보한 근거를 `docs/`에 정리하고,
검증된 구조를 반영한 합성 데이터로 end-to-end 파이프라인을 구성했다.

## 무엇을 하나
1. **업종 Top10** — 폐업률·3년 생존율 등으로 업종 랭킹 (서울 골목상권 '나도 곧 사장' 4기준 대응)
2. **유형(typology) 분해** — 창업형태(신규/인수/가업승계)·동기(생계형/기회형)·프랜차이즈 vs 독립
3. **생존분석** — Kaplan-Meier + **Cox 비례위험 모두 의존성 無 numpy 구현**(Breslow+Newton); lifelines는 교차검증용 선택
4. **폐업 분류기** — CatBoost(우선)/sklearn HistGBDT(폴백), 불균형 대응, AUC/PR-AUC 평가

설계 변수는 **한국은행(2017) Cox 검증 결정요인**(임대료·대출금리·인건비·인구·소득·동종업체수)을 반영.

## 구조
```
docs/
  RESEARCH.md            # 조사 종합 (방법론·통계·유형·검증실패 항목)
  DATASETS.md            # 데이터셋 카탈로그 (공공 8 + 민간/경진대회) + 컬럼 매핑
  REALDATA_GUIDE.md      # 실데이터 연결 워크스루(드라이런·소스별 런북·트러블슈팅)
  FRONTEND_TECH_REVIEW.md # 프런트엔드 기술 검토(Vue3+Vite+Tailwind, 동일 오리진, 로드맵)
backend/
  configs/config.yaml
  src/
    data/      schema.py(업종·유형 정의), load.py(합성생성기),
               aggregate.py(집계: golmok/nts100/nts_survival/nicebizmap), kostat.py(기업생멸 item×year),
               snapshot.py(스냅샷→폐업이벤트), localdata.py(인허가 개·폐업일자 패널),
               covariates.py(지역 공변량 조인), sequences.py(시계열 궤적),
               funda.py(DACON FUNDA 매출 어댑터),
               cardsales.py(카드사·캐시노트 매출 → 궤적 어댑터)
    models/    survival.py(KM + numpy Cox), classifier.py(폐업분류), sequence.py(LSTM)
    evaluation/metrics.py, compare.py(Cox vs GBM vs LSTM 비교)
    features/  engineer.py(Cox 결정요인 + 파생피처)
    analysis/  top10.py(업종/유형 랭킹)
    api/       app.py(FastAPI 라우트 + Vue SPA 동일오리진 마운트), service.py(학습 캐시), schemas.py,
               static_vue/(prod Vue 빌드 → GET /, gitignore 산출물)
  tests/       data/survival/analysis/model/aggregate/snapshot/covariates/sequences/api
  train.py     # end-to-end 실행
frontend/      # Vue 3 + Vite 5 + Tailwind 3 SPA (단일 사용자 MVP, FastAPI 동일 오리진)
  src/api/client.js, components/(Top10·생존곡선·유형·예측·모델비교), App.vue
  vite.config.js(/api 프록시 + static_vue 빌드), tailwind/postcss config
```

> 모노레포: `backend`(FastAPI/분석) + `frontend`(Vue SPA). 동일 오리진 전략 —
> dev는 Vite가 API를 :8000으로 프록시, prod는 `vite build` 산출물을 FastAPI가 서빙.
> 상세·근거·로드맵: [`docs/FRONTEND_TECH_REVIEW.md`](docs/FRONTEND_TECH_REVIEW.md).

## 실행 (Python 3.11 가상환경)
```bash
conda activate py311_pt                # Python 3.11 가상환경
cd backend
pip install -r requirements.txt        # numpy/pandas/sklearn는 기존 환경 재사용
python train.py                        # 합성 데이터로 Top10 + 생존 + 분류 출력
pytest -q                              # 테스트
ruff check .                           # 린트
```

집계 실데이터(M2a): `data.source: aggregate` + `aggregate.profile/path` 설정 후 `python train.py`
→ 업종 Top10·생존율 실수치. 다운로드·컬럼 매핑은 `docs/DATASETS.md` "M2a 수신 가이드" 참조.
스냅샷 패널(M2b): 소진공 상가정보 분기 CSV들을 `data/store_info/`에 두고 `data.source: snapshots`
설정 후 `python train.py` → 스냅샷 매칭으로 폐업이벤트 구성 → 실데이터 KM 생존율·Top10.

실데이터 연결: 전체 소스 런북은 **docs/REALDATA_GUIDE.md**. 실파일 없이 배선만 점검하려면
`python scripts/make_sample_realdata.py`로 스키마 충실 샘플을 `data/`에 생성 후 위 명령 실행.
모델 비교(M3b): `data.source: sequences` → 동종업체수 궤적 합성 후 Cox vs GBM vs LSTM 식별력 비교.

API 서비스(M5): backend/에서 `uvicorn src.api.app:app --reload` → API 문서 http://127.0.0.1:8000/docs
대시보드(`GET /`)는 Vue 빌드물(`static_vue/`)이 있어야 뜬다 → 먼저 `cd frontend && npm run build`
(또는 개발 중엔 `cd frontend && npm run dev`로 :5173에서 API를 :8000으로 프록시). 자세히는 `frontend/README.md`.
- `GET /industries/top10?metric=closure_rate&n=10` 업종 랭킹
- `GET /industries/{업종}/survival` Kaplan-Meier 생존곡선
- `GET /typology?by=is_franchise` 유형별 분해
- `POST /predict/closure` 점포 피처 → 폐업확률·위험등급(+업종 벤치마크 대비)
- `POST /predict/closure/batch` 다건 예측
- `GET /models/compare` Cox vs GBM vs LSTM 식별력 비교(캐시)

## 로드맵
- [x] M1 조사·근거 정리 + 스캐폴딩 + 테스트
- [x] **M2a 집계 실데이터 수신** — 골목상권/국세청 집계 → Top10·생존율 실수치
      (`src/data/aggregate.py`, `config.data.source: aggregate`, docs/DATASETS.md 매핑표)
- [x] **M2b 스냅샷→이벤트 변환** — 소진공 상가정보 분기 스냅샷을 상가업소번호로 매칭,
      등장/소멸로 폐업이벤트 구성 → 개별 생존패널 → 실데이터 KM·Top10
      (`src/data/snapshot.py`, `config.data.source: snapshots`, 좌측절단 제거 cohort)
- [x] **M3a 공변량 조인 + Cox** — 지역 인구·소득·임대료를 지역키로 조인,
      동종업체수는 스냅샷에서 직접 산출 → 한국은행 6개 Cox 공변량 복원.
      **의존성 없는 numpy Cox PH**(Breslow+Newton) 구현 → 실데이터 Cox·분류기 적합
      (`src/data/covariates.py`, `src/models/survival.py::cox_ph_fit`)
- [x] **M3b LSTM 비교 트랙** — 동종업체수 궤적 LSTM(torch) vs GBM(요약) vs Cox를
      동일 데이터에서 비교(미해결질문 Q2). 라벨 누수 방지 관측창→호라이즌 구조
      (`src/data/sequences.py`, `src/models/sequence.py`, `src/evaluation/compare.py`,
      `config.data.source: sequences`)
- [x] **M4 FUNDA 매출 어댑터** — DACON #140472 거래로그 → 월매출 궤적 시퀀스
      (거래중단=폐업 프록시) → M3b LSTM에 실 시계열 공급 (`src/data/funda.py`).
- [x] **카드사·캐시노트 어댑터** — KB/신한/하나/BC 가맹점 매출·캐시노트 내보내기 →
      월매출 궤적(매출중단=폐업 프록시), source 자동판별·취소 순매출 정산
      (`src/data/cardsales.py`, `funda_to_sequences` 재사용). 데이터는 미검증(⚠️) 민간 —
      계약/내보내기로 확보 시 같은 경로 배치.
- [x] **나이스비즈맵 어댑터** — 나이스지니데이타 상권정보(행정동×업종×월 카드기반 추정매출)
      → `aggregate.py` profile=nicebizmap. 추정매출·점포수 Top10, 객단가 재계산.
      매출/수요 신호(폐업·생존 미포함), 미검증(⚠️) 민간.
- [x] **M5a FastAPI 서비스 (+강화)** — Top10·생존곡선·유형·폐업예측 REST API.
      예측에 업종 벤치마크 컨텍스트, 배치 예측, Cox/GBM/LSTM 비교 엔드포인트(캐시)
      (`src/api/`, 서비스 1회 학습 캐시, `uvicorn src.api.app:app`)
- [x] **M5b 대시보드 → Vue SPA** — Top10·KM 생존곡선·유형분해·예측폼·모델비교 5개 카드.
      초기 바닐라 JS 대시보드를 **Vue 3 SPA(`frontend/`, Vite+Tailwind+Chart.js)로 전환**,
      FastAPI가 빌드물을 `GET /`로 동일 오리진 서빙(레거시 `src/api/static/` 제거).
      Top10=가로 막대·유형분해=폐업률/생존율 그룹 막대·생존곡선=KM Line 차트.
      상세: `docs/FRONTEND_TECH_REVIEW.md`

## 주의 (docs/RESEARCH.md §7)
- 기업생멸통계는 **전체 기업 단위**(자영업 only 아님) → 자영업 특화는 국세청 100대 + 골목상권
- 생존율 **1년 시차**, 85.2% 폐업률은 2020 최저점 기준 **기저효과** 포함
- 인용 금지(검증 실패): "치킨집 3년 62%/5년 71%", "정부의 GEM 공식채택", 일부 가맹 세부폐점률
