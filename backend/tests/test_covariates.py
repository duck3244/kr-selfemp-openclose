"""공변량 조인 테스트 — M3a."""

from pathlib import Path

import pytest

from src.data import (
    attach_covariates,
    build_panel_from_snapshots,
    load_region_covariates,
)
from src.data.aggregate import _read_table

FIX = Path(__file__).parent / "fixtures"
SNAP_DIR = FIX / "snapshots"


@pytest.fixture(scope="module")
def region_table():
    return load_region_covariates(FIX / "region_covariates.csv")


@pytest.fixture(scope="module")
def panel():
    snaps = {
        f.name[-10:-4]: _read_table(f, ("utf-8-sig", "cp949"))
        for f in sorted(SNAP_DIR.glob("*.csv"))
    }
    return build_panel_from_snapshots(snaps, cohort="all")


def test_region_table_normalized(region_table):
    assert {"region", "local_population", "income_per_capita", "rent"} <= set(
        region_table.columns
    )
    assert region_table.loc[region_table["region"] == "강남구", "rent"].iloc[0] == 9.5


def test_snapshot_panel_has_competitor_count(panel):
    # 스냅샷에서 동종업체수(진입분기 지역×업종 밀도)가 산출된다.
    assert "competitor_count" in panel.columns
    assert (panel["competitor_count"] >= 1).all()


def test_attach_joins_region_and_national(panel, region_table):
    enriched = attach_covariates(
        panel, region_table, national={"loan_rate": 5.1, "labor_cost": 210.0}
    )
    for col in ("local_population", "income_per_capita", "rent", "loan_rate",
                "labor_cost", "competitor_count"):
        assert col in enriched.columns
    # 종로구 점포는 종로구 인구가 조인된다.
    jong = enriched[enriched["region"] == "종로구"]
    assert (jong["local_population"] == 142000).all()
    # 전국 상수는 브로드캐스트.
    assert (enriched["loan_rate"] == 5.1).all()


def test_unmatched_region_warns(panel):
    # 빈 지역표 → 전 지역 미매칭 경고.
    import pandas as pd

    empty = pd.DataFrame(
        {"region": ["없는구"], "local_population": [1], "income_per_capita": [1],
         "rent": [1.0]}
    )
    with pytest.warns(UserWarning, match="미매칭"):
        attach_covariates(panel, empty)
