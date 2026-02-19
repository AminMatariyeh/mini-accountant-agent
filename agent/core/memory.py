from __future__ import annotations
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Dict, Any


@dataclass
class MemoryRecord:
    merchant: str
    category: str
    confidence: float
    source: str


class MemoryStore:
    """
    Persistent merchant -> category memory stored in SQLite.
    """

    def __init__(self, db_path: str):
        self.db_path = str(db_path)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    @staticmethod
    def norm(m: str) -> str:
        return (m or "").strip().upper()

    def _init_db(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as con:
            con.execute("""
            CREATE TABLE IF NOT EXISTS merchant_category (
                merchant TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                confidence REAL NOT NULL,
                source TEXT NOT NULL,
                updated_at TEXT DEFAULT (datetime('now'))
            )
            """)
            con.execute("CREATE INDEX IF NOT EXISTS idx_merchant_category_category ON merchant_category(category)")
            con.commit()

    def lookup_category(self, merchant: str) -> Optional[MemoryRecord]:
        m = self.norm(merchant)
        with self._conn() as con:
            row = con.execute(
                "SELECT merchant, category, confidence, source FROM merchant_category WHERE merchant=?",
                (m,),
            ).fetchone()
            if not row:
                return None
            return MemoryRecord(
                merchant=row[0],
                category=row[1],
                confidence=float(row[2]),
                source=row[3],
            )

    def set_category(self, merchant: str, category: str, confidence: float = 0.9, source: str = "user") -> None:
        m = self.norm(merchant)
        c = (category or "").strip()
        conf = float(confidence)

        with self._conn() as con:
            con.execute(
                "INSERT INTO merchant_category(merchant, category, confidence, source) VALUES(?,?,?,?) "
                "ON CONFLICT(merchant) DO UPDATE SET "
                "category=excluded.category, confidence=excluded.confidence, source=excluded.source, updated_at=datetime('now')",
                (m, c, conf, source),
            )
            con.commit()
