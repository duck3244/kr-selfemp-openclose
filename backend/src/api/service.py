"""분석/예측 서비스 레이어 — M5.

데이터 패널을 한 번 적재하고 폐업 분류기를 1회 학습해 캐시한 뒤, API 라우트가
호출할 분석(top10/typology/survival)·예측(predict_closure) 메서드를 제공한다.
무거운 학습을 요청마다 반복하지 않도록 서비스 인스턴스를 앱 수명주기에 1개만 둔다.
"""

from __future__ import annotations

import pandas as pd

from ..analysis import top10, typology_breakdown
from ..analysis.top10 import industry_summary
from ..data import generate_synthetic_panel, synthesize_sequences
from ..evaluation import compare_sequence_models
from ..models import ClosureClassifier
from ..models.survival import kaplan_meier, survival_at


class AnalysisService:
    """패널·분류기를 캐시하는 서비스(앱당 1개)."""

    def __init__(self, data_source: str = "synthetic", n_samples: int = 3000,
                 seed: int = 42):
        self.data_source = data_source
        # 현재 synthetic만 즉시 서빙(real/aggregate/snapshots는 배치 데이터 필요).
        self.seed = seed
        self.panel = generate_synthetic_panel(n=n_samples, seed=seed)
        self._summary = industry_summary(self.panel)
        # 업종 → (생존율, 폐업률) 벤치마크 룩업.
        self._ind_bench = self._summary.set_index("industry")[
            ["survival_3y", "closure_rate"]
        ].to_dict("index")
        self._clf = ClosureClassifier(backend="auto").fit(self.panel)
        self._compare_cache: list[dict] | None = None  # 모델비교 지연 캐시.

    @property
    def backend(self) -> str:
        return self._clf._resolved_backend or "unknown"

    def health(self) -> dict:
        return {
            "status": "ok",
            "data_source": self.data_source,
            "n_stores": int(len(self.panel)),
            "classifier_backend": self.backend,
        }

    def top_industries(self, metric: str = "closure_rate", n: int = 10,
                       ascending: bool = False) -> list[dict]:
        ranked = top10(self.panel, metric=metric, n=n, ascending=ascending)
        return ranked.to_dict("records")

    def typology(self, by: str = "is_franchise") -> list[dict]:
        tb = typology_breakdown(self.panel, by=by)
        # 첫 컬럼(그룹키)을 'group'으로 표준화.
        key = tb.columns[0]
        return [
            {
                "group": str(r[key]),
                "n": int(r["n"]),
                "closure_rate": float(r["closure_rate"]),
                "survival_3y": float(r["survival_3y"]),
                "avg_operating_months": float(r["avg_operating_months"]),
            }
            for _, r in tb.iterrows()
        ]

    def survival_curve(self, industry: str) -> dict:
        g = self.panel[self.panel["industry"] == industry]
        if g.empty:
            raise KeyError(industry)
        km = kaplan_meier(g["duration_months"].to_numpy(), g["closed"].to_numpy())
        points = [
            {"t_months": float(t), "survival": float(s)}
            for t, s in zip(km.times, km.survival, strict=True)
        ]
        return {
            "industry": industry,
            "survival_3y": round(survival_at(km, 36.0), 4),
            "points": points,
        }

    def available_industries(self) -> list[str]:
        return sorted(self.panel["industry"].unique().tolist())

    def predict_closure(self, features: dict) -> dict:
        return self._predict_rows(pd.DataFrame([features]))[0]

    def predict_closure_batch(self, rows: list[dict]) -> list[dict]:
        if not rows:
            return []
        return self._predict_rows(pd.DataFrame(rows))

    def _predict_rows(self, df: pd.DataFrame) -> list[dict]:
        probs = self._clf.predict_proba(df)
        out = []
        for features, prob in zip(df.to_dict("records"), probs, strict=True):
            prob = float(prob)
            level = "low" if prob < 0.4 else "medium" if prob < 0.6 else "high"
            bench = self._ind_bench.get(features.get("industry"))
            rec = {
                "closure_probability": round(prob, 4),
                "risk_level": level,
                "backend": self.backend,
                "industry_survival_3y": None,
                "industry_closure_rate": None,
                "vs_industry": None,
            }
            if bench is not None:
                base = float(bench["closure_rate"])
                rec["industry_survival_3y"] = round(float(bench["survival_3y"]), 4)
                rec["industry_closure_rate"] = round(base, 4)
                # 업종 평균 폐업률 대비 개별 위험 위치(±5%p near).
                rec["vs_industry"] = (
                    "above" if prob > base + 0.05
                    else "below" if prob < base - 0.05
                    else "near"
                )
            out.append(rec)
        return out

    def model_comparison(self) -> list[dict]:
        """Cox vs GBM vs LSTM 비교(합성 시퀀스) — 무거우므로 1회 계산 후 캐시."""
        if self._compare_cache is None:
            ds = synthesize_sequences(n=1000, n_steps=8, seed=self.seed)
            recs = compare_sequence_models(ds).to_dict("records")
            # NaN(예: Cox PR-AUC 미정의)은 JSON 비호환 → None으로 정제.
            self._compare_cache = [
                {k: (None if isinstance(v, float) and pd.isna(v) else v)
                 for k, v in r.items()}
                for r in recs
            ]
        return self._compare_cache
