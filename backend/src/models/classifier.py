"""폐업 분류기 — 트리기반 앙상블(CatBoost 우선, sklearn 폴백).

조사 근거: 실무 폐업예측은 RF/XGBoost/LightGBM/CatBoost + 불균형 처리(SMOTE/
class_weight)가 전형. 외부 의존성 없이도 동작하도록 sklearn
HistGradientBoostingClassifier를 기본 백엔드로, CatBoost를 선택 백엔드로 둔다.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from ..features import CATEGORICAL_COLS, NUMERIC_COLS, build_features


class ClosureClassifier:
    """폐업 여부 이진분류기."""

    def __init__(self, backend: str = "auto", random_state: int = 42):
        self.backend = backend
        self.random_state = random_state
        self.pipeline: Pipeline | None = None
        self._resolved_backend: str | None = None

    def _build(self, columns) -> Pipeline:
        # 가용 컬럼에만 적응(스냅샷 실데이터엔 founding_type 등 합성 전용 컬럼 부재).
        cat = [c for c in CATEGORICAL_COLS if c in columns]
        num = [c for c in NUMERIC_COLS if c in columns]
        pre = ColumnTransformer(
            transformers=[
                ("cat", OneHotEncoder(handle_unknown="ignore"), cat),
                ("num", "passthrough", num),
            ]
        )
        model, self._resolved_backend = self._make_model()
        return Pipeline([("pre", pre), ("clf", model)])

    def _make_model(self):
        if self.backend in ("auto", "catboost"):
            try:  # pragma: no cover - optional dep
                from catboost import CatBoostClassifier

                return (
                    CatBoostClassifier(
                        iterations=300,
                        depth=6,
                        learning_rate=0.05,
                        verbose=False,
                        random_seed=self.random_state,
                        auto_class_weights="Balanced",
                    ),
                    "catboost",
                )
            except ImportError:
                if self.backend == "catboost":
                    raise
        return (
            HistGradientBoostingClassifier(
                max_iter=300,
                learning_rate=0.05,
                class_weight="balanced",
                random_state=self.random_state,
            ),
            "sklearn",
        )

    def fit(self, df: pd.DataFrame, target: str = "closed") -> ClosureClassifier:
        x = build_features(df)
        y = df[target].astype(int).to_numpy()
        self.pipeline = self._build(x.columns)
        self.pipeline.fit(x, y)
        return self

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        if self.pipeline is None:
            raise RuntimeError("call fit() first")
        x = build_features(df)
        return self.pipeline.predict_proba(x)[:, 1]

    def evaluate(self, df: pd.DataFrame, target: str = "closed",
                 test_size: float = 0.25) -> dict[str, float]:
        """holdout 평가 — 불균형에 강건한 AUC·PR-AUC 보고."""
        x = build_features(df)
        y = df[target].astype(int).to_numpy()
        x_tr, x_te, y_tr, y_te = train_test_split(
            x, y, test_size=test_size, random_state=self.random_state, stratify=y
        )
        self.pipeline = self._build(x.columns)
        self.pipeline.fit(x_tr, y_tr)
        p = self.pipeline.predict_proba(x_te)[:, 1]
        return {
            "roc_auc": float(roc_auc_score(y_te, p)),
            "pr_auc": float(average_precision_score(y_te, p)),
            "positive_rate": float(y_te.mean()),
            "backend": self._resolved_backend,
        }
