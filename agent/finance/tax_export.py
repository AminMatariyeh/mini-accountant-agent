from __future__ import annotations
from pathlib import Path
from typing import List
import pandas as pd
from ..core.schemas import Transaction
from ..core.policy import PolicyStore


TAX_MAP = {
    "Meals": "Meals (Potentially Deductible)",
    "Travel": "Travel (Potentially Deductible)",
    "Transportation": "Vehicle/Transport (Potentially Deductible)",
    "Healthcare": "Medical/Health",
    "Education": "Education",
    "Utilities": "Utilities",
    "Rent": "Rent",
    "Shopping": "Supplies/Shopping",
    "Subscriptions": "Subscriptions/Software",
    "Entertainment": "Entertainment (Usually Non-deductible)",
    "Other": "Other",
    "Uncategorized": "Uncategorized",
    "Income": "Income",
}


def write_tax_export_csv(month: str, txs: List[Transaction], policy: PolicyStore, out_path: Path) -> None:
    rows = []
    for tx in txs:
        if tx.amount <= 0:
            continue
        merchant = (tx.merchant or "").strip().upper()
        business = policy.is_business_use(merchant)
        tax_bucket = TAX_MAP.get(tx.category or "Uncategorized", "Uncategorized")

        rows.append({
            "month": month,
            "date": tx.date.isoformat(),
            "merchant": merchant,
            "amount": float(tx.amount),
            "category": tx.category or "",
            "tax_bucket": tax_bucket,
            "business_use": "YES" if business else "NO",
            "notes": tx.notes or "",
        })

    pd.DataFrame(rows).to_csv(out_path, index=False)
