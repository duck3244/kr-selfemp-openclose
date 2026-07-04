# 프런트엔드 기술 검토 — 단일 사용자 MVP (Vue 3 + Vite + Tailwind + FastAPI)

> 목적: 기존 정적 대시보드(바닐라 JS + Chart.js)를 **Vue 3 SPA**로 전환하여 단일 사용자 MVP
> 기능(업종 랭킹·생존곡선·유형분해·폐업예측·모델비교)을 구현하기 위한 스택·아키텍처·구현 경로를
> 검토한다. 결론은 **동일 오리진(FastAPI가 빌드물 서빙)** 모델.
> (전환 완료: 레거시 `backend/src/api/static/`는 제거됨 — 루트 `/`는 Vue 빌드만 서빙.)

---

## 1. 결론 요약 (TL;DR)

| 영역 | 선택 | 한 줄 근거 |
|---|---|---|
| 빌드 | **Vite 5** | Node 18 호환 상한. 빠른 HMR·esbuild. |
| 프레임워크 | **Vue 3.4 (Composition, `<script setup>`)** | 사용자가 지정. 단일 사용자 MVP에 가볍고 SFC 응집도 높음. |
| 스타일 | **Tailwind 3.4** | Node 18 호환(v4는 Node 20+). 기존 다크 팔레트 그대로 토큰화. |
| 차트 | **Chart.js 4 + vue-chartjs 5** | KM 계단곡선(Line) + Top10 가로 막대 + 유형분해 그룹 막대(Bar). |
| 상태 | **컴포넌트 로컬 상태(ref/reactive)** | MVP 화면 5개·전역 공유 거의 없음 → Pinia 보류. |
| 라우팅 | **없음(단일 페이지 카드 그리드)** | 단일 사용자·단일 화면 → vue-router 보류. |
| HTTP | **fetch 래퍼(의존성 0)** | 엔드포인트 8개 → axios 불필요. `src/api/client.js`. |
| 타입 | **JS + jsconfig 별칭** | MVP 속도 우선. 성장 시 TS 마이그레이션 경로 열어둠. |
| 서빙 | **동일 오리진** | dev=Vite 프록시, prod=FastAPI StaticFiles. CORS 불필요. |

> 보류 항목(Pinia·vue-router·TypeScript)은 *제거*가 아니라 *연기*다. 8절 로드맵에 승격 트리거를 명시.

---

## 2. 환경 제약 — 버전 고정의 근거

현재 머신: **Node v18.20.8 / npm 10.8.2**, Python 3.12.

| 패키지 | 고정 | 이유 |
|---|---|---|
| Vite | **5.x** | Vite 6/7은 Node 20+ 요구. 5.x가 Node 18 호환 상한이며 안정. |
| Tailwind | **3.4.x** | Tailwind 4는 새 엔진(Lightning CSS)·Node 20+ 권장. 3.4가 Node 18 안전. |
| Vue | **3.4.x** | 3.4 안정. (3.5도 가능하나 18 환경 검증값으로 3.4 고정) |
| vue-chartjs | **5.x** | Vue 3 + Chart.js 4 대응 라인. |

> ⚠️ Node를 20+로 올릴 계획이면 Vite 6 + Tailwind 4로 동반 상향 가능. 단, MVP는 **현재 18 환경에서
> 즉시 동작**을 우선해 위로 고정했다. `.nvmrc`에 `18` 명시.

---

## 3. 아키텍처 — 동일 오리진(Same-Origin)

```
[개발(dev)]
  브라우저 ── http://localhost:5173 (Vite dev, HMR)
                  │  /health /industries /typology /predict /models  ← 프록시
                  ▼
              http://127.0.0.1:8000 (uvicorn, FastAPI)

[운영(prod)]
  브라우저 ── http://<host>:8000
                  ├─ GET /            → SPA(index.html, static_vue/)   ┐ 같은
                  └─ GET /health ...  → FastAPI JSON                    ┘ 오리진
              vite build → backend/src/api/static_vue/  (한 프로세스)
```

근거(단일 사용자 MVP):
- **CORS 불필요** — 프런트/백이 같은 오리진(prod) 또는 프록시(dev)라 프리플라이트·헤더 설정 0.
- **배포 1프로세스** — `uvicorn` 하나로 SPA+API. 별도 정적 호스팅·리버스 프록시 불요.
- **인증 단순** — 동일 오리진이라 쿠키 세션 도입 시에도 `SameSite`만으로 충분(MVP는 무인증, 8절).

대안(분리 배포)은 확장엔 유리하나 CORS·2개 배포가 단일 사용자엔 오버헤드 → 보류.

---

## 4. 기존 API ↔ 화면 매핑

백엔드는 이미 8개 엔드포인트를 제공(`backend/src/api/app.py`). 신규 백엔드 작업 없이 그대로 소비.

| 화면(컴포넌트) | 메서드·엔드포인트 | 비고 |
|---|---|---|
| 헤더 상태 | `GET /health` | n_stores·classifier_backend |
| (공통) 업종목록 | `GET /industries` | 셀렉트 옵션 |
| TopIndustries | `GET /industries/top10?metric&n&ascending` | 지표 4종 · 가로 막대 + 표 |
| SurvivalCurve | `GET /industries/{업종}/survival` | KM points + survival_3y(Line) |
| TypologyTable | `GET /typology?by=` | by 5종 · 폐업률/생존율 그룹 막대 + 표 |
| PredictForm | `POST /predict/closure` | 9피처 → 확률·위험등급·업종대비 |
| ModelCompare | `GET /models/compare` | Cox/GBM/LSTM AUC(최초 1회 학습 캐시) |
| (미사용/후속) | `POST /predict/closure/batch` | 다건 예측 — 후속 화면 후보 |

요청/응답 스키마는 `client.js`와 `PredictForm.vue`가 백엔드 pydantic 모델과 1:1.

---

## 5. 디렉토리(모노레포)

```
kr-selfemp-openclose/
  backend/                 # FastAPI + 분석/모델
    src/api/app.py         #   static_vue를 루트(/)에 마운트(7절)
    src/api/static_vue/    #   ← vite build 산출물(빌드 시 생성, gitignore)
  frontend/                # Vue 3 SPA
    src/api/client.js, components/* (DataTable·BarChart·5개 카드), App.vue
    vite.config.js (프록시+빌드 outDir), tailwind/postcss config
  docs/                    # 연구·데이터·본 검토문서
  README.md
```

---

## 6. 기술 선택 상세 — 후보와 트레이드오프

### 6.1 상태관리: 로컬 상태 vs Pinia
- MVP 화면은 카드별로 독립적이고 공유 상태는 `industries`(App→자식 props) 정도.
- **선택: 로컬 `ref/reactive` + props.** 의존성·보일러플레이트 0.
- 승격 트리거: (a) 교차 화면 필터(전역 기간/지역), (b) 캐시 공유 필요 → 그때 Pinia 도입.

### 6.2 라우팅: 없음 vs vue-router
- 단일 대시보드 → 라우팅 불필요. 카드 그리드로 한 화면에 배치.
- 승격 트리거: 화면이 3개 이상 분리(예: /predict, /report 별도 페이지) → vue-router.

### 6.3 HTTP: fetch vs axios
- 엔드포인트 8개·인터셉터 불필요 → **fetch 래퍼**(`client.js`)로 충분, 번들 절감.
- 승격 트리거: 인증 토큰 자동주입·재시도·취소 다수화 → axios 또는 ofetch.

### 6.4 차트: Chart.js (Line + Bar)
- KM 계단곡선(`SurvivalCurve.vue`, Line, `stepped:true`)을 이식. 학습비용 0.
- **막대 차트 추가**: `BarChart.vue`(공용 래퍼)로 ① Top10 = 가로 막대(선택 지표, 비율은 0~1축),
  ② 유형분해 = 폐업률·생존율 그룹 막대(공통 0~1축). 표는 정밀 수치로 병행 유지.
  ⚠️ 척도 혼재 회피 — 개수(점포수/n)·개월은 비율과 같은 축에 막대로 그리지 않고 표에만 둠.
- ECharts/visx는 기능 과다 → 보류.

### 6.5 타입: JS vs TS
- MVP 속도 우선 JS + `jsconfig` 별칭(`@/*`). 응답 타입은 백엔드 pydantic이 단일 진실원.
- 승격 트리거: 스키마 복잡화·리팩터 빈도↑ → `vue-tsc` + 점진적 TS.

---

## 7. 백엔드 변경 사항 — 적용 완료 ✅ (prod 동일 오리진)

dev는 **현재 백엔드 그대로** 동작(프록시가 루트 엔드포인트로 전달). prod 동일 오리진은
`backend/src/api/app.py`에 **빌드물 루트 마운트**를 적용했다. 핵심: 모든 API 라우트가 위에서
먼저 등록되므로 `"/"` 마운트가 이를 가리지 않는다(Starlette는 등록 순서대로 매칭).
레거시 정적 대시보드는 **제거**되어 분기 없이 단순해졌다.

```python
_VUE_DIR = Path(__file__).parent / "static_vue"      # prod Vue 빌드

# ... (API 라우트 전부 등록 후) ...
if (_VUE_DIR / "index.html").exists():               # 빌드 있으면 SPA를 루트에
    app.mount("/", StaticFiles(directory=str(_VUE_DIR), html=True), name="spa")
# 빌드 전이면 디렉토리 부재 → SPA 미서빙(API만 동작). `cd frontend && npm run build`로 생성.
```

검증(단일 uvicorn, 동일 오리진): `/`→Vue SPA(200, `id="app"`), `/assets/*`→해시 자산 200,
`/health`·`/docs`·`/openapi.json`→200(라우트 비가림), 미지정 경로 및 제거된 `/legacy`·`/static/*`→404.
빌드물(`static_vue/`)은 gitignore — 부재 시 SPA 미서빙(API는 정상), 대시보드 테스트는 자동 skip.

권장(선택, 미적용): 라우트를 `APIRouter(prefix="/api")`로 묶어 SPA(`/`)와 명확히 분리.
그러면 `frontend`는 `VITE_API_BASE=/api` 한 줄, `vite.config`는 `proxy: { '/api': ... }`로 단순화.
현 구조(루트 엔드포인트 + 프리픽스 프록시 + `/` SPA 마운트)로도 충분해 **즉시 필수는 아님**.

> CORS: 동일 오리진이므로 미들웨어 불필요. 만약 분리 배포로 가면 그때 `CORSMiddleware` 추가.
> SPA 폴백: 클라이언트 라우팅이 없어 미지정 경로 404가 정상. router 도입 시 `html=True`가
> index.html 폴백을 제공하지 않으므로(하위 경로는 404), 별도 catch-all 라우트가 필요.

---

## 8. 단일 사용자 관점 — 인증·상태·UX

- **인증**: MVP는 **무인증**(로컬/사내 단일 사용자). 외부 노출 시 → 동일 오리진 쿠키 세션 또는
  단일 토큰(`Authorization`) + uvicorn 앞단 basic-auth가 가장 단순. SPA 특성상 토큰은 메모리 보관.
- **상태 영속**: 마지막 선택 지표/업종을 `localStorage`에 저장(후속, 컴포넌트 로컬에서 처리).
- **로딩/에러 UX**: 각 카드가 자체 에러·로딩 표시(현 스캐폴드 반영). `/models/compare`는 최초
  학습으로 느리므로 "계산 중" 후행 로딩.
- **접근성/한글**: 시스템 폰트 스택에 `Noto Sans KR` 포함. 다크 테마 대비 확보.

---

## 9. 구현 로드맵

| 단계 | 내용 | 산출/검증 |
|---|---|---|
| **FE0 (완료)** | 스캐폴드 — Vite/Tailwind/Chart 설정, client, 5개 카드, App | 파일 일체(이번 작업) |
| **FE1 (완료)** | `npm install`(110pkg) → Vite dev :5173, 8개 엔드포인트 프록시 라이브 검증 | dev 스모크 ✓ |
| **FE2 (완료)** | `npm run build`→static_vue, app.py 마운트 적용 → uvicorn 단일 오리진 검증 | prod 스모크 ✓ |
| **FE3** | UX 다듬기 — localStorage 선택 유지, 배치예측 화면, 반응형 점검 | — |
| **FE4(선택)** | 인증(노출 시)·Pinia/router/TS 승격(트리거 충족 시) | — |

---

## 10. 리스크·결정 대기

| 항목 | 상태 | 메모 |
|---|---|---|
| Node 버전 | 결정(18 고정) | 20+ 상향 시 Vite6/Tailwind4 동반 |
| `/api` 프리픽스 통합 | 보류(선택) | prod 정합성↑. MVP엔 비필수 |
| 인증 | 보류(MVP 무인증) | 외부 노출 시 재검토 |
| 기존 정적 대시보드 | 제거 완료 | `src/api/static/` 삭제, 루트는 Vue만 |
| npm install | 미실행(범위 외) | 사용자가 FE1에서 실행 |

---

## 11. 실행 명령(요약)

```bash
# 개발
cd backend && uvicorn src.api.app:app --reload      # :8000 (API)
cd frontend && npm install && npm run dev           # :5173 (SPA, /...→:8000 프록시)

# 운영(동일 오리진)
cd frontend && npm run build                        # → backend/src/api/static_vue/
cd backend && uvicorn src.api.app:app               # :8000 한 프로세스로 SPA+API
```
