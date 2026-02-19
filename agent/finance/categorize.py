from __future__ import annotations
from typing import Optional, Tuple
from ..core.schemas import Transaction
from ..core.memory import MemoryStore

# Simple baseline keyword rules (you can expand later)
RULES = [
    ("NETFLIX", "Subscriptions"),
    ("SPOTIFY", "Subscriptions"),
    ("HULU", "Subscriptions"),
    ("UBER", "Transportation"),
    ("LYFT", "Transportation"),
    ("STARBUCKS", "Meals"),
    ("MCDONALD", "Meals"),
    ("SHELL", "Transportation"),
    ("CHEVRON", "Transportation"),
    ("EXXON", "Transportation"),
    ("CVS", "Healthcare"),
    ("WALGREENS", "Healthcare"),
    ("AMAZON", "Shopping"),
]


def _norm(m: str) -> str:
    return (m or "").strip().upper()


def categorize_transaction(tx: Transaction, memory: MemoryStore) -> Transaction:
    """
    Category logic:
      1) If income (amount < 0): Income, high confidence (capped later in report)
      2) If merchant exists in SQLite memory: use it
      3) Else apply simple rules
      4) Else Uncategorized, low confidence
    """
    # Income convention: negative means money coming in
    if tx.amount < 0:
        tx.category = "Income"
        tx.category_confidence = 0.90
        try:
            tx.category_source = "rule"
        except Exception:
            pass
        return tx

    merchant = _norm(tx.merchant)

    # 1) Memory
    mem = memory.lookup_category(merchant)
    if mem is not None:
        tx.category = mem.category
        tx.category_confidence = float(mem.confidence)
        try:
            tx.category_source = mem.source
        except Exception:
            pass
        return tx

    # 2) Keyword rules
    for key, cat in RULES:
        if key in merchant:
            tx.category = cat
            tx.category_confidence = 0.85
            try:
                tx.category_source = "rule"
            except Exception:
                pass
            return tx

    # 3) Fallback
    tx.category = "Uncategorized"
    tx.category_confidence = 0.20
    try:
        tx.category_source = "unknown"
    except Exception:
        pass
    return tx


def needs_clarification(tx: Transaction, threshold: float = 0.50) -> bool:
    """
    We clarify only for expenses that are uncategorized / low confidence.
    """
    if tx.amount <= 0:
        return False
    conf = float(tx.category_confidence or 0.0)
    cat = (tx.category or "").strip().upper()
    return (cat == "UNCATEGORIZED") or (conf < threshold)
