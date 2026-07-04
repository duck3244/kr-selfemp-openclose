# 실데이터 연결 워크스루 (Real-Data Connection Guide)

합성으로 검증된 파이프라인을 **실데이터로 전환**하는 단계별 런북. 공공·민간 모든 소스 경로가
"파일을 정해진 경로에 두고 `config.data.source`(집계는 `profile`)만 바꾸면 동작"하도록 설계돼 있다.
집계(golmok·nts100·nts_survival·kostat·nicebizmap) · 이벤트(snapshot·localdata) · 매출궤적
(funda·card·cashnote) 경로를 모두 포함한다.

> 컬럼 매핑 상세는 [DATASETS.md](DATASETS.md)의 각 소스별 가이드(집계/스냅샷/공변량/FUNDA/카드·캐시노트) 참조.

## 0. 드라이런 (실파일 없이 배선 점검)

실제 다운로드 전, 스키마 충실 샘플로 전 경로를 미리 돌려볼 수 있다:

```bash
cd backend
python scripts/make_sample_realdata.py        # data/ 에 소스별 스키마 샘플 생성(값은 예시)
```
생성물: `golmok_store.csv`(OA-15577), `nts100_newbiz.csv`(업종×시도 wide),
`nts_survival.csv`, `kostat_demography.csv`(항목×연도), `store_info/*.csv`(4분기),
`localdata.csv`(개·폐업일자), `region_covariates.csv`, `funda_train.csv`,
`card_sales.csv`(카드사 다점포×월), `cashnote_sales.csv`(캐시노트 단일점포×일),
`nicebizmap.csv`(나이스비즈맵 행정동×업종×월 추정매출).
실파일을 같은 경로에 덮어쓰면 그대로 실데이터로 동작.

---

## 1. M2a — 집계(골목상권/국세청) → 업종 Top10

소스마다 지표·형식이 달라 **프로파일 5개**로 분리:

| profile | 다운로드 | 배치 | 형식 | 산출 |
|---|---|---|---|---|
| `golmok` | seoul **OA-15577** | `data/golmok_store.csv` | 상권×업종×분기 long | 폐업률·**프랜차이즈 비중** |
| `nts100` | data.go.kr **15048948** | `data/nts100_newbiz.csv` | **업종×시도 wide** | **진입량**(사업자수) |
| `nts_survival` | 국세통계포털(TASIS) | `data/nts_survival.csv` | 업종+생존율 | 1/3년 **생존율** |
| `kostat` | kosis.kr 기업생멸 | `data/kostat_demography.csv` | **항목×연도** item×year | 소멸률·생존율 |
| `nicebizmap` | 나이스비즈맵/금융데이터거래소 | `data/nicebizmap.csv` | **행정동×업종×월** | **추정매출**·점포수·객단가 |

```bash
python train.py --config configs/config.yaml   # source: aggregate, profile 지정
```
관측 출력(샘플):
- golmok: 폐업률 Top 주점·통신판매·분식, 프랜차이즈 비중 Top **커피음료·편의점**.
- nts_survival: 3년 생존율 최하 **주점(0.43)·분식(0.45)·한식(0.46)**.
- kostat: 소멸률 최고·3년생존 최저 **숙박음식(0.36)**, 최고 **전기가스(0.79)**.
- nicebizmap: 추정매출·점포수 Top10(폐업/생존 컬럼 없음 — 매출/수요 신호).

> ⚠️ **생존율은 골목/신규사업자 파일에 없다** — 국세청 `nts_survival`(TASIS 별도 파일)에서만.
> `nts100`은 **wide 피벗**(업종 행 × 시도 열)이라 어댑터가 시도열을 합산해 store_count 산출
> (업종코드·기준연월 등 비값 컬럼 제외). `개업_율`(율)/`폐업_률`(률) 표기 불일치도 흡수.
> `kostat`은 **항목×연도** 구조 → 신생=개업·소멸=폐업으로 매핑, 연도 미지정 시 최신 코호트.
> **전체 기업 단위·1년 시차**라 자영업 특화엔 golmok/nts 우선. 집계는 업종 단위라 KM/Cox·분류기 미적용.
> `nicebizmap`은 **추정매출/수요 신호**(폐업·생존 컬럼 없음) → 업종별 시장규모 Top10·향후 covariate 후보.

---

## 2. M2b — 상가정보 분기 스냅샷 → 폐업이벤트 → 개별 패널

| 항목 | 내용 |
|---|---|
| 다운로드 | data.go.kr **15083033** 상가(상권)정보, **여러 분기**(최소 2, 권장 8+) |
| 배치 | `data/store_info/*.csv`(파일명에 `YYYYMM`) |
| config | `source: snapshots`, `snapshots.dir`, `snapshots.cohort: entrants` |

```bash
python train.py --config configs/config.yaml   # source: snapshots
```
관측 출력(샘플 4분기): `414 점포(entrants) | 관측 폐업률 1.4%`.

> ⚠️ **핵심 교훈 — 분기 수가 곧 통계력**: 분기 4개면 추적기간이 짧아 폐업 이벤트가
> 거의 안 잡힌다(샘플에서 events=6). 의미 있는 생존/분류엔 **여러 해치 분기 누적**이 필수.
> 진입 코호트(`entrants`)는 좌측절단을 제거하지만 그만큼 관측창이 더 짧아진다.
> **→ 개·폐업일자가 명시된 LOCALDATA(아래 2-b)를 쓰면 스냅샷 추론 없이 바로 이벤트 구성
> (동일 샘플에서 events 6 → 482)으로 통계력이 훨씬 높다.**

## 2-b. LOCALDATA — 인허가 개·폐업일자 → 직접 이벤트 패널 (권장)

행안부 인허가데이터는 점포별 **인허가일자·폐업일자가 명시**돼 스냅샷 매칭이 불필요하다.
M2b 스냅샷의 상위 호환 — 같은 분석 레이어(KM·Cox·분류기)에 더 깨끗한 패널을 공급.

| 항목 | 내용 |
|---|---|
| 다운로드 | localdata.go.kr(→ data.go.kr 일원화) 업종/지역별 CSV(cp949) |
| 배치 | `data/localdata.csv` |
| config | `source: localdata`, `localdata.path`, `observation_end`(우측절단 기준일), `region_covariates` |

```bash
python train.py --config configs/config.yaml   # source: localdata
```
관측 출력(샘플 600건): 폐업률 80.3%, **events=482**, 3년생존 최저 호프/통닭(0.38)·최고 편의점(0.69).
`region_covariates` 설정 시 Cox·분류기까지 자동.

> ⚠️ 표준 컬럼 흡수: 인허가일자/폐업일자/영업상태명/업태구분명/도로명·지번주소. 날짜는
> `YYYY-MM-DD`·`YYYYMMDD`·`YYYYMMDDhhmmss` 모두 처리, 시군구는 주소에서 추출.
> closed = 폐업일자 존재 or 영업상태명 '폐업/말소'. '취소/말소·휴업'은 폐업과 다를 수 있어 주의.

---

## 3. M3a — 공변량 조인 → Cox·분류기 (실데이터 회귀)

상가정보엔 동종업체수만 있다. 지역 인구·소득·임대료를 조인해 한국은행 Cox 공변량을 복원.

| 항목 | 내용 |
|---|---|
| 다운로드 | 행안부 주민등록인구 / 통계청 지역소득 / 한국부동산원 임대동향(시군구) |
| 배치 | `data/region_covariates.csv`(`시군구명,주민등록인구,1인당개인소득,평균임대료`) |
| config | `snapshots.region_covariates`, `snapshots.national.{loan_rate,labor_cost}` |

스냅샷 소스 실행 시 공변량이 설정돼 있으면 자동으로 Cox + 분류기까지 적합한다.
관측 출력: `[M3a] 공변량 조인 완료 → Cox 비례위험(실데이터)` 표 + holdout 분류 평가.

> ⚠️ 이벤트 수가 적으면(위 4분기 사례) Cox 계수·분류 AUC는 무의미(z<1, AUC≈0.5).
> 분기를 충분히 모아 events가 수백 건 이상일 때 해석하라. 전국 상수(금리·인건비)는
> 지역 변동이 없어 Cox 공변량에서 자동 제외(분류기엔 상수로 전달).

---

## 4. M4 — DACON FUNDA 거래로그 → 매출궤적 시퀀스 → LSTM 비교

| 항목 | 내용 |
|---|---|
| 다운로드 | dacon.io **#140472** `funda_train.csv` |
| 배치 | `data/funda_train.csv` |
| 실행 | `funda_to_sequences` → `compare_sequence_models`(아래 스니펫) |

```python
from src.data import load_funda_transactions, funda_to_sequences
from src.evaluation import compare_sequence_models
tx = load_funda_transactions("./data/funda_train.csv")
ds = funda_to_sequences(tx, window=3, horizon=6)   # 매출 3개월 → 6개월 거래지속 라벨
print(compare_sequence_models(ds, test_size=0.3, seed=0))
```
관측 출력(샘플): 점포 300, 거래중단률 21%, GBM/LSTM AUC≈0.5(샘플은 매출↔폐업 신호 無).

> ⚠️ 샘플 생성기는 폐업을 매출과 무관히 부여 → 식별 불가. **실 FUNDA는 폐업 전 매출
> 하락 패턴이 담겨** LSTM/GBM이 신호를 잡는다. 'duration' 부재로 Cox는 이 경로 미적용.

---

## 5. 카드사·캐시노트 매출 → 매출궤적 시퀀스 → LSTM 비교

| 항목 | 내용 |
|---|---|
| 다운로드 | 카드사 가맹점 매출(계약/데이터마켓) 또는 캐시노트 앱 → 매출 자료 내보내기 |
| 배치 | `data/card_sales.csv`(다점포×월) 또는 `data/cashnote_sales.csv`(단일점포×일) |
| 실행 | `load_card_sales`(자동판별) → `funda_to_sequences` → `compare_sequence_models` |

```python
from src.data import load_card_sales, funda_to_sequences
from src.evaluation import compare_sequence_models
df = load_card_sales("./data/card_sales.csv")        # source="auto" → card/cashnote 판별
ds = funda_to_sequences(df, window=6, horizon=12)    # 6개월 매출 → 12개월 매출지속 라벨
print(compare_sequence_models(ds, test_size=0.3, seed=0))
```
관측 출력(샘플): 가맹점 400, 매출중단률 11%, GBM AUC≈0.70 · LSTM≈0.62
(샘플 생성기가 **폐업 직전 3개월 매출하락**을 심어 신호 식별 가능 — FUNDA 샘플과 차이).

- **취소(환불)**: '취소금액' 컬럼은 차감, '구분'이 취소/환불인 행은 음수 처리 → 월 순매출.
- **단일 점포 캐시노트**: 내보내기는 보통 한 점포 → 시퀀스 학습보단 그 점포의 추세/서빙 입력.
  다점포 시퀀스 비교는 카드사 가맹점 패널(`card`)을 사용.
- 컬럼명이 다르면 `cardsales.py`의 `CARD_MAPPING`/`CASHNOTE_MAPPING` 후보에 추가.

> ⚠️ '매출중단=폐업'은 프록시(휴업·정산주기 변경·데이터절단 미구분). 카드사·캐시노트는
> 미검증(⚠️) 민간 소스 — 컬럼·정산 규칙이 계약/버전마다 다르니 실파일로 매핑 재확인 권장.

---

## 트러블슈팅

| 증상 | 원인·조치 |
|---|---|
| `UnicodeError` | 원본이 cp949 → 로더가 utf-8-sig→cp949 자동 폴백. 그래도 실패 시 인코딩 변환 후 재배치 |
| `업종/상가업소번호 컬럼 못 찾음` | 버전별 컬럼명 차이 → `aggregate.py`/`snapshot.py`/`funda.py`/`cardsales.py`의 `*_MAPPING` 후보에 추가 |
| 폐업률 0%·AUC 0.5 | 분기/추적기간 부족 → 더 많은 분기·더 긴 관측창 확보 |
| 생존율 >100% | 원본 %스케일 이슈 → 로더가 0~1 자동정규화(1.5 초과 시 /100). 원본 점검 |
| `진입 코호트가 비어 있음` | 모든 점포가 첫 스냅샷에 존재(좌측절단) → 더 이른 분기 추가 또는 `cohort: all` |
| 카드/캐시노트 source 오판별 | `load_card_sales(path, source="card"\|"cashnote")`로 명시. 취소가 안 빠지면 '취소금액'/'구분' 컬럼명 확인 |

검증: `pytest` 102건 통과(어댑터·이벤트변환·공변량·시퀀스·FUNDA·카드/캐시노트·API 전부 포함).

