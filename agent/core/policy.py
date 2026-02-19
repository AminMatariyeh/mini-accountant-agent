from __future__ import annotations
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class PolicyDecision:
    allow_flag: bool = True
    reason: str = ""


class PolicyStore:
    """
    User preferences / policy controls:
      - trusted merchants (never flag)
      - suppressed anomaly types per merchant
      - merchant spend thresholds (do not flag under threshold)
      - business/personal tagging per merchant (for tax export)
    """

    def __init__(self, db_path: str):
        self.db_path = str(db_path)
        self._init_db()

    def _conn(self):
        return sqlite3.connect(self.db_path)

    @staticmethod
    def norm(m: str) -> str:
        return (m or "").strip().upper()

    def _init_db(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as con:
            con.execute("""
            CREATE TABLE IF NOT EXISTS trusted_merchants(
                merchant TEXT PRIMARY KEY
            )
            """)
            con.execute("""
            CREATE TABLE IF NOT EXISTS suppressed_flags(
                merchant TEXT NOT NULL,
                flag_type TEXT NOT NULL,
                PRIMARY KEY(merchant, flag_type)
            )
            """)
            con.execute("""
            CREATE TABLE IF NOT EXISTS merchant_thresholds(
                merchant TEXT PRIMARY KEY,
                max_amount REAL NOT NULL
            )
            """)
            con.execute("""
            CREATE TABLE IF NOT EXISTS merchant_tags(
                merchant TEXT PRIMARY KEY,
                business_use INTEGER NOT NULL DEFAULT 0
            )
            """)

    # ---- trusted merchants ----
    def trust(self, merchant: str) -> None:
        m = self.norm(merchant)
        with self._conn() as con:
            con.execute("INSERT OR IGNORE INTO trusted_merchants(merchant) VALUES(?)", (m,))

    def untrust(self, merchant: str) -> None:
        m = self.norm(merchant)
        with self._conn() as con:
            con.execute("DELETE FROM trusted_merchants WHERE merchant=?", (m,))

    def is_trusted(self, merchant: str) -> bool:
        m = self.norm(merchant)
        with self._conn() as con:
            row = con.execute("SELECT 1 FROM trusted_merchants WHERE merchant=?", (m,)).fetchone()
            return row is not None

    # ---- suppress specific flag types ----
    def suppress_flag(self, merchant: str, flag_type: str) -> None:
        m = self.norm(merchant)
        with self._conn() as con:
            con.execute(
                "INSERT OR IGNORE INTO suppressed_flags(merchant, flag_type) VALUES(?,?)",
                (m, flag_type),
            )

    def unsuppress_flag(self, merchant: str, flag_type: str) -> None:
        m = self.norm(merchant)
        with self._conn() as con:
            con.execute(
                "DELETE FROM suppressed_flags WHERE merchant=? AND flag_type=?",
                (m, flag_type),
            )

    def is_suppressed(self, merchant: str, flag_type: str) -> bool:
        m = self.norm(merchant)
        with self._conn() as con:
            row = con.execute(
                "SELECT 1 FROM suppressed_flags WHERE merchant=? AND flag_type=?",
                (m, flag_type),
            ).fetchone()
            return row is not None

    # ---- thresholds ----
    def set_threshold(self, merchant: str, max_amount: float) -> None:
        m = self.norm(merchant)
        with self._conn() as con:
            con.execute(
                "INSERT INTO merchant_thresholds(merchant, max_amount) VALUES(?,?) "
                "ON CONFLICT(merchant) DO UPDATE SET max_amount=excluded.max_amount",
                (m, float(max_amount)),
            )

    def get_threshold(self, merchant: str) -> Optional[float]:
        m = self.norm(merchant)
        with self._conn() as con:
            row = con.execute("SELECT max_amount FROM merchant_thresholds WHERE merchant=?", (m,)).fetchone()
            return float(row[0]) if row else None

    # ---- business tag ----
    def set_business_use(self, merchant: str, business_use: bool) -> None:
        m = self.norm(merchant)
        with self._conn() as con:
            con.execute(
                "INSERT INTO merchant_tags(merchant, business_use) VALUES(?,?) "
                "ON CONFLICT(merchant) DO UPDATE SET business_use=excluded.business_use",
                (m, 1 if business_use else 0),
            )

    def is_business_use(self, merchant: str) -> bool:
        m = self.norm(merchant)
        with self._conn() as con:
            row = con.execute("SELECT business_use FROM merchant_tags WHERE merchant=?", (m,)).fetchone()
            return bool(row[0]) if row else False

    # ---- decision logic ----
    def should_allow_flag(self, merchant: str, flag_type: str, amount: float) -> PolicyDecision:
        m = self.norm(merchant)

        if self.is_trusted(m):
            return PolicyDecision(False, reason="trusted_merchant")

        if self.is_suppressed(m, flag_type):
            return PolicyDecision(False, reason="suppressed_flag_type")

        thr = self.get_threshold(m)
        if thr is not None and float(amount) <= float(thr):
            return PolicyDecision(False, reason="below_user_threshold")

        return PolicyDecision(True, reason="allowed")
