"""end-to-end 파이프라인 실행 — 합성 데이터로 Top10 + 생존 + 폐업분류 검증.

사용:
    python train.py                      # 합성 데이터 기본 실행
    python train.py --config configs/config.yaml
"""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from src.analysis import aggregate_top10, top10, typology_breakdown
from src.data import (
    COX_COVARIATES,
    aggregate_to_industry,
    attach_covariates,
    generate_synthetic_panel,
    load_aggregate,
    load_localdata,
    load_real_panel,
    load_region_covariates,
    load_snapshot_dir,
    synthesize_sequences,
)
from src.evaluation import compare_sequence_models
from src.models import ClosureClassifier, cox_ph_fit


def run_cox_report(df, covariates: list[str]) -> None:
    """Cox PH 적합 결과(공변량 위험비) 출력 — 가용 공변량만 사용."""
    covs = [c for c in covariates if c in df.columns and df[c].std() > 0]
    if not covs or df["closed"].sum() == 0:
        print("  (Cox 생략 — 가용 공변량 부족 또는 이벤트 없음)")
        return
    res = cox_ph_fit(
        df["duration_months"].to_numpy(), df["closed"].to_numpy(),
        df[covs].to_numpy(dtype=float), covariates=covs,
    )
    print(res.summary().to_string(index=False))
    print(f"  n={res.n}, events={res.n_events}, logLik={res.log_likelihood:.1f}")


def load_config(path: str | None) -> dict:
    if path and Path(path).exists():
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f)
    return {
        "data": {"source": "synthetic", "n_samples": 3000, "seed": 42},
        "analysis": {"top_n": 10},
        "model": {"classifier_backend": "auto", "test_size": 0.25, "random_state": 42},
    }


def run_aggregate(cfg: dict, dcfg: dict) -> None:
    """집계 실데이터(M2a) 경로 — 업종 Top10·생존율을 실수치로 산출."""
    acfg = dcfg.get("aggregate", {})
    profile = acfg.get("profile", "golmok")
    path = acfg.get("path", "./data/golmok_store.csv")
    raw = load_aggregate(path, profile=profile)
    summary = aggregate_to_industry(raw)
    n = cfg.get("analysis", {}).get("top_n", 10)
    print(
        f"[집계 실데이터] profile={profile} | 원본 {len(raw):,}행 "
        f"→ 업종 {len(summary)}개 (점포수 가중집계)"
    )

    printed = False
    if "closure_rate" in summary.columns:
        print("\n[Top10] 폐업률 높은 업종 (실수치)")
        print(aggregate_top10(summary, "closure_rate", n, ascending=False)
              .to_string(index=False))
        printed = True
    # 폐업/생존 지표가 없는 파일(예: 국세청 신규사업자)은 진입량(점포수) 랭킹.
    if not printed and "store_count" in summary.columns:
        print("\n[Top10] 진입 많은 업종 (사업자수/점포수)")
        print(aggregate_top10(summary, "store_count", n, ascending=False)
              .to_string(index=False))
    # 추정매출 집계(나이스비즈맵 등) — 업종별 시장규모.
    if "sales_amount" in summary.columns:
        print("\n[Top10] 추정매출 높은 업종 (카드기반 매출 집계)")
        print(aggregate_top10(summary, "sales_amount", n, ascending=False)
              .to_string(index=False))
    if "survival_3y" in summary.columns:
        print("\n[Top10] 3년 생존율 낮은 업종 (실수치)")
        print(aggregate_top10(summary, "survival_3y", n, ascending=True)
              .to_string(index=False))
    if "franchise_share" in summary.columns:
        print("\n[Top10] 프랜차이즈 비중 높은 업종 (골목상권 직접 산출)")
        print(aggregate_top10(summary, "franchise_share", n, ascending=False)
              .to_string(index=False))
    print(
        "\n※ KM/Cox·폐업분류기는 개별 점포 패널이 필요 → M2b(소진공 스냅샷→이벤트)에서 제공."
    )


def run_snapshots(cfg: dict, dcfg: dict) -> None:
    """스냅샷 패널(M2b) + 선택적 공변량 조인(M3a) 경로."""
    scfg = dcfg.get("snapshots", {})
    cohort = scfg.get("cohort", "entrants")
    df = load_snapshot_dir(scfg.get("dir", "./data/store_info"), cohort=cohort)
    print(f"[스냅샷 패널] {len(df):,} 점포(cohort={cohort}) | "
          f"관측 폐업률 {df['closed'].mean():.1%}")
    report_event_panel(df, cfg, scfg)


def run_localdata(cfg: dict, dcfg: dict) -> None:
    """행안부 인허가데이터(개별 이벤트 패널) 경로 — 스냅샷 추론 없이 직접 생존분석."""
    lcfg = dcfg.get("localdata", {})
    df = load_localdata(lcfg.get("path", "./data/localdata.csv"),
                        observation_end=lcfg.get("observation_end"))
    print(f"[인허가 패널] {len(df):,} 점포 | 관측 폐업률 {df['closed'].mean():.1%} "
          f"| 업종 {df['industry'].nunique()}개")
    report_event_panel(df, cfg, lcfg)


def report_event_panel(df, cfg: dict, src_cfg: dict) -> None:
    """개별 이벤트 패널 공통 분석 — KM Top10·유형 + (공변량 설정 시) Cox·분류기."""
    n = cfg.get("analysis", {}).get("top_n", 10)
    print("\n[Top10] 3년 생존율 낮은 업종 (KM, 실데이터)")
    print(top10(df, metric="survival_3y", n=n, ascending=True).to_string(index=False))
    print("\n[유형] 지역별 생존 분해")
    print(typology_breakdown(df, by="region").to_string(index=False))

    # M3a: 공변량 조인 → Cox + 분류기.
    rc_path = src_cfg.get("region_covariates")
    national = src_cfg.get("national")
    if rc_path and Path(rc_path).exists():
        region_table = load_region_covariates(rc_path)
        df = attach_covariates(df, region_table, national=national)
        print("\n[M3a] 공변량 조인 완료 → Cox 비례위험(실데이터)")
        run_cox_report(df, list(COX_COVARIATES))
        mcfg = cfg.get("model", {})
        clf = ClosureClassifier(backend=mcfg.get("classifier_backend", "auto"),
                                random_state=mcfg.get("random_state", 42))
        try:
            metrics = clf.evaluate(df, test_size=mcfg.get("test_size", 0.25))
            print("\n[폐업 분류기] holdout 평가 (실데이터)")
            for k, v in metrics.items():
                print(f"  {k}: {v}")
        except ValueError as e:  # 표본 부족 등.
            print(f"  (분류기 생략 — {e})")
    else:
        print(f"\n※ 공변량 미설정(region_covariates={rc_path}) → Cox/분류기 생략. "
              "docs/DATASETS.md M3 참고.")


def main() -> None:
    ap = argparse.ArgumentParser(description="자영업 창업·폐업 분석·예측 파이프라인")
    ap.add_argument("--config", default="configs/config.yaml")
    args = ap.parse_args()
    cfg = load_config(args.config)

    dcfg = cfg.get("data", {})
    source = dcfg.get("source", "synthetic")

    # M2a: 집계 실데이터(골목상권/국세청)는 개별 패널이 아니라 업종 단위 생존율/폐업률
    # 집계다. KM/Cox·분류기(개별 레코드 필요)는 적용 불가 → Top10·유형만 실수치로 산출.
    if source == "aggregate":
        run_aggregate(cfg, dcfg)
        return

    # M2b: 소진공 상가정보 분기 스냅샷 → 폐업이벤트 → 개별 생존패널.
    # M3a: region_covariates/national이 설정되면 한국은행 Cox 공변량을 조인해
    # 실데이터 위에서 Cox·분류기까지 적합(미설정 시 KM·Top10만).
    if source == "snapshots":
        run_snapshots(cfg, dcfg)
        return

    # 행안부 인허가데이터: 개업·폐업일자 명시 → 직접 이벤트 패널(스냅샷 추론 불요).
    if source == "localdata":
        run_localdata(cfg, dcfg)
        return

    # M3b: 시계열 비교 트랙 — 동일 데이터에서 Cox vs GBM vs LSTM 폐업 식별력 비교.
    if source == "sequences":
        qcfg = dcfg.get("sequences", {})
        ds = synthesize_sequences(
            n=qcfg.get("n_samples", 2000), n_steps=qcfg.get("n_steps", 8),
            seed=dcfg.get("seed", 42),
        )
        print(
            f"[시계열 합성] {ds.n:,} 점포 × {ds.n_steps}분기 궤적 | "
            f"폐업률 {ds.y.mean():.1%}"
        )
        print("\n[모델 비교] Cox vs GBM vs LSTM (동일 데이터, 폐업 식별력)")
        print(compare_sequence_models(ds).to_string(index=False))
        print("\n※ 합성 벤치마크(추세 신호 내장). 실데이터는 "
              "build_sequences_from_snapshots로 동형 구성(docs/DATASETS.md M3b).")
        return

    if source == "real":
        df = load_real_panel(dcfg["real_path"])
    else:
        df = generate_synthetic_panel(
            n=dcfg.get("n_samples", 3000), seed=dcfg.get("seed", 42)
        )
    print(f"[데이터] {len(df):,} 점포 | 폐업률 {df['closed'].mean():.1%}")

    n = cfg.get("analysis", {}).get("top_n", 10)
    print("\n[Top10] 폐업률 높은 업종")
    print(top10(df, metric="closure_rate", n=n, ascending=False).to_string(index=False))

    print("\n[Top10] 3년 생존율 낮은 업종")
    print(top10(df, metric="survival_3y", n=n, ascending=True).to_string(index=False))

    print("\n[유형] 프랜차이즈 vs 독립")
    print(typology_breakdown(df, by="is_franchise").to_string(index=False))

    print("\n[유형] 창업동기(생계형/기회형)")
    print(typology_breakdown(df, by="motive_type").to_string(index=False))

    print("\n[Cox 비례위험] 한국은행 검증 결정요인 위험비")
    run_cox_report(df, list(COX_COVARIATES) + ["loan_rate", "labor_cost"])

    mcfg = cfg.get("model", {})
    clf = ClosureClassifier(
        backend=mcfg.get("classifier_backend", "auto"),
        random_state=mcfg.get("random_state", 42),
    )
    metrics = clf.evaluate(df, test_size=mcfg.get("test_size", 0.25))
    print("\n[폐업 분류기] holdout 평가")
    for k, v in metrics.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
