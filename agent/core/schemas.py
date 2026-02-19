from __future__ import annotations
from pydantic import BaseModel, Field
from typing import Optional, List, Dict
from datetime import date

class Transaction(BaseModel):
    date: date
    merchant: str
    amount: float
    raw_description: Optional[str] = None

    category: Optional[str] = None
    category_confidence: float = 0.0   # 0.00 - 0.90 (capped)
    category_source: Optional[str] = None  # "memory" | "rule" | "unknown" | "user"
    notes: Optional[str] = None

class CloseResult(BaseModel):
    month: str
    transactions: List[Transaction] = Field(default_factory=list)
    summary_by_category: Dict[str, float] = Field(default_factory=dict)
    income_total: float = 0.0
    expense_total: float = 0.0
    net_total: float = 0.0

    anomalies: List[dict] = Field(default_factory=list)
    subscriptions: List[dict] = Field(default_factory=list)
