from __future__ import annotations
from typing import List, Dict
from collections import defaultdict
from datetime import date
from ..core.schemas import Transaction

def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"

def detect_subscriptions(txs: List[Transaction], min_months: int = 3, amount_tol: float = 2.0) -> List[Dict]:
    # Identify merchants with charges in >= min_months distinct months with similar amounts
    by_merchant = defaultdict(list)
    for tx in txs:
        if tx.amount <= 0:
            continue
        by_merchant[tx.merchant.strip().upper()].append(tx)

    subs = []
    for m, items in by_merchant.items():
        months = defaultdict(list)
        for tx in items:
            months[_month_key(tx.date)].append(tx.amount)
        if len(months) < min_months:
            continue

        # compute representative amount per month (median-ish)
        rep = []
        for mk, amts in months.items():
            amts_sorted = sorted(amts)
            rep_amt = amts_sorted[len(amts_sorted)//2]
            rep.append((mk, rep_amt))
        rep.sort()

        # check if amounts are stable
        amounts = [a for _, a in rep]
        if max(amounts) - min(amounts) <= amount_tol:
            subs.append({
                "merchant": m,
                "months_seen": len(months),
                "approx_amount": round(sum(amounts)/len(amounts), 2),
                "months": [mk for mk, _ in rep],
                "category": items[0].category,
            })
    return subs
