"""카드사·캐시노트 매출 어댑터 — 점포별 매출 궤적(LSTM 트랙).

KB/신한/하나/BC카드 가맹점 매출 데이터와 한국신용데이터(캐시노트) 매출 내보내기는
점포별 카드 결제(승인) 흐름이다. FUNDA와 동일하게 폐업 라벨이 없으나, **매출 중단**을
폐업 프록시로 삼아 점포별 월매출 궤적을 SequenceDataset으로 변환한다 → M3b LSTM 트랙에
실 시계열 입력을 공급(FUNDA의 `funda_to_sequences`를 그대로 재사용).

두 형식을 모두 흡수한다:
  - card     : 카드사 가맹점 패널(다점포×월) — 가맹점번호, 기준연월, 매출금액, 매출건수,
               가맹점업종, 시도/시군구. → 다점포 시퀀스(모델 비교용).
  - cashnote : 캐시노트 매출 내보내기(보통 단일 점포×일/월) — 승인일자, 승인금액,
               취소금액, 카드사. → 그 점포의 궤적(추세/서빙 입력용).

날짜는 'YYYYMM'·'YYYY-MM'·'YYYY.MM'(월집계)와 'YYYYMMDD'·'YYYY-MM-DD'(일집계) 모두 흡수.
취소(환불)는 별도 '취소금액' 컬럼이면 차감, '구분/매출구분'이 '취소/환불'이면 음수 처리 →
월 합산 시 순매출로 정산(캐시노트는 취소를 최초 승인일자의 '취소'매출로 반영).

⚠️ 한계(FUNDA와 동일): 이 데이터는 매출이지 폐업이 아니다. '매출 중단=폐업'은 프록시이며
휴업·정산주기 변경·데이터 절단을 폐업과 구분하지 못한다. 또한 카드사/캐시노트는 미검증(⚠️)
민간 소스로, 컬럼명이 계약·버전마다 달라 후보 매핑을 넓게 둔다. 해석 시 주의.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .aggregate import _pick, _read_table

_ENCODINGS = ("utf-8-sig", "cp949")  # 민간 export는 utf-8/euc-kr 혼재.

# 카드사 가맹점 패널: 다점포×월 집계.
CARD_MAPPING: dict[str, list[str]] = {
    "store_id": ["가맹점번호", "가맹점_번호", "가맹점ID", "가맹점id", "가맹점명",
                 "상호명", "merchant_id", "store_id"],
    "date": ["기준연월", "기준_년월", "매출년월", "매출_년월", "기준월", "년월", "ym"],
    "amount": ["매출금액", "매출_금액", "승인금액", "결제금액", "매출액", "amount"],
    "count": ["매출건수", "매출_건수", "승인건수", "결제건수", "건수"],
    "cancel": ["취소금액", "취소_금액", "환불금액"],
    "kind": ["구분", "매출구분", "승인구분"],
    "region": ["시군구", "시군구명", "시도", "시도명", "지역", "region"],
    "business": ["가맹점업종", "업종", "업종명", "가맹점_업종", "type_of_business"],
}

# 캐시노트 매출 내보내기: 보통 단일 점포×일(또는 월). 승인일자 기준.
CASHNOTE_MAPPING: dict[str, list[str]] = {
    "store_id": ["가맹점명", "상호명", "사업장명", "가맹점", "store_id"],
    "date": ["승인일자", "매출일자", "거래일자", "결제일자", "일자", "날짜", "date"],
    "amount": ["승인금액", "매출액", "매출금액", "결제금액", "amount"],
    "count": ["승인건수", "매출건수", "건수", "결제건수"],
    "cancel": ["취소금액", "취소액", "환불금액"],
    "kind": ["구분", "매출구분", "승인구분", "거래구분"],
    "card_company": ["카드사", "카드사명", "매입사"],
    "region": ["시군구", "시군구명", "지역", "주소", "region"],
    "business": ["업종", "업종명", "가맹점업종", "type_of_business"],
}

_PROFILES: dict[str, dict[str, list[str]]] = {
    "card": CARD_MAPPING,
    "cashnote": CASHNOTE_MAPPING,
}
# auto 판별용 시그니처 컬럼(공백무시 비교).
_CASHNOTE_HINTS = ("승인일자", "승인금액", "카드사", "매출일자")
_CARD_HINTS = ("가맹점번호", "기준연월", "매출년월", "가맹점ID")


def _detect_source(columns: list[str]) -> str:
    """컬럼 시그니처로 카드사/캐시노트 형식 자동 판별."""
    norm = {c.replace(" ", "") for c in columns}
    cash = sum(h.replace(" ", "") in norm for h in _CASHNOTE_HINTS)
    card = sum(h.replace(" ", "") in norm for h in _CARD_HINTS)
    return "cashnote" if cash > card else "card"


def _to_month_index(s: pd.Series) -> pd.Series:
    """'YYYYMM'·'YYYY-MM'·'YYYYMMDD'·'YYYY-MM-DD' → 절대 월 인덱스(year*12+month).

    숫자만 추출 후 길이로 분기: 6자리=YYYYMM(월집계), 8자리 이상=YYYYMMDD(일집계, 앞 6자리).
    """
    digits = s.astype(str).str.replace(r"\D", "", regex=True)
    head6 = digits.str[:6]  # 일집계든 월집계든 앞 6자리가 YYYYMM.
    valid = digits.str.len() >= 6
    year = pd.to_numeric(head6.str[:4], errors="coerce")
    month = pd.to_numeric(head6.str[4:6], errors="coerce")
    idx = year * 12 + month
    idx = idx.where(valid & month.between(1, 12))
    return idx


def load_card_sales(path: str | Path, source: str = "auto") -> pd.DataFrame:
    """카드사/캐시노트 매출 → 정규화(store_id, month, amount, region, business).

    FUNDA `load_funda_transactions`와 동일 스키마를 반환 → `funda_to_sequences`에 바로 투입.

    Args:
        path: 카드사 가맹점 매출 또는 캐시노트 내보내기 CSV/XLSX.
        source: "auto" | "card" | "cashnote". auto면 컬럼 시그니처로 판별.

    Returns:
        store_id, month(절대 월 인덱스), amount(순매출), region, business.
        취소금액 컬럼/'취소·환불' 구분은 차감하여 월 순매출로 정산.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"카드/캐시노트 데이터 경로 없음: {path}. docs/DATASETS.md 카드사·캐시노트 참고."
        )
    raw = _read_table(path, _ENCODINGS)

    if source == "auto":
        source = _detect_source(list(raw.columns))
    if source not in _PROFILES:
        raise ValueError(f"source must be auto|card|cashnote, got {source!r}")
    mapping = _PROFILES[source]

    out = pd.DataFrame()
    for canon, cands in mapping.items():
        src = _pick(raw, cands)
        if src is not None:
            out[canon] = raw[src]
    for req in ("date", "amount"):
        if req not in out.columns:
            raise ValueError(
                f"[{source}] 필수 컬럼 누락: {req}. 후보={mapping[req]}, "
                f"원본={list(raw.columns)[:12]}..."
            )

    out["month"] = _to_month_index(out["date"])
    amount = pd.to_numeric(out["amount"], errors="coerce").fillna(0.0).astype(float)
    # 취소 정산: 별도 취소금액 컬럼은 차감, '취소/환불' 구분 행은 음수로 반영.
    if "cancel" in out.columns:
        amount = amount - pd.to_numeric(out["cancel"], errors="coerce").fillna(0.0)
    if "kind" in out.columns:
        is_cancel = out["kind"].astype(str).str.contains("취소|환불", na=False)
        amount = amount.where(~is_cancel, -amount.abs())
    out["amount"] = amount

    # 단일 점포 export(캐시노트)는 가맹점 컬럼이 없을 수 있다 → 단일 store_id 부여.
    if "store_id" not in out.columns:
        out["store_id"] = "CN_0001"
    out["store_id"] = out["store_id"].astype(str).str.strip()
    if "region" not in out.columns:
        out["region"] = "미상"
    else:
        out["region"] = out["region"].astype(str).map(_first_region)
    if "business" not in out.columns:
        out["business"] = "미상"

    keep = ["store_id", "month", "amount", "region", "business"]
    return out.dropna(subset=["month"])[keep].reset_index(drop=True)


def _first_region(addr: str) -> str:
    """'서울특별시 강남구 ...' 주소면 시군구 토큰, 아니면 원값(시도/시군구명)."""
    if not isinstance(addr, str) or not addr.strip():
        return "미상"
    toks = addr.split()
    for t in toks[1:]:
        if t.endswith(("구", "시", "군")):
            return t
    return toks[0]
