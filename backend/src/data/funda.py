"""DACON FUNDA 상점 매출 어댑터 — M4.

DACON #140472(FUNDA 후원) 데이터는 점포별 카드 거래 로그다. 매출 예측 대회용이라
폐업 라벨은 없으나, **거래 중단**을 폐업 프록시로 삼아 점포별 월매출 궤적을
SequenceDataset으로 변환한다 → M3b LSTM 트랙에 '두꺼운' 실 시계열 입력을 공급.

원본 컬럼(funda_train.csv): store_id, card_id, card_company, transacted_date,
transacted_time, installment_term, region, type_of_business, amount.

⚠️ 한계: FUNDA는 매출예측 데이터이지 폐업 데이터가 아니다. '거래 중단=폐업'은 프록시이며
환불(음수 amount)·휴업·데이터 종료 절단을 폐업과 구분하지 못한다. 해석 시 주의.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .aggregate import _pick, _read_table
from .sequences import SequenceDataset

_ENCODINGS = ("utf-8-sig", "cp949")

FUNDA_MAPPING: dict[str, list[str]] = {
    "store_id": ["store_id", "상점아이디", "상점_아이디"],
    "transacted_date": ["transacted_date", "거래일자", "거래_일자"],
    "amount": ["amount", "매출금액", "거래금액"],
    "region": ["region", "지역", "시도"],
    "business": ["type_of_business", "업종", "업종명"],
}


def load_funda_transactions(path: str | Path) -> pd.DataFrame:
    """FUNDA 거래 로그를 정규화(store_id, month, amount, region, business)."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"FUNDA 데이터 경로 없음: {path}. docs/DATASETS.md M4 안내 참고."
        )
    raw = _read_table(path, _ENCODINGS)
    out = pd.DataFrame()
    for canon, cands in FUNDA_MAPPING.items():
        src = _pick(raw, cands)
        if src is not None:
            out[canon] = raw[src]
    for req in ("store_id", "transacted_date", "amount"):
        if req not in out.columns:
            raise ValueError(
                f"필수 컬럼 누락: {req}. 후보={FUNDA_MAPPING[req]}, "
                f"원본={list(raw.columns)[:12]}..."
            )
    out["store_id"] = out["store_id"].astype(str).str.strip()
    dt = pd.to_datetime(out["transacted_date"], errors="coerce")
    out["month"] = dt.dt.year * 12 + dt.dt.month  # 절대 월 인덱스.
    out["amount"] = pd.to_numeric(out["amount"], errors="coerce").fillna(0.0).astype(float)
    if "region" not in out.columns:
        out["region"] = "미상"
    return out.dropna(subset=["month"]).reset_index(drop=True)


def funda_to_sequences(
    tx: pd.DataFrame, window: int = 6, horizon: int = 12
) -> SequenceDataset:
    """FUNDA 거래 → 월매출 궤적 시퀀스 + 거래중단(폐업 프록시) 라벨.

    각 점포의 첫 거래월부터 `window`개월 월매출을 피처, 첫거래+`horizon`월 시점의
    거래 지속을 라벨로 한다(라벨 누수 방지). 호라이즌 미관측 점포는 제외.

    Args:
        tx: load_funda_transactions 결과.
        window: 피처 관측 개월 수.
        horizon: 라벨 판정 개월 수(>window).
    """
    if horizon <= window:
        raise ValueError("horizon은 window보다 커야 함(라벨 누수 방지).")
    monthly = (
        tx.groupby(["store_id", "month"])["amount"].sum().rename("sales").reset_index()
    )
    global_last = int(monthly["month"].max())
    region_by_store = tx.groupby("store_id")["region"].first()

    sales_lookup = {
        (r.store_id, int(r.month)): float(r.sales)
        for r in monthly.itertuples(index=False)
    }
    span = monthly.groupby("store_id")["month"].agg(["min", "max"])

    seqs, regions, ys = [], [], []
    for sid, mm in span.iterrows():
        entry = int(mm["min"])
        last = int(mm["max"])
        if entry + horizon > global_last:
            continue  # 호라이즌 미관측 → 라벨 불명.
        traj = [sales_lookup.get((sid, entry + k), 0.0) for k in range(window)]
        ys.append(int(last < entry + horizon))  # 호라이즌 전 거래중단 = 폐업 프록시.
        seqs.append(traj)
        regions.append(region_by_store.get(sid, "미상"))

    if not seqs:
        raise ValueError("구성된 시퀀스 없음 — 데이터 기간/horizon 확인.")
    seq = np.asarray(seqs, dtype=float)[:, :, None]
    # 정적 공변량: 지역 코드(숫자화). 매출 수준은 seq에서 파생되므로 중복 회피.
    codes = pd.Categorical(regions).codes.astype(float)
    static = pd.DataFrame({"region_code": codes})
    return SequenceDataset(
        seq=seq, static=static, y=np.asarray(ys, dtype=int),
        feature_names=("monthly_sales",),
    )
