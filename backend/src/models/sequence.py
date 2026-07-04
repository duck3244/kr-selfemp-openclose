"""LSTM 폐업예측 — M3b(시계열 비교 트랙).

조사 근거: PLOS(2025)가 LSTM으로 음식점 생존을 예측. 여기서는 동종업체수 궤적을
LSTM으로 인코딩해 호라이즌 내 폐업을 분류하고, 요약통계 기반 표 모델(GBM)·Cox와
동일 데이터에서 비교한다(미해결질문 Q2). torch가 있을 때만 동작(없으면 ImportError).

표현학습 vs 피처엔지니어링 비교를 위해 LSTM은 원궤적 시퀀스를, 표 모델은 동일 궤적의
요약(mean/last/std/slope)을 입력으로 받는다. 정적 공변량은 양쪽 모두에 제공(공정 비교).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split


def _require_torch():
    try:
        import torch  # noqa: F401
    except ImportError as e:  # pragma: no cover - optional dep
        raise ImportError("LSTM 트랙은 torch가 필요합니다: pip install torch") from e
    import torch

    return torch


class LSTMClosureModel:
    """동종업체수 궤적 + 정적 공변량 → 폐업확률 LSTM 분류기.

    구조: LSTM(seq) → 마지막 은닉 ⊕ 표준화 정적공변량 → MLP head → logit.
    학습/추론은 CPU 고정·시드 고정으로 재현성 확보(소형 모델, full-batch).
    """

    def __init__(self, hidden: int = 16, epochs: int = 80, lr: float = 0.01,
                 seed: int = 42):
        self.hidden = hidden
        self.epochs = epochs
        self.lr = lr
        self.seed = seed
        self._torch = _require_torch()
        self.net = None
        self._seq_mu = self._seq_sd = None
        self._st_mu = self._st_sd = None

    def _build_net(self, n_feat: int, n_static: int):
        torch = self._torch
        nn = torch.nn

        class _Net(nn.Module):
            def __init__(self, n_feat, n_static, hidden):
                super().__init__()
                self.lstm = nn.LSTM(n_feat, hidden, batch_first=True)
                self.head = nn.Sequential(
                    nn.Linear(hidden + n_static, hidden),
                    nn.ReLU(),
                    nn.Linear(hidden, 1),
                )

            def forward(self, seq, static):
                _, (h, _) = self.lstm(seq)
                z = torch.cat([h[-1], static], dim=1)
                return self.head(z).squeeze(-1)

        return _Net(n_feat, n_static, self.hidden)

    def _prep(self, seq: np.ndarray, static: pd.DataFrame, fit: bool):
        torch = self._torch
        s = seq.astype("float32")
        st = static.to_numpy(dtype="float32")
        st = np.nan_to_num(st)  # 스냅샷 어댑터의 결측 정적공변량 → 0.
        if fit:
            self._seq_mu, self._seq_sd = s.mean((0, 1)), s.std((0, 1)) + 1e-6
            self._st_mu, self._st_sd = st.mean(0), st.std(0) + 1e-6
        s = (s - self._seq_mu) / self._seq_sd
        st = (st - self._st_mu) / self._st_sd
        return torch.from_numpy(s), torch.from_numpy(st)

    def fit(self, seq, static, y) -> LSTMClosureModel:
        torch = self._torch
        torch.manual_seed(self.seed)
        xs, xst = self._prep(seq, static, fit=True)
        yt = torch.from_numpy(y.astype("float32"))
        self.net = self._build_net(seq.shape[2], static.shape[1])
        # 불균형 보정: 양성 가중치.
        pos = float(y.mean()) or 0.5
        pos_weight = torch.tensor([(1 - pos) / pos])
        loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)
        opt = torch.optim.Adam(self.net.parameters(), lr=self.lr)
        self.net.train()
        for _ in range(self.epochs):
            opt.zero_grad()
            out = self.net(xs, xst)
            loss = loss_fn(out, yt)
            loss.backward()
            opt.step()
        return self

    def predict_proba(self, seq, static) -> np.ndarray:
        torch = self._torch
        if self.net is None:
            raise RuntimeError("call fit() first")
        xs, xst = self._prep(seq, static, fit=False)
        self.net.eval()
        with torch.no_grad():
            return torch.sigmoid(self.net(xs, xst)).numpy()


def evaluate_lstm(dataset, test_size: float = 0.25, seed: int = 42) -> dict:
    """LSTM holdout 평가 — AUC/PR-AUC(ClosureClassifier.evaluate와 동형)."""
    idx = np.arange(dataset.n)
    tr, te = train_test_split(
        idx, test_size=test_size, random_state=seed, stratify=dataset.y
    )
    model = LSTMClosureModel(seed=seed).fit(
        dataset.seq[tr], dataset.static.iloc[tr], dataset.y[tr]
    )
    p = model.predict_proba(dataset.seq[te], dataset.static.iloc[te])
    return {
        "roc_auc": float(roc_auc_score(dataset.y[te], p)),
        "pr_auc": float(average_precision_score(dataset.y[te], p)),
        "positive_rate": float(dataset.y[te].mean()),
        "model": "lstm",
    }
