"""스냅샷→이벤트 변환 테스트 — M2b."""

from pathlib import Path

import pytest

from src.analysis import industry_summary
from src.data import (
    build_panel_from_snapshots,
    load_snapshot_dir,
    period_to_month,
)
from src.data.aggregate import _read_table

SNAP_DIR = Path(__file__).parent / "fixtures" / "snapshots"


@pytest.fixture(scope="module")
def snapshots():
    return {
        f.name[-10:-4]: _read_table(f, ("utf-8-sig", "cp949"))
        for f in sorted(SNAP_DIR.glob("*.csv"))
    }


def test_period_to_month():
    assert period_to_month("202403") == 2024 * 12 + 3
    assert period_to_month("20241") == 2024 * 12 + 3  # YYYYQ 분기말
    assert period_to_month("202406") - period_to_month("202403") == 3
    with pytest.raises(ValueError):
        period_to_month("2024")


def test_entrants_cohort_excludes_left_truncated(snapshots):
    # 첫 스냅샷(202403)에 존재하는 A/C/E는 제외, 진입 B/D만 남는다.
    panel = build_panel_from_snapshots(snapshots, cohort="entrants")
    assert set(panel["store_id"]) == {"B0002", "D0004"}
    assert panel["is_entrant"].all()


def test_closure_event_detection(snapshots):
    panel = build_panel_from_snapshots(snapshots, cohort="entrants").set_index("store_id")
    # B: 202406→202409 마지막 스냅샷까지 존재 → 우측절단(미폐업).
    assert not bool(panel.loc["B0002", "closed"])
    assert panel.loc["B0002", "duration_months"] == 3.0
    # D: 202406 단발 등장 후 소멸 → 폐업, 구간 중간점 보정(+1.5).
    assert bool(panel.loc["D0004", "closed"])
    assert panel.loc["D0004", "duration_months"] == pytest.approx(1.5)


def test_all_cohort_handles_gap_and_warns(snapshots):
    with pytest.warns(UserWarning, match="좌측절단"):
        panel = build_panel_from_snapshots(snapshots, cohort="all").set_index("store_id")
    assert len(panel) == 5
    # E: 202403 등장, 202406 누락, 202409 재등장 → min~max 연속 존재로 처리(미폐업).
    assert not bool(panel.loc["E0005", "closed"])
    assert panel.loc["E0005", "duration_months"] == 6.0
    # C: 202403~202406 후 소멸 → 폐업.
    assert bool(panel.loc["C0003", "closed"])


def test_panel_feeds_industry_summary(snapshots):
    # 산출 패널이 기존 분석 레이어(KM 기반 industry_summary)와 호환된다.
    panel = build_panel_from_snapshots(snapshots, cohort="all")
    summary = industry_summary(panel)
    assert {"industry", "store_count", "survival_3y", "closure_rate"} <= set(
        summary.columns
    )
    assert summary["store_count"].sum() == len(panel)


def test_load_snapshot_dir(snapshots):
    panel = load_snapshot_dir(SNAP_DIR, cohort="entrants")
    assert set(panel["store_id"]) == {"B0002", "D0004"}


def test_requires_two_snapshots(snapshots):
    one = {"202403": next(iter(snapshots.values()))}
    with pytest.raises(ValueError, match="2개"):
        build_panel_from_snapshots(one)


def test_missing_dir_raises():
    with pytest.raises(FileNotFoundError):
        load_snapshot_dir("no/such/dir")
