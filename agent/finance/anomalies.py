from __future__ import annotations
from typing import List, Dict, Tuple
import statistics as stats
from ..core.schemas import Transaction


def _key(tx: Transaction) -> Tuple[str, str, float]:
    return (tx.date.isoformat(), (tx.merchant or "").strip().upper(), round(float(tx.amount), 2))


def detect_duplicates(txs: List[Transaction]) -> List[Dict]:
    seen = {}
    for i, tx in enumerate(txs):
        k = _key(tx)
        seen.setdefault(k, []).append(i)

    out = []
    for k, idxs in seen.items():
        if len(idxs) >= 2:
            out.append({
                "type": "duplicate",
                "key": {"date": k[0], "merchant": k[1], "amount": k[2]},
                "indexes": idxs,
                "count": len(idxs),
            })
    return out


def detect_unusual_amounts_month_only(month_txs: List[Transaction], history_txs: List[Transaction]) -> List[Dict]:
    """
    For each merchant, compare month amounts against that merchant's history distribution.
    Flags if z-score is large OR ratio vs median is large.
    """
    # build merchant -> list of historical expense amounts
    hist = {}
    for tx in history_txs:
        if tx.amount <= 0:
            continue
        m = (tx.merchant or "").strip().upper()
        hist.setdefault(m, []).append(float(tx.amount))

    out = []
    for tx in month_txs:
        if tx.amount <= 0:
            continue

        m = (tx.merchant or "").strip().upper()
        amt = float(tx.amount)

        vals = hist.get(m, [])
        if len(vals) < 6:
            continue  # not enough merchant history

        mean = sum(vals) / len(vals)
        stdev = stats.pstdev(vals) if len(vals) > 1 else 1.0
        median = stats.median(vals) if vals else mean

        z = (amt - mean) / (stdev + 1e-6)
        ratio = amt / (median + 1e-6)

        # conservative thresholds to avoid noise
        if z >= 3.5 or ratio >= 4.0:
            out.append({
                "type": "unusual_amount",
                "merchant": m,
                "date": tx.date.isoformat(),
                "amount": amt,
                "z_score": float(z),
                "mean": float(mean),
                "std": float(stdev),
                "median": float(median),
                "ratio_vs_median": float(ratio),
            })
    return out
