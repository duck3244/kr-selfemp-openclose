"""실데이터 연결 워크스루용 스키마 충실 샘플 생성기.

실제 공공/대회 데이터를 받을 수 없을 때, 각 소스(골목상권 집계 · 상가정보 분기 스냅샷 ·
지역 공변량 · DACON FUNDA 거래로그)와 **동일한 컬럼 스키마**의 샘플을 backend/data/에
생성한다. 이로써 어댑터 배선을 end-to-end로 dry-run할 수 있다.

⚠️ 값은 검증용 예시(placeholder)이며 공식 통계가 아니다. 실파일을 같은 경로에 덮어쓰면
config 변경 없이 그대로 동작한다.

실행: python scripts/make_sample_realdata.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
SIGUNGU = ["강남구", "마포구", "종로구", "송파구", "성동구", "관악구"]
INDUSTRIES = {
    "한식음식점": ("음식", 0.46), "커피음료": ("음식", 0.49), "주점": ("음식", 0.43),
    "분식": ("음식", 0.45), "통신판매업": ("소매", 0.46), "편의점": ("소매", 0.62),
    "미용업": ("서비스", 0.60), "병의원": ("서비스", 0.85),
}
RNG = np.random.default_rng(20240627)


def make_golmok(path: Path) -> int:
    """서울 골목상권 상권분석서비스(점포-상권, OA-15577) 실제 스키마.

    실제 컬럼: 기준_년분기_코드, 상권_구분_코드_명, 상권_코드_명, 서비스_업종_코드_명,
    점포_수, 유사_업종_점포_수, 개업_율(율), 개업_점포_수, 폐업_률(률), 폐업_점포_수,
    프랜차이즈_점포_수. ⚠️ 생존율 컬럼은 OA-15577에 없음(국세청/사이트 표시값).
    """
    rows = []
    for sangwon in [f"{g}{i}" for g in ("강남", "마포", "종로") for i in (1, 2)]:
        for ind, (_, s3) in INDUSTRIES.items():
            store = int(RNG.integers(20, 150))
            fr_ratio = 0.5 if ind in ("편의점", "커피음료") else 0.12  # 업종별 프랜차이즈 성향.
            closure_rate = round(float((1 - s3) * 18 + RNG.normal(0, 1)), 1)
            rows.append({
                "기준_년분기_코드": 20244,
                "상권_구분_코드_명": "골목상권",
                "상권_코드_명": sangwon,
                "서비스_업종_코드_명": ind,
                "점포_수": store,
                "유사_업종_점포_수": int(store * RNG.uniform(2, 4)),
                "개업_율": round(float(RNG.uniform(4, 13)), 1),
                "개업_점포_수": int(store * RNG.uniform(0.04, 0.13)),
                "폐업_률": max(closure_rate, 0.5),
                "폐업_점포_수": int(store * max(closure_rate, 0.5) / 100),
                "프랜차이즈_점포_수": int(store * fr_ratio * RNG.uniform(0.7, 1.2)),
            })
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return len(rows)


def make_snapshots(dirpath: Path, n_stores: int = 600) -> int:
    """소진공 상가정보(15083033) 스키마: 분기별 영업 점포 스냅샷 4개."""
    dirpath.mkdir(parents=True, exist_ok=True)
    quarters = ["202312", "202403", "202406", "202409"]
    inds = list(INDUSTRIES)
    # 점포별 진입분기·수명(분기) 부여 → 분기별 활성 여부 결정.
    entry = RNG.integers(0, 3, size=n_stores)          # 0~2분기 진입.
    stores = []
    for i in range(n_stores):
        ind = inds[RNG.integers(len(inds))]
        s3 = INDUSTRIES[ind][1]
        # 3년 생존율 → 분기 생존확률 근사 → 기하분포 수명.
        q_surv = s3 ** (1 / 12)
        life = int(RNG.geometric(1 - q_surv))           # 분기 단위 수명.
        stores.append((f"S{i:07d}", ind, INDUSTRIES[ind][0],
                       SIGUNGU[RNG.integers(len(SIGUNGU))], entry[i], life))
    total = 0
    for qi, q in enumerate(quarters):
        rows = [
            {"상가업소번호": sid, "상호명": f"{ind}_{sid[-4:]}",
             "상권업종대분류명": cat, "상권업종중분류명": ind, "시군구명": gu}
            for sid, ind, cat, gu, e, life in stores
            if e <= qi <= e + life            # 진입~소멸 사이면 그 분기에 영업.
        ]
        pd.DataFrame(rows).to_csv(dirpath / f"소상공인_상가정보_{q}.csv",
                                  index=False, encoding="utf-8-sig")
        total += len(rows)
    return total


def make_nts_newbiz(path: Path) -> int:
    """국세청 100대 신규사업자(15048948) 실제 형식: 업종(행)×시도(열) wide 피벗."""
    sido = ["서울", "부산", "대구", "인천", "광주", "대전"]
    rows = []
    for ind in INDUSTRIES:
        row = {"업종": ind, "업종코드": f"Q{list(INDUSTRIES).index(ind):02d}"}
        for s in sido:
            row[s] = int(RNG.integers(80, 2200))
        rows.append(row)
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return len(rows)


def make_nts_survival(path: Path) -> int:
    """국세청 100대 생존율(TASIS/보도자료) 형식: 업종 + 1/3/5년 생존율(%)."""
    rows = []
    for ind, (_, s3) in INDUSTRIES.items():
        rows.append({
            "업종": ind,
            "1년생존율": round(min((s3 + 0.25) * 100, 99.0), 1),
            "3년생존율": round(s3 * 100, 1),
            "5년생존율": round(max(s3 - 0.13, 0.05) * 100, 1),
        })
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return len(rows)


def make_kostat_demography(path: Path) -> int:
    """통계청 기업생멸행정통계(KOSIS) 형식: 항목(행)×연도(열) item×year.

    KSIC 대분류 산업 × {활동/신생/소멸 기업수, 신생률, 소멸률, 1/3/5년 생존율}.
    """
    ksic = {"도매 및 소매업": 0.43, "숙박 및 음식점업": 0.36,
            "제조업": 0.55, "전기, 가스, 증기업": 0.79, "보건업 및 사회복지": 0.63}
    rows = []
    for ind, s3 in ksic.items():
        active = int(RNG.integers(50_000, 1_200_000))
        birth = int(active * RNG.uniform(0.12, 0.20))
        death = int(active * (1 - s3) * 0.3)
        vals = {
            "활동기업수 (개)": active, "신생기업수 (개)": birth,
            "신생률 (%)": round(birth / active * 100, 1),
            "소멸기업수 (개)": death, "소멸률 (%)": round(death / active * 100, 1),
            "1년 생존율 (%)": round(min((s3 + 0.22) * 100, 95), 1),
            "3년 생존율 (%)": round(s3 * 100, 1),
            "5년 생존율 (%)": round(max(s3 - 0.12, 0.05) * 100, 1),
        }
        for item, v in vals.items():
            rows.append({"산업분류별(1)": ind, "항목": item, "단위": "",
                         "2022": v, "2023": v})
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return len(rows)


def make_region_covariates(path: Path) -> int:
    """지역 공변량 스키마: 시군구 × 인구·소득·임대료."""
    rows = [{
        "시군구명": gu,
        "주민등록인구": int(RNG.integers(140_000, 670_000)),
        "1인당개인소득": int(RNG.integers(2600, 3200)),
        "평균임대료": round(float(RNG.uniform(5.5, 9.8)), 1),
    } for gu in SIGUNGU]
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return len(rows)


def make_localdata(path: Path, n_stores: int = 600) -> int:
    """행안부 인허가데이터(LOCALDATA) 표준 스키마: 개업·폐업일자 명시 개별 레코드."""
    uptae = {"한식": 0.46, "커피숍": 0.49, "호프/통닭": 0.43,
             "분식": 0.45, "제과점": 0.55, "편의점": 0.62}
    obs_end = pd.Timestamp("2024-12-31")
    rows = []
    for i in range(n_stores):
        ind = list(uptae)[RNG.integers(len(uptae))]
        gu = SIGUNGU[RNG.integers(len(SIGUNGU))]
        open_dt = pd.Timestamp("2013-01-01") + pd.Timedelta(
            days=int(RNG.integers(0, 365 * 8)))
        # 월 위험 → 지수 수명.
        m_surv = uptae[ind] ** (1 / 36)
        life_m = float(RNG.exponential(1.0 / max(1 - m_surv, 1e-3)))
        close_dt = open_dt + pd.Timedelta(days=int(life_m * 30.44))
        closed = close_dt <= obs_end
        rows.append({
            "개방서비스명": "일반음식점", "관리번호": f"M{i:07d}",
            "인허가일자": open_dt.strftime("%Y-%m-%d"),
            "영업상태명": "폐업" if closed else "영업",
            "상세영업상태명": "폐업" if closed else "영업",
            "폐업일자": close_dt.strftime("%Y-%m-%d") if closed else "",
            "지번주소": f"서울특별시 {gu} 어딘가동 {i}",
            "도로명주소": f"서울특별시 {gu} 어딘가로 {i}",
            "사업장명": f"{ind}_{i:04d}", "업태구분명": ind,
        })
    pd.DataFrame(rows).to_csv(path, index=False, encoding="cp949")
    return len(rows)


def make_funda(path: Path, n_stores: int = 300) -> int:
    """DACON FUNDA(#140472) 스키마: 점포별 카드 거래로그(월 1행 단순화)."""
    inds = list(INDUSTRIES)
    rows = []
    for i in range(n_stores):
        ind = inds[RNG.integers(len(inds))]
        level = float(RNG.uniform(300, 2200))
        stop = 12 if RNG.random() > 0.3 else int(RNG.integers(4, 10))  # 30% 조기 폐업.
        for m in range(1, min(stop, 12) + 1):
            rows.append({
                "store_id": i, "card_id": f"c{i}_{m}",
                "transacted_date": f"2019-{m:02d}-{RNG.integers(1, 28):02d}",
                "transacted_time": "12:00", "installment_term": 0,
                "region": SIGUNGU[RNG.integers(len(SIGUNGU))],
                "type_of_business": ind,
                "amount": int(level * RNG.uniform(0.8, 1.2)),
            })
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return len(rows)


def make_card(path: Path, n_stores: int = 400) -> int:
    """카드사 가맹점 매출 패널: 다점포×월(기준연월) 집계.

    실제 형식: 가맹점번호, 기준연월(YYYYMM), 가맹점업종, 시군구, 매출금액, 매출건수, 취소금액.
    ⚠️ 폐업(매출중단) 점포는 중단 직전 3개월 매출 하락 패턴을 심는다 → LSTM/GBM이 신호를
    잡을 수 있게(실 카드 데이터의 폐업 전 매출감소를 모사). 실파일엔 자체 패턴이 담긴다.
    """
    inds = list(INDUSTRIES)
    months = [f"2023{m:02d}" for m in range(1, 13)] + [f"2024{m:02d}" for m in range(1, 13)]
    rows = []
    for i in range(n_stores):
        ind = inds[RNG.integers(len(inds))]
        gu = SIGUNGU[RNG.integers(len(SIGUNGU))]
        level = float(RNG.uniform(3_000_000, 20_000_000))
        closes = RNG.random() < 0.30                       # 30% 매출중단(폐업 프록시).
        stop = int(RNG.integers(7, len(months) - 1)) if closes else len(months)
        for mi, ym in enumerate(months[:stop]):
            decay = 0.5 ** max(0, mi - (stop - 4)) if closes else 1.0  # 마지막 3개월 하락.
            cnt = int(level * decay / 9000 * RNG.uniform(0.9, 1.1))
            rows.append({
                "가맹점번호": f"M{i:05d}", "기준연월": ym,
                "가맹점업종": ind, "시군구": gu,
                "매출금액": int(level * decay * RNG.uniform(0.9, 1.1)),
                "매출건수": cnt,
                "취소금액": int(level * decay * RNG.uniform(0, 0.05)),
            })
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return len(rows)


def make_nicebizmap(path: Path) -> int:
    """나이스비즈맵(나이스지니데이타) 상권정보: 행정동×업종×기준연월 카드기반 추정매출.

    실제 항목: 기준연월, 시군구명, 행정동명, 업종명, 점포수(표본), 추정매출금액, 매출건수, 객단가.
    ⚠️ 매출/수요 신호이며 폐업/생존율은 미포함(상권분석 보고서 병합 시 별도 제공).
    """
    dongs = [("강남구", "역삼1동"), ("마포구", "서교동"),
             ("관악구", "행운동"), ("성동구", "성수1가1동")]
    rows = []
    for ym in ("202405", "202406"):
        for gu, dong in dongs:
            for ind in INDUSTRIES:
                stores = int(RNG.integers(10, 60))
                ticket = int(RNG.uniform(3000, 12000))       # 객단가(원).
                cnt = int(stores * RNG.uniform(2000, 6000))  # 표본 매출건수.
                rows.append({
                    "기준연월": ym, "시군구명": gu, "행정동명": dong,
                    "업종명": ind, "점포수": stores,
                    "추정매출금액": ticket * cnt, "매출건수": cnt, "객단가": ticket,
                })
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return len(rows)


def make_cashnote(path: Path, n_days: int = 180) -> int:
    """캐시노트 매출 내보내기: 단일 점포×일(승인일자) 카드매출 로그.

    실제 형식: 가맹점명, 승인일자(YYYY-MM-DD), 카드사, 구분(승인/취소), 승인금액, 승인건수.
    캐시노트는 0~24시 승인 기준 일집계, 취소는 최초 승인일자의 '취소' 매출로 반영.
    """
    cards = ["신한", "삼성", "KB국민", "현대", "BC"]
    base = pd.Timestamp("2024-01-01")
    rows = []
    for d in range(n_days):
        day = (base + pd.Timedelta(days=d)).strftime("%Y-%m-%d")
        for _ in range(int(RNG.integers(2, 5))):           # 하루 여러 카드사 승인.
            rows.append({
                "가맹점명": "행복카페", "승인일자": day,
                "카드사": cards[RNG.integers(len(cards))], "구분": "승인",
                "승인금액": int(RNG.uniform(20_000, 90_000)),
                "승인건수": int(RNG.integers(3, 20)),
            })
        if RNG.random() < 0.15:                            # 15% 일자에 취소 발생.
            rows.append({
                "가맹점명": "행복카페", "승인일자": day,
                "카드사": cards[RNG.integers(len(cards))], "구분": "취소",
                "승인금액": int(RNG.uniform(10_000, 40_000)), "승인건수": 1,
            })
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return len(rows)


def main() -> None:
    DATA.mkdir(exist_ok=True)
    print(f"[생성] {DATA}")
    print(f"  골목상권 점포-상권    golmok_store.csv      : {make_golmok(DATA / 'golmok_store.csv')}행")
    print(f"  국세청 신규사업자     nts100_newbiz.csv     : {make_nts_newbiz(DATA / 'nts100_newbiz.csv')}행(업종×시도 wide)")
    print(f"  국세청 생존율         nts_survival.csv      : {make_nts_survival(DATA / 'nts_survival.csv')}행")
    print(f"  기업생멸(KOSIS)       kostat_demography.csv : {make_kostat_demography(DATA / 'kostat_demography.csv')}행(항목×연도)")
    print(f"  상가정보 분기 스냅샷  store_info/*.csv      : {make_snapshots(DATA / 'store_info')}행(4분기 합)")
    print(f"  지역 공변량          region_covariates.csv : {make_region_covariates(DATA / 'region_covariates.csv')}행")
    print(f"  행안부 인허가         localdata.csv         : {make_localdata(DATA / 'localdata.csv')}행(개·폐업일자)")
    print(f"  FUNDA 거래로그       funda_train.csv       : {make_funda(DATA / 'funda_train.csv')}행")
    print(f"  카드사 가맹점 매출    card_sales.csv        : {make_card(DATA / 'card_sales.csv')}행(다점포×월)")
    print(f"  캐시노트 매출 내보내기 cashnote_sales.csv    : {make_cashnote(DATA / 'cashnote_sales.csv')}행(단일점포×일)")
    print(f"  나이스비즈맵 상권정보  nicebizmap.csv        : {make_nicebizmap(DATA / 'nicebizmap.csv')}행(행정동×업종×월 추정매출)")
    print("⚠️ 값은 스키마 검증용 예시. 실파일을 같은 경로에 덮어쓰면 config 변경 없이 동작.")


if __name__ == "__main__":
    main()
