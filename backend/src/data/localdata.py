"""행안부 지방행정 인허가데이터(LOCALDATA) 어댑터 — 직접 이벤트 패널.

LOCALDATA(localdata.go.kr, data.go.kr 일원화)는 점포별 **인허가일자·폐업일자가 명시된**
개별 인허가 레코드다. 스냅샷 매칭(M2b) 없이 개업/폐업 시점에서 영업기간과 폐업 이벤트를
바로 구성할 수 있어 KM·Cox·분류기에 가장 깨끗한 실데이터 패널을 제공한다.

표준 컬럼(CSV, cp949): 개방서비스명, 인허가일자, 영업상태명, 상세영업상태명, 폐업일자,
지번주소, 도로명주소, 사업장명, 업태구분명, 좌표정보(x/y) 등. 영업상태명 예: 영업/정상,
폐업, 취소/말소, 휴업.

판정: closed = 폐업일자 존재 or 영업상태명에 '폐업/말소'. duration = (폐업일 또는 관측종료 −
인허가일). 인허가일 결측 행은 제외. 날짜는 'YYYY-MM-DD'·'YYYYMMDD'·'YYYYMMDDhhmmss' 모두 흡수.

⚠️ '취소/말소'·'휴업'은 폐업과 의미가 다를 수 있다(기본은 폐업일자+'폐업'만 폐업으로 간주).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .aggregate import _pick, _read_table

_ENCODINGS = ("cp949", "utf-8-sig")  # LOCALDATA CSV는 보통 cp949(euc-kr).

LOCALDATA_MAPPING: dict[str, list[str]] = {
    "open_date": ["인허가일자", "인허가일", "허가일자", "apvPermYmd"],
    "close_date": ["폐업일자", "dcbYmd"],
    "state": ["영업상태명", "trdStateNm", "상세영업상태명", "dtlStateNm"],
    "industry": ["업태구분명", "uptaeNm", "개방서비스명", "opnSvcNm"],
    "name": ["사업장명", "bplcNm"],
    "addr_road": ["도로명주소", "도로명전체주소", "rdnWhlAddr"],
    "addr_jibun": ["지번주소", "소재지전체주소", "siteWhlAddr"],
    "store_id": ["관리번호", "mgtNo"],
}
_DAYS_PER_MONTH = 30.44


def _parse_dates(s: pd.Series) -> pd.Series:
    """'YYYY-MM-DD'·'YYYYMMDD'·'YYYYMMDDhhmmss' 등 → datetime(앞 8자리 사용)."""
    digits = s.astype(str).str.replace(r"\D", "", regex=True)
    return pd.to_datetime(digits.str[:8], format="%Y%m%d", errors="coerce")


def _extract_sigungu(addr: str) -> str:
    """주소에서 시군구 추출(시도 다음, 시/군/구로 끝나는 첫 토큰)."""
    if not isinstance(addr, str) or not addr.strip():
        return "미상"
    toks = addr.split()
    for t in toks[1:]:
        if t.endswith(("구", "시", "군")):
            return t
    return toks[0] if toks else "미상"


def load_localdata(
    path: str | Path, observation_end: str | None = None
) -> pd.DataFrame:
    """LOCALDATA 인허가 CSV → 점포 단위 생존 패널.

    Args:
        path: LOCALDATA 다운로드 CSV/XLSX.
        observation_end: 우측절단 관측종료일('YYYY-MM-DD'). 없으면 데이터 내 최신일.

    Returns:
        store_id, industry, region, open_date, close_date, duration_months, closed.
        industry_summary/kaplan_meier/typology_breakdown와 호환.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"LOCALDATA 경로 없음: {path}. docs/DATASETS.md M2(localdata) 참고."
        )
    raw = _read_table(path, _ENCODINGS)
    out = pd.DataFrame()
    for canon, cands in LOCALDATA_MAPPING.items():
        src = _pick(raw, cands)
        if src is not None:
            out[canon] = raw[src]
    if "open_date" not in out.columns:
        raise ValueError(
            f"인허가일자 컬럼을 찾지 못함. 후보={LOCALDATA_MAPPING['open_date']}, "
            f"원본={list(raw.columns)[:12]}..."
        )

    out["open_date"] = _parse_dates(out["open_date"])
    out = out[out["open_date"].notna()].copy()
    out["close_date"] = (
        _parse_dates(out["close_date"]) if "close_date" in out.columns else pd.NaT
    )

    state = out["state"] if "state" in out.columns else pd.Series("", index=out.index)
    state_closed = state.astype(str).str.contains("폐업|말소", na=False)
    out["closed"] = out["close_date"].notna() | state_closed

    # 관측종료(우측절단 기준): 지정값 또는 데이터 내 최신 일자.
    end = (
        pd.Timestamp(observation_end)
        if observation_end
        else pd.concat([out["open_date"], out["close_date"]]).max()
    )
    eff_end = out["close_date"].where(out["closed"], end)
    eff_end = eff_end.fillna(end)
    out["duration_months"] = (
        (eff_end - out["open_date"]).dt.days / _DAYS_PER_MONTH
    ).clip(lower=0).round(1)

    # 지역(시군구): 도로명 우선, 없으면 지번.
    addr = out["addr_road"] if "addr_road" in out.columns else None
    if addr is None and "addr_jibun" in out.columns:
        addr = out["addr_jibun"]
    out["region"] = addr.map(_extract_sigungu) if addr is not None else "미상"

    if "industry" not in out.columns:
        out["industry"] = "미상"
    else:
        out["industry"] = out["industry"].astype(str).str.strip().replace("", "미상")
    if "store_id" not in out.columns:
        out["store_id"] = [f"L{i:07d}" for i in range(len(out))]
    out["store_id"] = out["store_id"].astype(str)

    cols = ["store_id", "industry", "region", "open_date", "close_date",
            "duration_months", "closed"]
    return out[cols].reset_index(drop=True)
