"""집계(aggregate) 실데이터 로더 — M2a.

서울 골목상권(OA-15577)·국세청 100대 생활업종(15048948 등)은 점포 단위 패널이
아니라 **업종(×지역×분기) 집계**다. 생존율·폐업률·점포수가 이미 산출되어 제공되므로
KM/Cox로 재추정하지 않고 그대로 분석 레이어에 공급한다(개별 생존추적은 M2b).

이 모듈은 출처별 원본 컬럼명을 정규(canonical) 스키마로 매핑하는 프로파일을 두어,
사용자가 data.go.kr/golmok에서 받은 CSV·XLSX를 그대로 적재할 수 있게 한다.

정규 스키마(canonical columns):
    industry              업종명(필수)
    category              대분류(음식/소매/서비스 등; 없으면 매핑표로 보강)
    region                지역(선택; 골목상권은 상권/자치구, 국세청은 시도)
    period                기준 시점(선택; 예: 20241 = 2024 1분기)
    store_count           점포수
    opening_rate          개업률(%)
    closure_rate          폐업률(%)
    survival_1y/3y/5y     1/3/5년 생존율(0~1 또는 %; %는 자동 정규화)
    avg_operating_months  평균 영업기간(개월)
    sales_amount          추정매출금액(나이스비즈맵 등; 합산)
    sales_count           매출건수(합산)
    avg_ticket            객단가/결제단가(합산 매출/건수로 재계산)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .schema import INDUSTRIES

CANONICAL_COLS = (
    "industry",
    "category",
    "region",
    "period",
    "store_count",
    "franchise_count",
    "similar_count",
    "opening_count",
    "closure_count",
    "opening_rate",
    "closure_rate",
    "franchise_share",
    "survival_1y",
    "survival_3y",
    "survival_5y",
    "avg_operating_months",
    "sales_amount",
    "sales_count",
    "avg_ticket",
)

# 합산 대상(개수·금액) vs 가중평균 대상(비율·단가). aggregate_to_industry에서 구분 사용.
_COUNT_COLS = ("store_count", "franchise_count", "similar_count",
               "opening_count", "closure_count", "sales_amount", "sales_count")
_RATE_COLS = ("opening_rate", "closure_rate", "survival_1y", "survival_3y",
              "survival_5y", "avg_operating_months", "avg_ticket")

# 업종명 → 대분류 보강용(정규 업종 prior와 동일 출처). 부분일치로 category 채움.
_CATEGORY_HINTS: dict[str, str] = {ind: str(m["category"]) for ind, m in INDUSTRIES.items()}


@dataclass(frozen=True)
class SourceProfile:
    """출처별 원본→정규 컬럼 매핑.

    key는 정규 컬럼, value는 원본 컬럼 후보 목록(첫 매칭 사용). 원본 컬럼명이
    버전마다 미세하게 달라 후보를 여러 개 둔다. 선택 컬럼은 없으면 건너뛴다.
    """

    name: str
    mapping: dict[str, list[str]]
    # 생존율이 % 스케일(0~100)로 들어오면 True → 0~1로 정규화.
    survival_is_percent: bool = True
    encodings: tuple[str, ...] = field(default_factory=lambda: ("utf-8-sig", "cp949"))
    # wide(피벗) 파일 대응: 단일 컬럼으로 못 잡는 값을 잔여 숫자열 합으로 채운다.
    # 예) 국세청 15048948은 업종(행) × 시도(열) → store_count = 시도열 합.
    wide_value: str | None = None
    wide_exclude: tuple[str, ...] = ()  # 합산에서 제외할 비값 컬럼(코드·합계 등).


# 서울 골목상권 상권분석서비스(점포-상권, OA-15577) — 상권×업종×분기 집계.
# 실제 컬럼: 기준_년분기_코드, 상권_코드_명, 서비스_업종_코드_명, 점포_수, 유사_업종_점포_수,
# 개업_율(율), 개업_점포_수, 폐업_률(률), 폐업_점포_수, 프랜차이즈_점포_수.
# ⚠️ OA-15577엔 생존율 컬럼이 없다(생존율은 nts100/국세청 또는 사이트 표시값). 개업'율'·폐업'률'
# 표기 불일치와 신버전 '전체_점포_수' 모두 후보로 흡수.
GOLMOK = SourceProfile(
    name="golmok",
    mapping={
        "industry": ["서비스_업종_코드_명", "서비스업종코드명", "업종명"],
        "region": ["상권_코드_명", "상권코드명", "상권_구분_코드_명", "자치구_코드_명"],
        "period": ["기준_년분기_코드", "기준_년_분기_코드", "기준년분기코드"],
        "store_count": ["점포_수", "전체_점포_수", "점포수"],
        "franchise_count": ["프랜차이즈_점포_수", "프랜차이즈점포수"],
        "similar_count": ["유사_업종_점포_수", "유사업종점포수"],
        "opening_count": ["개업_점포_수", "개업점포수"],
        "closure_count": ["폐업_점포_수", "폐업점포수"],
        "opening_rate": ["개업_율", "개업_률", "개업률"],   # 원본은 '개업_율'(율).
        "closure_rate": ["폐업_률", "폐업_율", "폐업률"],   # 원본은 '폐업_률'(률).
        # OA-15577 미포함이나, 생존율 병합 파일이면 흡수.
        "survival_1y": ["1년_생존율", "1년생존율"],
        "survival_3y": ["3년_생존율", "3년생존율"],
        "survival_5y": ["5년_생존율", "5년생존율"],
        "avg_operating_months": ["평균_영업_개월", "평균영업개월", "운영_영업_개월_평균"],
    },
)

# 국세청 100대 생활업종 — 신규사업자/사업자 현황(15048948/15061118).
# 실제 파일은 업종(행, 100개) × 시도(열) wide 피벗, 값=사업자수. 단일 store_count 컬럼이
# 없으면 시도열 합으로 산출(합계/계 컬럼이 있으면 그것을 우선 사용).
# ⚠️ 이 파일엔 생존율이 없다 → 생존율은 nts_survival 프로파일.
NTS100 = SourceProfile(
    name="nts100",
    mapping={
        "industry": ["업종", "업종명", "업종_명", "생활업종명"],
        "store_count": ["전국", "합계", "계", "총계", "소계", "사업자수",
                        "신규사업자수", "신규_사업자_수"],
    },
    wide_value="store_count",
    wide_exclude=("업종코드", "업종_코드", "코드", "순위", "기준연월", "연도", "년도"),
)

# 국세청 100대 생활업종 생존율(TASIS/보도자료) — 업종 + 1/3/5년 생존율(%).
NTS_SURVIVAL = SourceProfile(
    name="nts_survival",
    mapping={
        "industry": ["업종", "업종명", "업종_명", "생활업종명"],
        "survival_1y": ["1년생존율", "1년_생존율", "1년"],
        "survival_3y": ["3년생존율", "3년_생존율", "3년"],
        "survival_5y": ["5년생존율", "5년_생존율", "5년"],
    },
)

# 나이스비즈맵(나이스지니데이타) 상권정보 — 행정동×업종×기준연월 카드기반 **추정매출** 집계.
# 실제 항목: 기준연월, 시군구명, 행정동명, 업종명, 점포수(표본), 추정매출금액, 매출건수, 객단가(결제단가).
# ⚠️ NICE 상권정보의 핵심은 매출/수요 신호이지 폐업/생존이 아니다 → closure_rate/survival은
# 기본 미포함(상권분석 보고서 병합 파일이면 흡수). Top10은 추정매출·점포수로 산출.
NICEBIZMAP = SourceProfile(
    name="nicebizmap",
    mapping={
        "industry": ["업종명", "업종", "서비스업종", "업종_명", "상권업종명"],
        "region": ["행정동명", "읍면동명", "행정동", "상권명", "시군구명", "시군구"],
        "period": ["기준_년월", "기준연월", "기준년월", "기준월"],
        "store_count": ["점포수", "표본점포수", "가맹점수", "점포_수", "표본_점포_수"],
        "sales_amount": ["추정매출금액", "추정_매출_금액", "매출금액", "월매출금액", "추정매출"],
        "sales_count": ["매출건수", "결제건수", "추정_매출_건수", "매출_건수"],
        "avg_ticket": ["객단가", "결제단가", "평균_결제_금액", "건당매출"],
        # 상권분석 보고서 병합 시 개·폐업 흡수(선택).
        "opening_rate": ["개업률", "개업_률", "창업률"],
        "closure_rate": ["폐업률", "폐업_률"],
    },
)

PROFILES: dict[str, SourceProfile] = {
    GOLMOK.name: GOLMOK, NTS100.name: NTS100, NTS_SURVIVAL.name: NTS_SURVIVAL,
    NICEBIZMAP.name: NICEBIZMAP,
}


def _read_table(path: Path, encodings: tuple[str, ...]) -> pd.DataFrame:
    """CSV/XLSX 자동 판별 + 한글 인코딩 폴백 읽기."""
    if path.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(path)
    last_err: Exception | None = None
    for enc in encodings:
        try:
            return pd.read_csv(path, encoding=enc)
        except (UnicodeDecodeError, UnicodeError) as e:  # 인코딩 불일치 → 다음 후보.
            last_err = e
    raise UnicodeError(
        f"인코딩 판별 실패({path.name}): 시도 {encodings}. 원본 인코딩 확인 필요."
    ) from last_err


def _pick(df: pd.DataFrame, candidates: list[str]) -> str | None:
    """후보 컬럼명 중 데이터프레임에 존재하는 첫 컬럼 반환(공백 제거 비교)."""
    norm = {c.replace(" ", ""): c for c in df.columns}
    for cand in candidates:
        key = cand.replace(" ", "")
        if key in norm:
            return norm[key]
    return None


def load_aggregate(path: str | Path, profile: str = "golmok") -> pd.DataFrame:
    """집계 실데이터를 정규 스키마로 적재.

    Args:
        path: data.go.kr/golmok에서 받은 CSV·XLSX 경로.
        profile: "golmok" | "nts100".

    Returns:
        CANONICAL_COLS 부분집합(존재하는 컬럼만)을 가진 DataFrame.
        industry는 필수이며 누락 시 ValueError.
    """
    # 기업생멸(KOSIS)은 item×year 구조 → 전용 로더로 위임.
    if profile == "kostat":
        from .kostat import load_business_demography

        return load_business_demography(path)

    if profile not in PROFILES:
        raise ValueError(
            f"profile must be one of {[*sorted(PROFILES), 'kostat']}, got {profile!r}"
        )
    prof = PROFILES[profile]
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"집계 데이터 경로 없음: {path}. docs/DATASETS.md의 다운로드 안내 참고."
        )

    raw = _read_table(path, prof.encodings)
    out = pd.DataFrame()
    mapped_srcs: set[str] = set()
    for canon, candidates in prof.mapping.items():
        src = _pick(raw, candidates)
        if src is not None:
            out[canon] = raw[src]
            mapped_srcs.add(src)

    # wide(피벗) 파일: 단일 컬럼으로 못 잡은 값을 잔여 숫자열 합으로 산출.
    if prof.wide_value and prof.wide_value not in out.columns:
        out[prof.wide_value] = _wide_sum(raw, mapped_srcs, prof.wide_exclude)

    if "industry" not in out.columns:
        raise ValueError(
            f"[{profile}] 업종 컬럼을 찾지 못함. 후보={prof.mapping['industry']}, "
            f"원본 컬럼={list(raw.columns)[:12]}..."
        )

    out["industry"] = out["industry"].astype(str).str.strip()
    if "category" not in out.columns:
        out["category"] = out["industry"].map(_match_category)

    for col in ("survival_1y", "survival_3y", "survival_5y"):
        if col in out.columns:
            out[col] = _normalize_rate(out[col], prof.survival_is_percent)
    for col in ("opening_rate", "closure_rate", "avg_operating_months",
                "avg_ticket", *_COUNT_COLS):
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")

    # 프랜차이즈 비중(독립 vs 프랜차이즈) — 골목상권에서 직접 산출.
    if "franchise_count" in out.columns and "store_count" in out.columns:
        out["franchise_share"] = (
            out["franchise_count"] / out["store_count"].clip(lower=1)
        ).round(4)

    return out.reset_index(drop=True)


def _wide_sum(raw: pd.DataFrame, used: set[str], exclude: tuple[str, ...]) -> pd.Series:
    """wide 피벗(업종×시도)의 잔여 숫자열을 행별 합산 → 값 컬럼.

    이미 매핑된 컬럼(used)·비값 컬럼(exclude, 공백무시)·비숫자열은 제외.
    """
    ex_norm = {e.replace(" ", "") for e in exclude}
    cols = []
    for c in raw.columns:
        if c in used or c.replace(" ", "") in ex_norm:
            continue
        num = pd.to_numeric(raw[c], errors="coerce")
        if num.notna().mean() >= 0.5:  # 과반이 숫자면 값 컬럼으로 간주(시도별 수치).
            cols.append(num)
    if not cols:
        return pd.Series([pd.NA] * len(raw))
    return pd.concat(cols, axis=1).sum(axis=1)


def _match_category(industry: str) -> str:
    for key, cat in _CATEGORY_HINTS.items():
        if key in industry or industry in key:
            return cat
    return "기타"


def _normalize_rate(s: pd.Series, is_percent: bool) -> pd.Series:
    """생존율을 0~1 스케일로 정규화. %표기/문자 '%' 혼입 모두 처리."""
    v = pd.to_numeric(
        s.astype(str).str.replace("%", "", regex=False).str.strip(), errors="coerce"
    )
    # 값이 1보다 크면 % 스케일로 간주(프로파일 플래그가 틀려도 자동 보정).
    if is_percent or (v.dropna() > 1.5).any():
        v = v / 100.0
    return v


def aggregate_to_industry(df: pd.DataFrame) -> pd.DataFrame:
    """지역×분기 집계를 업종 단위로 압축.

    골목상권처럼 상권×업종×분기로 잘게 쪼개진 표를 업종 Top10용으로 합산한다.
    개수(점포수·프랜차이즈·유사업종·개폐업점포수)는 합, 비율(개·폐업률·생존율·평균영업)은
    store_count 가중평균, franchise_share는 합산 개수에서 재계산.
    """
    if "industry" not in df.columns:
        raise ValueError("industry 컬럼 필요")
    w = "store_count" if "store_count" in df.columns else None
    count_cols = [c for c in _COUNT_COLS if c in df.columns]
    rate_cols = [c for c in _RATE_COLS if c in df.columns]

    records = []
    for ind, g in df.groupby("industry"):
        rec: dict[str, object] = {"industry": ind}
        if "category" in g.columns:
            rec["category"] = g["category"].iloc[0]
        for col in count_cols:
            rec[col] = int(pd.to_numeric(g[col], errors="coerce").fillna(0).sum())
        for col in rate_cols:
            rec[col] = round(_weighted_mean(g[col], g[w] if w else None), 4)
        if "franchise_count" in rec and "store_count" in rec and rec["store_count"]:
            rec["franchise_share"] = round(rec["franchise_count"] / rec["store_count"], 4)
        # 객단가는 가중평균 대신 합산 매출/건수로 정확히 재계산(둘 다 있을 때).
        if "sales_amount" in rec and "sales_count" in rec and rec["sales_count"]:
            rec["avg_ticket"] = round(rec["sales_amount"] / rec["sales_count"], 1)
        records.append(rec)
    res = pd.DataFrame(records)
    sort_key = "store_count" if "store_count" in res.columns else "industry"
    return res.sort_values(sort_key, ascending=False).reset_index(drop=True)


def _weighted_mean(values: pd.Series, weights: pd.Series | None) -> float:
    v = pd.to_numeric(values, errors="coerce")
    if weights is None:
        return float(v.mean())
    wnum = pd.to_numeric(weights, errors="coerce")
    mask = v.notna() & wnum.notna() & (wnum > 0)
    if not mask.any() or wnum[mask].sum() == 0:
        return float(v.mean())
    return float((v[mask] * wnum[mask]).sum() / wnum[mask].sum())
