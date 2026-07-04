"""스냅샷→이벤트 변환 — M2b 코어.

소진공 상가(상권)정보(data.go.kr 15083033)는 분기마다 **그 시점 영업 중인 점포 목록**
스냅샷만 제공한다(폐업일자 없음). 여러 분기 스냅샷을 상가업소번호로 매칭해
*등장(entry)·소멸(disappearance)*로 폐업 이벤트와 영업기간을 구성한다.

판정 규칙(점포별 등장 분기 집합 기준):
    entry_month   = 첫 등장 분기
    last_month    = 마지막 등장 분기
    closed        = last_month < 최종 스냅샷 분기  (이후 사라짐 → 폐업으로 추정)
    censored      = 최종 스냅샷에 존재  (아직 영업 중, 우측절단)
    duration      = (last_month - entry_month) (+ 폐업 시 분기간격/2; 구간 중간점)

좌측절단(left-truncation): 첫 스냅샷에 이미 존재하는 점포는 실제 개업 시점을 알 수 없어
영업기간이 과소추정된다. 기본 cohort='entrants'는 첫 스냅샷 이후 신규 진입 점포만 남겨
좌측절단을 제거한다(생존분석에 통계적으로 옳은 코호트). cohort='all'은 편향 경고와 함께
모든 점포를 첫 등장=t0으로 가정한다.

한계: '소멸≠폐업'(데이터 누락·이전·업종변경 가능), 분기 해상도(±3개월), 중간 누락 후
재등장은 min~max 연속 존재로 처리(데이터 노이즈로 간주). 상가업소번호가 안정적 키라고 가정.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from .aggregate import _pick, _read_table

# 상가정보 원본 → 정규 컬럼 후보(공백 무시 매칭).
STORE_INFO_MAPPING: dict[str, list[str]] = {
    "store_id": ["상가업소번호", "상가_업소_번호", "상가업소_번호"],
    "industry": ["상권업종중분류명", "상권업종소분류명", "상권업종대분류명", "표준산업분류명"],
    "category": ["상권업종대분류명"],
    "region": ["시군구명", "시군구_명", "시도명"],
}

_ENCODINGS = ("utf-8-sig", "cp949")
_PERIOD_RE = re.compile(r"(\d{6})")  # 파일명에서 YYYYMM 추출.


def period_to_month(label: str | int) -> int:
    """분기/월 라벨을 절대 월 인덱스(year*12+month)로 변환.

    지원: 'YYYYMM'(6자리, MM=01~12) · 'YYYYQ'(5자리, Q=1~4) · 정수.
    """
    s = str(label).strip()
    if len(s) == 6 and s.isdigit():  # YYYYMM
        return int(s[:4]) * 12 + int(s[4:6])
    if len(s) == 5 and s.isdigit():  # YYYYQ → 분기말 월(Q*3)
        return int(s[:4]) * 12 + int(s[4]) * 3
    raise ValueError(f"분기/월 라벨 형식 불명: {label!r} (YYYYMM 또는 YYYYQ 기대)")


def _normalize_store_df(df: pd.DataFrame) -> pd.DataFrame:
    """스냅샷 원본 → store_id/industry/category/region 정규 컬럼."""
    out = pd.DataFrame()
    for canon, candidates in STORE_INFO_MAPPING.items():
        src = _pick(df, candidates)
        if src is not None:
            out[canon] = df[src]
    if "store_id" not in out.columns:
        raise ValueError(
            f"상가업소번호 컬럼을 찾지 못함. 후보={STORE_INFO_MAPPING['store_id']}, "
            f"원본 컬럼={list(df.columns)[:12]}..."
        )
    out["store_id"] = out["store_id"].astype(str).str.strip()
    if "industry" not in out.columns:
        out["industry"] = "미상"
    if "category" not in out.columns:
        out["category"] = "미상"
    if "region" not in out.columns:
        out["region"] = "미상"
    return out.drop_duplicates(subset="store_id")


def build_panel_from_snapshots(
    snapshots: dict[str, pd.DataFrame], cohort: str = "entrants"
) -> pd.DataFrame:
    """분기 스냅샷 집합 → 점포 단위 생존 패널.

    Args:
        snapshots: {분기라벨: 스냅샷 DataFrame}. 라벨은 YYYYMM/YYYYQ.
        cohort: "entrants"(첫 스냅샷 이후 진입만; 좌측절단 제거) | "all".

    Returns:
        컬럼: store_id, industry, category, region, entry_month, last_month,
        duration_months, closed, is_entrant. industry_summary/kaplan_meier와 호환.
    """
    if cohort not in ("entrants", "all"):
        raise ValueError(f"cohort must be 'entrants' or 'all', got {cohort!r}")
    if len(snapshots) < 2:
        raise ValueError("스냅샷이 2개 미만 — 이벤트를 구성할 수 없음(최소 2개 분기 필요).")

    frames = []
    for label, df in snapshots.items():
        norm = _normalize_store_df(df)
        norm["period_month"] = period_to_month(label)
        frames.append(norm)
    allrows = pd.concat(frames, ignore_index=True).sort_values("period_month")

    months = sorted(allrows["period_month"].unique())
    first_snap, last_snap = months[0], months[-1]
    # 분기 간격(개월) = 인접 스냅샷 차의 중앙값(보통 3). 폐업 구간 중간점 보정에 사용.
    interval = float(np.median(np.diff(months))) if len(months) > 1 else 3.0

    # 점포별 첫 등장 속성 + 등장 구간(min/max).
    agg = (
        allrows.groupby("store_id")
        .agg(
            industry=("industry", "first"),
            category=("category", "first"),
            region=("region", "first"),
            entry_month=("period_month", "min"),
            last_month=("period_month", "max"),
        )
        .reset_index()
    )
    agg["is_entrant"] = agg["entry_month"] > first_snap
    agg["closed"] = agg["last_month"] < last_snap
    observed = (agg["last_month"] - agg["entry_month"]).astype(float)
    # 폐업 점포는 last 이후 다음 분기에서 부재 확인 → 구간 중간점(+interval/2) 보정.
    agg["duration_months"] = observed + np.where(agg["closed"], interval / 2.0, 0.0)

    # competitor_count(동종업체수) — 진입 분기에 같은 지역×업종으로 영업 중인 점포 수.
    # 상가정보에서 직접 산출 가능한 유일한 한국은행 Cox 공변량(자기 포함 밀도).
    active = (
        allrows.groupby(["period_month", "region", "industry"]).size().rename("cc")
    ).reset_index()
    agg = agg.merge(
        active,
        left_on=["entry_month", "region", "industry"],
        right_on=["period_month", "region", "industry"],
        how="left",
    ).drop(columns="period_month")
    agg["competitor_count"] = agg["cc"].fillna(1).astype(int)
    agg = agg.drop(columns="cc")

    if cohort == "entrants":
        panel = agg[agg["is_entrant"]].reset_index(drop=True)
        if panel.empty:
            raise ValueError(
                "진입 코호트가 비어 있음 — 모든 점포가 첫 스냅샷에 존재(좌측절단). "
                "더 이른 스냅샷을 추가하거나 cohort='all' 사용."
            )
    else:
        n_trunc = int((~agg["is_entrant"]).sum())
        if n_trunc:
            warnings.warn(
                f"cohort='all': {n_trunc}개 점포가 첫 스냅샷에 존재(좌측절단) → "
                f"영업기간 과소추정. 생존분석엔 cohort='entrants' 권장.",
                stacklevel=2,
            )
        panel = agg.reset_index(drop=True)

    return panel


def load_snapshot_dir(
    directory: str | Path, cohort: str = "entrants", glob: str = "*.csv"
) -> pd.DataFrame:
    """디렉토리의 분기별 상가정보 파일들을 읽어 생존 패널 구성.

    각 파일명에서 YYYYMM(6자리)을 분기 라벨로 추출한다
    (예: '..._상가(상권)정보_서울_202403.csv' → 202403).
    """
    directory = Path(directory)
    if not directory.exists():
        raise FileNotFoundError(
            f"스냅샷 디렉토리 없음: {directory}. docs/DATASETS.md M2b 안내 참고."
        )
    files = sorted(directory.glob(glob))
    if not files:
        raise FileNotFoundError(f"스냅샷 파일 없음: {directory}/{glob}")

    snapshots: dict[str, pd.DataFrame] = {}
    for f in files:
        m = _PERIOD_RE.search(f.name)
        if not m:
            warnings.warn(f"파일명에서 분기(YYYYMM) 추출 실패 → 건너뜀: {f.name}", stacklevel=2)
            continue
        snapshots[m.group(1)] = _read_table(f, _ENCODINGS)
    return build_panel_from_snapshots(snapshots, cohort=cohort)
