from __future__ import annotations
import pandas as pd
from datetime import datetime
from typing import Dict, Optional, Tuple, List
from ..core.schemas import Transaction

DEFAULT_COLUMN_MAP = {
    "date": ["date", "transaction date", "posted date"],
    "merchant": ["merchant", "description", "name", "memo"],
    "amount": ["amount", "amt", "value", "transaction amount"],
}

def _find_col(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    cols = {c.lower().strip(): c for c in df.columns}
    for cand in candidates:
        if cand in cols:
            return cols[cand]
    return None

def ingest_csv(path: str, month: Optional[str] = None, column_map: Optional[Dict[str, str]] = None, amount_sign: int = 1) -> List[Transaction]:
    df = pd.read_csv(path)
    # map columns
    col_date = _find_col(df, [column_map.get("date")] if column_map and column_map.get("date") else DEFAULT_COLUMN_MAP["date"])
    col_merch = _find_col(df, [column_map.get("merchant")] if column_map and column_map.get("merchant") else DEFAULT_COLUMN_MAP["merchant"])
    col_amt = _find_col(df, [column_map.get("amount")] if column_map and column_map.get("amount") else DEFAULT_COLUMN_MAP["amount"])

    missing = [k for k,v in [("date",col_date),("merchant",col_merch),("amount",col_amt)] if v is None]
    if missing:
        raise ValueError(f"Missing required columns: {missing}. Found columns: {list(df.columns)}")

    # parse date
    df[col_date] = pd.to_datetime(df[col_date], errors="coerce")
    df = df.dropna(subset=[col_date, col_merch, col_amt])

    if month:
        # filter month YYYY-MM
        df = df[df[col_date].dt.strftime("%Y-%m") == month]

    txs: List[Transaction] = []
    for _, r in df.iterrows():
        amt = float(r[col_amt]) * float(amount_sign)
        merch = str(r[col_merch]).strip()
        d = r[col_date].date()
        txs.append(Transaction(date=d, merchant=merch, amount=amt, raw_description=merch))
    return txs
