from __future__ import annotations
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional


class AuditLog:
    """Append-only audit log of flags, overrides, clarifications, and policy suppressions."""

    def __init__(self, db_path: str):
        self.db_path = str(db_path)
        self._init_db()

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as con:
            con.execute("""
            CREATE TABLE IF NOT EXISTS audit_events(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                event_type TEXT NOT NULL,
                merchant TEXT,
                date TEXT,
                amount REAL,
                details TEXT NOT NULL
            )
            """)

    @staticmethod
    def _now() -> str:
        return datetime.utcnow().isoformat()

    def log(
        self,
        event_type: str,
        merchant: Optional[str],
        date: Optional[str],
        amount: Optional[float],
        details: Dict[str, Any],
    ) -> None:
        with self._conn() as con:
            con.execute(
                "INSERT INTO audit_events(ts,event_type,merchant,date,amount,details) VALUES(?,?,?,?,?,?)",
                (self._now(), event_type, merchant, date, float(amount) if amount is not None else None, json.dumps(details)),
            )
