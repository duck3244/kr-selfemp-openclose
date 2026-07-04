"""통계청 기업생멸행정통계(KOSIS) 어댑터 — 집계 소스 확장.

KOSIS 표 다운로드는 다른 소스와 형식이 다르다: **항목(item)이 행, 연도가 여러 열**로
펼쳐진 item×year 구조다. 한 산업이 여러 행(활동/신생/소멸 기업수·신생률·소멸률·1~5년
생존율)을 갖고, 각 행은 연도 열에 값이 들어간다. 이를 산업 단위 tidy 표로 변환한다.

신생=개업, 소멸=폐업 의미가 일치하므로 aggregate.py canonical을 재사용한다:
    활동기업수 → store_count   신생기업수 → opening_count   신생률 → opening_rate
    소멸기업수 → closure_count 소멸률 → closure_rate         1/3/5년 생존율 → survival_*

⚠️ 기업생멸은 **전체 기업 단위**(자영업 only 아님)이고 **1년 시차**(2024 리포트의 생존율은
2018·2022 코호트)다. 산업분류도 KSIC 대분류라 자영업 특화는 골목/국세청이 더 적합.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .aggregate import _normalize_rate, _pick, _read_table

_ENCODINGS = ("utf-8-sig", "cp949")
_YEAR_RE = re.compile(r"(19|20)\d{2}")

# 항목명(공백·단위 제거 후 부분일치) → canonical 컬럼.
_ITEM_RULES: list[tuple[str, str]] = [
    ("활동기업", "store_count"),
    ("신생기업", "opening_count"),
    ("신생률", "opening_rate"),
    ("소멸기업", "closure_count"),
    ("소멸률", "closure_rate"),
    ("1년생존", "survival_1y"),
    ("3년생존", "survival_3y"),
    ("5년생존", "survival_5y"),
]
_COUNT_ITEMS = {"store_count", "opening_count", "closure_count"}
_SURV_ITEMS = {"survival_1y", "survival_3y", "survival_5y"}


def _match_item(item: str) -> str | None:
    key = re.sub(r"\s+|\(.*?\)", "", str(item))  # 공백·괄호단위 제거.
    for needle, canon in _ITEM_RULES:
        if needle in key:
            return canon
    return None


def _clean_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(
        s.astype(str).str.replace(",", "", regex=False).str.replace("%", "", regex=False)
        .str.strip().replace({"-": None, "X": None, "…": None, "": None}),
        errors="coerce",
    )


def load_business_demography(
    path: str | Path, year: int | None = None
) -> pd.DataFrame:
    """KOSIS 기업생멸 표(item×year) → 산업 단위 tidy 집계 표.

    Args:
        path: KOSIS 다운로드 CSV/XLSX.
        year: 대상 연도(없으면 최신 연도 열 자동 선택).

    Returns:
        industry + (store_count/opening_count/closure_count/opening_rate/
        closure_rate/survival_1y/3y/5y) 중 존재하는 컬럼. aggregate_top10 호환.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"기업생멸 데이터 경로 없음: {path}. docs/DATASETS.md M2a(kostat) 참고."
        )
    raw = _read_table(path, _ENCODINGS)

    ind_col = _pick(raw, ["산업분류별(1)", "산업별", "산업분류별", "산업", "산업_분류"])
    item_col = _pick(raw, ["항목", "항목별", "지표", "지표별"])
    if ind_col is None or item_col is None:
        raise ValueError(
            f"기업생멸 표 형식 아님(산업/항목 컬럼 필요). 원본={list(raw.columns)[:12]}..."
        )

    year_cols = [c for c in raw.columns if _YEAR_RE.search(str(c))]
    if not year_cols:
        raise ValueError("연도 열을 찾지 못함(예: 2022, 2023). KOSIS 표 형식 확인.")
    target = _select_year_col(year_cols, year)

    raw = raw.copy()
    raw["_canon"] = raw[item_col].map(_match_item)
    raw = raw[raw["_canon"].notna()]

    records: dict[str, dict] = {}
    for ind_raw, canon, val in zip(
        raw[ind_col], raw["_canon"], raw[target], strict=True
    ):
        ind = str(ind_raw).strip()
        rec = records.setdefault(ind, {"industry": ind})
        rec[canon] = val

    out = pd.DataFrame(list(records.values()))
    for col in _COUNT_ITEMS:
        if col in out.columns:
            out[col] = _clean_num(out[col]).astype("Int64")
    for col in ("opening_rate", "closure_rate"):
        if col in out.columns:
            out[col] = _clean_num(out[col])
    for col in _SURV_ITEMS:
        if col in out.columns:
            out[col] = _normalize_rate(out[col], is_percent=True)
    return out.reset_index(drop=True)


def _select_year_col(year_cols: list[str], year: int | None) -> str:
    """대상 연도 열 선택. year 지정 시 해당 연도 포함 열, 없으면 최신 연도."""
    def yr(c: str) -> int:
        return int(_YEAR_RE.search(str(c)).group())

    if year is not None:
        for c in year_cols:
            if yr(c) == year:
                return c
        raise ValueError(f"연도 {year} 열 없음. 가용={sorted({yr(c) for c in year_cols})}")
    return max(year_cols, key=yr)
