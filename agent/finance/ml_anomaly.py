from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict, Tuple, Optional
import math
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from ..core.schemas import Transaction


def _merchant_key(m: str) -> str:
    return (m or "").strip().upper()


def _zscore(col: np.ndarray) -> np.ndarray:
    mu = float(col.mean()) if col.size else 0.0
    sd = float(col.std()) if col.size else 1.0
    return (col - mu) / (sd + 1e-6)


def build_features(
    txs: List[Transaction],
    merchant_to_id: Optional[Dict[str, int]] = None,
    include_income: bool = False,
) -> Tuple[np.ndarray, List[Tuple[str, str, float]], Dict[str, int]]:
    """
    Features:
      - amount_log_z: log1p(abs(amount)) standardized
      - day_of_month: 0..1
      - day_of_week: 0..1
      - merchant_id_norm: 0..1

    Returns:
      X: (N,4) float32
      keys: list[(date_iso, MERCHANT_UPPER, amount_rounded)]
      merchant_to_id: mapping used
    """
    if merchant_to_id is None:
        merchant_to_id = {}

    rows = []
    keys = []

    for tx in txs:
        # train and score mainly on expenses; income optional
        if not include_income and tx.amount <= 0:
            continue

        m = _merchant_key(tx.merchant)
        if m not in merchant_to_id:
            merchant_to_id[m] = len(merchant_to_id)

        mid = merchant_to_id[m]
        mid_norm = mid / max(1, (len(merchant_to_id) - 1)) if len(merchant_to_id) > 1 else 0.0

        amt_abs = abs(float(tx.amount))
        amt_log = math.log1p(max(amt_abs, 0.0))

        dom = tx.date.day / 31.0
        dow = tx.date.weekday() / 6.0

        rows.append([amt_log, dom, dow, mid_norm])
        keys.append((tx.date.isoformat(), m, round(float(tx.amount), 2)))

    if not rows:
        return np.zeros((0, 4), dtype=np.float32), [], merchant_to_id

    X = np.array(rows, dtype=np.float32)
    X[:, 0] = _zscore(X[:, 0])  # standardize amount only
    return X, keys, merchant_to_id


class AE(nn.Module):
    def __init__(self, d: int):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(d, 12),
            nn.ReLU(),
            nn.Linear(12, 4),
            nn.ReLU(),
            nn.Linear(4, 12),
            nn.ReLU(),
            nn.Linear(12, d),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


@dataclass
class TorchAnomalyModel:
    model: AE
    merchant_to_id: Dict[str, int]
    device: str
    # History-based threshold for “truly unusual”
    hist_threshold: float
    hist_quantile: float


def _recon_mse(model: nn.Module, X: np.ndarray, device: str) -> np.ndarray:
    xt = torch.tensor(X, dtype=torch.float32, device=device)
    model.eval()
    with torch.no_grad():
        recon = model(xt).cpu().numpy()
    mse = ((recon - X) ** 2).mean(axis=1)
    return mse


def train_autoencoder(
    history_txs: List[Transaction],
    epochs: int = 80,
    lr: float = 1e-3,
    min_rows: int = 40,
    hist_quantile: float = 0.99,
) -> Optional[TorchAnomalyModel]:
    """
    Train AE on history and compute a history-based reconstruction error threshold.
    This avoids “always flag something in the month” behavior.
    """
    X, _, merchant_to_id = build_features(history_txs, include_income=False)
    if X.shape[0] < min_rows:
        return None

    device = "cpu"
    model = AE(X.shape[1]).to(device)
    opt = optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.MSELoss()

    xt = torch.tensor(X, dtype=torch.float32, device=device)

    model.train()
    for _ in range(epochs):
        opt.zero_grad()
        recon = model(xt)
        loss = loss_fn(recon, xt)
        loss.backward()
        opt.step()

    # Compute history reconstruction errors and set a high percentile threshold
    hist_mse = _recon_mse(model, X, device)
    thr = float(np.quantile(hist_mse, hist_quantile))

    return TorchAnomalyModel(
        model=model,
        merchant_to_id=merchant_to_id,
        device=device,
        hist_threshold=thr,
        hist_quantile=hist_quantile,
    )


def score_month_transactions(
    month_txs: List[Transaction],
    trained: TorchAnomalyModel,
    min_month_rows: int = 8,
    safety_floor: float = 0.0,
) -> List[Dict]:
    """
    Score month transactions and flag those whose reconstruction error exceeds
    the history-based threshold.

    min_month_rows prevents noisy results on tiny months.
    safety_floor lets you enforce a minimum error before flagging (optional).
    """
    merchant_to_id = dict(trained.merchant_to_id)

    X, keys, _ = build_features(month_txs, merchant_to_id=merchant_to_id, include_income=False)
    if X.shape[0] < min_month_rows:
        return []

    mse = _recon_mse(trained.model, X, trained.device)

    thr = max(float(trained.hist_threshold), float(safety_floor))

    out: List[Dict] = []
    for i, score in enumerate(mse):
        if float(score) >= thr:
            out.append({
                "type": "ml_unusual_pattern",
                "date": keys[i][0],
                "merchant": keys[i][1],
                "amount": float(keys[i][2]),
                "ml_score": float(score),
                "threshold": float(thr),
                "hist_quantile": float(trained.hist_quantile),
            })
    return out
