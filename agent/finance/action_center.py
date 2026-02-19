from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict, Any
from ..core.schemas import Transaction


@dataclass
class ActionItem:
    title: str
    priority: str  # HIGH | MED | LOW
    recommended_action: str
    tx_ref: Dict[str, Any]


def build_action_center(month: str, txs: List[Transaction], anomalies: List[dict]) -> List[dict]:
    items: List[ActionItem] = []

    for a in anomalies:
        t = a.get("type", "")
        if t == "duplicate":
            k = a.get("key", {})
            items.append(ActionItem(
                title=f"Review possible duplicate: {k.get('merchant')} {k.get('amount')}",
                priority="HIGH",
                recommended_action="Confirm whether this is a true duplicate. If expected, suppress duplicate flags for this merchant.",
                tx_ref={"type": t, "date": k.get("date"), "merchant": k.get("merchant"), "amount": k.get("amount")}
            ))
        elif t == "unusual_amount":
            items.append(ActionItem(
                title=f"Review unusual amount: {a.get('merchant')} {a.get('amount')}",
                priority="HIGH",
                recommended_action="Confirm legitimacy. If expected, set a merchant threshold or mark merchant as trusted.",
                tx_ref={"type": t, "date": a.get("date"), "merchant": a.get("merchant"), "amount": a.get("amount")}
            ))
        elif t == "ml_unusual_pattern":
            items.append(ActionItem(
                title=f"Review ML-flagged pattern: {a.get('merchant')} {a.get('amount')}",
                priority="MED",
                recommended_action="If expected behavior, suppress ML flags for this merchant or mark merchant as trusted.",
                tx_ref={"type": t, "date": a.get("date"), "merchant": a.get("merchant"), "amount": a.get("amount")}
            ))

    for tx in txs:
        if (tx.category or "").strip().upper() == "UNCATEGORIZED":
            items.append(ActionItem(
                title=f"Categorize merchant: {tx.merchant}",
                priority="MED",
                recommended_action="Assign a category so the agent learns and improves next month.",
                tx_ref={"type": "clarification", "date": tx.date.isoformat(), "merchant": tx.merchant, "amount": float(tx.amount)}
            ))

    order = {"HIGH": 0, "MED": 1, "LOW": 2}
    items.sort(key=lambda x: order.get(x.priority, 9))
    return [i.__dict__ for i in items]
