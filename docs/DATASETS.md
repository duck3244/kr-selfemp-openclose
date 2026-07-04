# 데이터셋 카탈로그 (Dataset Catalog)

검증 강도: ✅ 1차출처 검증 / ⚠️ 존재는 알려졌으나 본 조사 미검증

## A. 공공 데이터 (✅ 검증)

| # | 데이터셋 | 제공기관 | 접근 | 주요 변수 | 갱신/형태 | 라이선스 |
|---|---|---|---|---|---|---|
| 1 | 소상공인 상가(상권)정보 | 소진공 | data.go.kr **15083033**(파일), **15012005**(OpenAPI) | 상호·업종코드/명·지번/도로명주소·경위도 | 분기 CSV(UTF-8) | 공공데이터 무료 |
| 2 | 서울시 상권분석(점포-상권) | 서울시 | data.seoul **OA-15577**, golmok.seoul.go.kr | 점포수·개업률/수·폐업률/수·프랜차이즈수, 1~5년 생존율, 평균영업기간 | 분기, 상권×업종 집계 | 서울 열린데이터 |
| 3 | 국세청 100대 생활업종 신규/존속 | 국세청 | data.go.kr **15048948**(신규), 15048947/15048949/15061118(생존) | 업종·지역·사업자연령별 신규/생존, 1·3년 생존율 | XLSX | 공공데이터 무료 |
| 4 | 상권업종분류 코드 | 소진공 | data.go.kr **15067631** | 대/중/소 247개 코드 매핑 | 코드표 | 공공데이터 무료 |
| 5 | 공정위 가맹 개·폐점률 | 공정거래위 | data.go.kr **15110402**(개폐점률), **15110399**(가맹점수), **15125569**(정보공개서목록) | 업종별 개·폐점률, 가맹점수 | OpenAPI | 공공데이터 무료 |
| 6 | e-나라지표 사업자 현황 | 국세청 | index.go.kr **idx_cd=2825** | 연간 신규/폐업 정의·수치(법인/일반/간이/면세) | 연간 | 정부지표 |
| 7 | 기업생멸행정통계 | 통계청 | kostat 보도자료(연간) | 신생/소멸기업, 업종별 1~5년 생존율 | 연간(1년 시차) | 통계청 |
| 8 | 지방행정 인허가데이터 | 행안부 | localdata.go.kr | 개업/폐업일자, 업태, 좌표 | 수시 | 공공데이터 무료 |

## B. 민간/플랫폼 (일부 검증)

| 데이터셋 | 제공 | 비고 | 검증 |
|---|---|---|---|
| 핀다 오픈업(OpenUp) | (주)핀다 openub.com | AI **추정**매출 상권분석, 누적 1억건+ | ✅ ⚠️재배포·무단 상업적사용 금지 |
| 나이스비즈맵(NICE BizMap) | NICE | 상권분석(행정동×업종 추정매출) | ⚠️ 미검증(어댑터 ✅ `aggregate.py` profile=nicebizmap) |
| KB/신한/하나/BC카드 상권·소비 빅데이터 | 각 카드사 | 결제 기반 매출/유동 | ⚠️ 미검증(어댑터 ✅ `cardsales.py`) |
| 한국신용데이터(캐시노트) | KCD | 소상공인 매출데이터 | ⚠️ 미검증(어댑터 ✅ `cardsales.py`) |

## C. 경진대회/외부 (참고)

| 자원 | 비고 | 검증 |
|---|---|---|
| DACON #140472 (FUNDA 후원) | 상점별 총매출 예측 | ✅ (매출예측, 폐업 아님) |
| DACON/Kaggle 한국 상권·창폐업 | 이름·변수·라이선스 | ⚠️ 미검증 |
| 지자체 상권분석(경기·부산 등) | 데이터범위·API | ⚠️ 미검증 |

---

## M2a 집계 데이터 수신(ingestion) 가이드

집계 소스는 점포 단위 패널이 아니라 **업종(×상권/지역×분기) 집계**다.
`src/data/aggregate.py::load_aggregate(path, profile)`가 원본 컬럼을 정규 스키마로 매핑한다.
KM/Cox·분류기는 개별 패널이 필요하므로 M2a에선 **Top10·유형 분석만** 실수치로 산출(나머지는 M2b).

> ⚠️ **소스별로 지표·형식이 다르다 → 프로파일 5개**:
> - `golmok`(OA-15577 점포-상권): 점포수·개폐업률·프랜차이즈수. **생존율 없음**.
> - `nts100`(국세청 15048948 신규사업자): **업종(행)×시도(열) wide 피벗**, 값=사업자수.
>   **생존율 없음** → store_count(진입량)만. 단일 store_count 컬럼이 없으면 시도열 합으로 산출.
> - `nts_survival`(국세청 TASIS/보도자료): 업종 + 1/3/5년 생존율(별도 파일).
> - `kostat`(통계청 기업생멸/KOSIS): **항목(행)×연도(열)** item×year 구조. KSIC 대분류 ×
>   {활동/신생/소멸 기업수, 신생률, 소멸률, 1/3/5년 생존율}. 신생=개업·소멸=폐업으로 매핑.
>   ⚠️ **전체 기업 단위**(자영업 only 아님)·**1년 시차** → 자영업 특화엔 golmok/nts 우선.
> - `nicebizmap`(나이스비즈맵/나이스지니데이타): **행정동×업종×기준연월** 카드기반 추정매출.
>   점포수·추정매출금액·매출건수·객단가 → Top10은 **추정매출·점포수**(객단가는 합산 매출/건수
>   로 재계산). ⚠️ **폐업/생존 미포함**(매출/수요 신호) · 미검증(⚠️) 민간. 보고서 병합 시 개·폐업 흡수.

### 다운로드 → 배치 → 실행
1. **골목상권**: data.seoul.go.kr **OA-15577** → `backend/data/golmok_store.csv`.
   → 폐업률·프랜차이즈 비중 Top10. (`profile: golmok`)
2. **국세청 신규사업자**: data.go.kr **15048948** → `backend/data/nts100_newbiz.csv`.
   → 진입 많은 업종 Top10. (`profile: nts100`)
3. **국세청 생존율**: 국세통계포털(TASIS) → `backend/data/nts_survival.csv`.
   → 1/3년 생존율 Top10. (`profile: nts_survival`)
4. **기업생멸(KOSIS)**: kosis.kr 기업생멸행정통계 표 → `backend/data/kostat_demography.csv`.
   → 소멸률·생존율 Top10. (`profile: kostat`, `load_business_demography(path, year=)`로 연도 선택)
5. config의 `data.source: aggregate` + `aggregate.profile` + `aggregate.path` 설정 후 `python train.py`.

### 컬럼 매핑(원본 → 정규)
| 정규 컬럼 | golmok(OA-15577) | nts100(15048948) | nts_survival(TASIS) |
|---|---|---|---|
| industry | 서비스_업종_코드_명 | 업종 | 업종 |
| region | 상권_코드_명 | (시도=열, wide) | — |
| store_count | 점포_수 (신버전 전체_점포_수) | 시도열 합(또는 계/전국) | — |
| franchise_count / similar_count | 프랜차이즈_점포_수 / 유사_업종_점포_수 | — | — |
| opening_rate / closure_rate | **개업_율**(율) / **폐업_률**(률) | — | — |
| survival_1y/3y/5y | (없음) | (없음) | 1/3/5년생존율 |

- **개업'율' vs 폐업'률'** 표기 불일치를 양쪽 후보로 흡수. 컬럼명 버전 차이도 공백무시 다중후보.
- **wide 피벗 흡수**: nts100은 업종코드·기준연월 등 비값 컬럼을 제외하고 시도(숫자)열을 행별 합산.
- `franchise_share = 프랜차이즈_점포_수 / 점포_수` 자동 파생 → 프랜차이즈 vs 독립 분석에 직결.
- 생존율 %는 0~1로 자동 정규화. category(대분류)는 업종명으로 보강(`schema.INDUSTRIES` prior).
- **kostat(item×year)**: `산업분류별(1)`·`항목`·연도열(2022,2023…) 자동 인식 → 항목 부분일치
  (활동/신생/소멸기업·신생률/소멸률·N년생존율)로 canonical 매핑, 연도열 콤마·따옴표 흡수.
  `load_business_demography(path, year=2023)`로 코호트 연도 지정(미지정 시 최신).
- 구조 샘플: `golmok_sample.csv` · `nts100_newbiz_sample.csv` · `nts_survival_sample.csv` ·
  `kostat_demography_sample.csv`(**값은 예시**).

## M2b 스냅샷→이벤트 변환 가이드

소진공 상가(상권)정보(15083033)는 **그 시점 영업 중인 점포 목록** 스냅샷만 제공(폐업일자 없음).
`src/data/snapshot.py`가 여러 분기 스냅샷을 **상가업소번호**로 매칭해 폐업이벤트·영업기간을 구성한다.

### 다운로드 → 배치 → 실행
1. data.go.kr **15083033**에서 **여러 분기** 상가정보 CSV 다운로드(최소 2개 분기).
   파일명에 `YYYYMM`(예: `..._상가(상권)정보_서울_202403.csv`) 포함 → 분기 자동 인식.
2. `backend/data/store_info/` 에 모두 저장(`data/`는 git 무시).
3. config `data.source: snapshots`, `snapshots.dir`, `snapshots.cohort: entrants`.
4. `python train.py` → 실데이터 KM 생존율·업종 Top10.

### 판정 규칙(점포별 등장 분기 집합)
| 산출 | 정의 |
|---|---|
| entry/last_month | 첫/마지막 등장 분기 |
| closed(폐업) | 마지막 등장 < 최종 스냅샷 분기 → 이후 소멸 |
| censored(생존) | 최종 스냅샷에 존재(우측절단) |
| duration_months | (last−entry) + (폐업 시 분기간격/2 보정) |

### 컬럼 매핑(상가정보 → 정규)
| 정규 | 원본 후보 |
|---|---|
| store_id | 상가업소번호 |
| industry | 상권업종중분류명 / 소분류명 / 대분류명 |
| category | 상권업종대분류명 |
| region | 시군구명 / 시도명 |

### 대안: LOCALDATA(인허가 개·폐업일자) — 권장
행안부 인허가데이터(`source: localdata`, `src/data/localdata.py`)는 **인허가일자·폐업일자가
명시**돼 스냅샷 매칭 없이 바로 이벤트 패널을 만든다(동일 분석 레이어 호환). 표준 컬럼
(인허가일자/폐업일자/영업상태명/업태구분명/주소)을 흡수하고 시군구를 주소에서 추출하며,
`region_covariates` 설정 시 Cox·분류기까지. 추적기간이 길어 통계력이 스냅샷보다 훨씬 높다.

### ⚠️ 한계(반드시 인지)
- **좌측절단**: 첫 스냅샷에 이미 존재하는 점포는 개업시점 불명 → `cohort='entrants'`(첫 스냅샷
  이후 진입만)로 제거하는 것이 통계적으로 옳다. `'all'`은 편향 경고와 함께 t0=첫등장 가정.
- **소멸≠폐업**: 데이터 누락·점포 이전·업종변경도 소멸로 보일 수 있음(상가업소번호 안정성 가정).
- **분기 해상도**: 영업기간 ±3개월. 중간 누락 후 재등장은 min~max 연속 존재로 처리.
- **공변량 부재**: 임대료·금리·소득·인구는 상가정보에 없음 → Cox/분류기는 외부 조인(M3) 필요.
- 구조 검증용 미니 스냅샷: `backend/tests/fixtures/snapshots/`(컬럼 동일, **값은 예시**).

## M3a 공변량 조인 가이드

상가정보 스냅샷 패널엔 한국은행(2017) Cox 공변량 중 **동종업체수만** 산출 가능
(`snapshot.py`가 진입분기 지역×업종 밀도로 직접 계산). 나머지는 외부 지표를 지역키로 조인한다.
`src/data/covariates.py::attach_covariates(panel, region_table, national)`.

| Cox 공변량 | 단위 | 출처 | 조달 방식 |
|---|---|---|---|
| competitor_count | 점포 | 상가정보 자체 | 스냅샷에서 자동 산출 |
| local_population | 지역 | 행안부 주민등록인구(시군구) | region 키 조인 |
| income_per_capita | 지역 | 통계청 지역소득/개인소득 | region 키 조인 |
| rent | 지역 | 한국부동산원 상업용부동산 임대동향 | region 키 조인 |
| loan_rate | 전국 | 한국은행 가중평균 대출금리 | config 상수(전국) |
| labor_cost | 전국 | 최저임금 기반 프록시 | config 상수(전국) |

- 지역표 CSV(`시군구명, 주민등록인구, 1인당개인소득, 평균임대료`)를 `data/region_covariates.csv`에 두고
  config `snapshots.region_covariates`/`national` 설정 → Cox·분류기가 실데이터로 적합.
- **전국 상수(loan_rate/labor_cost)는 지역 변동이 없어 Cox 회귀에선 제외**(분류기엔 상수 전달).
- Cox는 lifelines 없이 numpy로 구현(Breslow 동률+Newton-Raphson). 합성 패널에서 한국은행
  6개 공변량 부호(임대료·금리·인건비·동종업체수 ↑위험, 인구·소득 ↓위험)를 모두 복원해 검증됨.
- 구조 검증용 지역표: `backend/tests/fixtures/region_covariates.csv`(**값은 예시**).

## M3b 시계열 비교 트랙(LSTM) 가이드

조사 미해결질문 Q2(동일 데이터셋에서 Cox vs ML vs LSTM 직접 비교)에 대한 실행 가능한 답.
`src/data/sequences.py` + `src/models/sequence.py`(torch) + `src/evaluation/compare.py`.

- **합성 벤치마크**(`source: sequences`): 동종업체수 궤적에 추세(slope) 신호를 심어,
  요약통계 GBM·Cox vs 원궤적 LSTM의 식별력을 동일 분할로 비교. 예시 결과(추세 내장):
  Cox≈0.82(비례위험 정확특정) ≥ LSTM≈0.82(추세 표현학습) > GBM≈0.78(요약피처).
- **실데이터 어댑터** `build_sequences_from_snapshots(snapshots, window, horizon)`:
  관측창(window 분기) 동종업체수 궤적을 피처, 진입+horizon 시점 생존을 라벨로 구성.
  **라벨 누수 방지**: 피처는 관측창에서만, 라벨은 그 이후 시점. horizon 미관측 점포는 제외.
- 한계: 상가정보의 점포별 시계열 신호는 동종업체수 궤적이 사실상 전부 → 입력이 얇다.
  매출·유동인구 등 시계열(카드사·핀다)을 결합하면 LSTM 이득이 커질 여지(M4).
- torch 미설치 시 LSTM은 자동 제외(Cox/GBM만 비교). Cox는 numpy 구현(lifelines 불요).

## M4 DACON FUNDA 매출 어댑터 가이드

DACON #140472(FUNDA 후원, ✅검증)은 점포별 카드 거래 로그다. 매출예측 대회용이라 폐업
라벨은 없지만 **거래 중단을 폐업 프록시**로 삼아 월매출 궤적 시퀀스를 구성한다 →
M3b LSTM 트랙에 '두꺼운' 실 시계열 입력 공급. `src/data/funda.py`.

- `load_funda_transactions(path)`: store_id·transacted_date·amount·region 정규화(월 인덱스화).
- `funda_to_sequences(tx, window, horizon)`: 첫거래+window개월 월매출=피처,
  첫거래+horizon 시점 거래지속=라벨(누수 방지, horizon>window). → `SequenceDataset`.
- ⚠️ '거래중단=폐업'은 프록시(환불·휴업·데이터절단과 미구분). 해석 주의.
- 다운로드: dacon.io #140472 `funda_train.csv` → `backend/data/`. 컬럼명이 다르면
  `FUNDA_MAPPING` 후보에 추가. 구조 샘플: `backend/tests/fixtures/funda_sample.csv`.

## 카드사·캐시노트 매출 어댑터 가이드

KB/신한/하나/BC카드 가맹점 매출 데이터와 한국신용데이터(캐시노트) 매출 내보내기는 점포별
카드 결제(승인) 흐름이다. FUNDA와 동일 구조라 **매출 중단을 폐업 프록시**로 삼아 월매출
궤적 시퀀스를 구성하고 `funda_to_sequences`를 그대로 재사용한다. `src/data/cardsales.py`.

- `load_card_sales(path, source="auto")`: store_id·month·amount·region·business 정규화 →
  FUNDA와 동일 스키마 반환(→ `funda_to_sequences`에 바로 투입). `source`는 컬럼 시그니처로 자동 판별.
  - `card`(카드사 가맹점 패널): 가맹점번호·기준연월(YYYYMM)·매출금액·매출건수·취소금액·가맹점업종·시군구.
    다점포×월 → 모델 비교용 시퀀스.
  - `cashnote`(캐시노트 내보내기): 가맹점명·승인일자(YYYY-MM-DD)·카드사·구분(승인/취소)·승인금액.
    보통 단일 점포×일 → 그 점포의 추세/서빙 입력.
- 날짜는 YYYYMM(월집계)·YYYYMMDD/YYYY-MM-DD(일집계) 모두 흡수. 취소는 '취소금액' 컬럼이면 차감,
  '구분'이 취소/환불이면 음수 처리 → 월 합산 시 순매출로 정산.
- ⚠️ '매출중단=폐업'은 프록시(휴업·정산주기 변경·데이터절단과 미구분). 또한 카드사·캐시노트는
  **미검증(⚠️) 민간 소스**로 컬럼명이 계약·버전마다 달라 후보 매핑을 넓게 둔다.
- 구조 샘플: `backend/tests/fixtures/card_sample.csv`, `cashnote_sample.csv`.
  스키마 충실 더미: `python scripts/make_sample_realdata.py` → `data/card_sales.csv`,`cashnote_sales.csv`.

> 미확보(⚠️) 나이스비즈맵은 자격증명/라이선스 필요로 본 단계 미연결. 카드사·캐시노트는
> 어댑터(`cardsales.py`)를 갖췄으며, 계약/내보내기로 실파일 확보 시 같은 경로에 두면 동작.

## 데이터 단위·결합 가이드
- **개별 사업자 생존추적**: 통계청 SBR(승인 필요) · 행안부 인허가(개·폐업일) · 서울신용보증재단
- **업종×지역 집계**: 서울 골목상권 · 국세청 100대 업종 (스냅샷/집계)
- **프랜차이즈 vs 독립**: 공정위 가맹 API(업종별 폐점률) + 국세청 생존율
- **스냅샷→이벤트 변환**: 소진공 분기 상가정보를 시점 누적 매칭(상가업소번호 키)하여 폐업 이벤트 구성
