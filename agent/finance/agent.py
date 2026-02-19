from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Dict, Tuple
from rich.console import Console

from ..core.schemas import Transaction, CloseResult
from ..core.memory import MemoryStore
from ..core.policy import PolicyStore
from ..core.audit import AuditLog
from ..core.planner import MonthlyClosePlanner, PlanStep

from .ingest import ingest_csv
from .categorize import categorize_transaction, needs_clarification
from .anomalies import detect_duplicates, detect_unusual_amounts_month_only
from .subscriptions import detect_subscriptions
from .ml_anomaly import train_autoencoder, score_month_transactions
from .action_center import build_action_center
from .tax_export import write_tax_export_csv
from .report import write_excel, write_markdown, write_json


DEFAULT_CATEGORIES = [
    "Income","Rent","Utilities","Transportation","Meals","Shopping","Healthcare","Subscriptions",
    "Entertainment","Education","Travel","Other","Uncategorized"
]

CONF_CAP = 0.90


def _norm(m: str) -> str:
    return (m or "").strip().upper()


@dataclass
class FinanceCloseAgent:
    memory: MemoryStore
    policy: Optional[PolicyStore] = None
    audit: Optional[AuditLog] = None

    console: Console = field(default_factory=Console)

    txs: List[Transaction] = field(default_factory=list)        # full history
    month_txs: List[Transaction] = field(default_factory=list)  # selected month only

    month: str = ""
    anomalies: List[dict] = field(default_factory=list)
    subscriptions: List[dict] = field(default_factory=list)

    def run_monthly_close(
        self,
        input_path: str,
        month: str,
        out_dir: str,
        column_map: Optional[Dict[str, str]] = None,
        amount_sign: int = 1,
        interactive: bool = True,
    ) -> CloseResult:
        self.month = month
        self.anomalies = []
        self.subscriptions = []

        planner = MonthlyClosePlanner()
        plan = planner.make_plan(month=month, input_path=input_path, out_dir=out_dir)

        self.console.print(f"[bold]Goal:[/bold] Close finances for {month}")
        self.console.print(f"[bold]Plan:[/bold] " + " → ".join([s.name for s in plan]))

        for step in plan:
            self._execute_step(
                step,
                column_map=column_map,
                amount_sign=amount_sign,
                out_dir=out_dir,
                interactive=interactive,
            )

        # Apply policy filtering + audit
        self._apply_policy_and_audit_to_anomalies()

        # Write notes onto month transactions for any remaining anomalies
        self._apply_anomaly_notes()

        result = self._build_result()
        self._write_outputs(result, out_dir)
        return result

    def _execute_step(
        self,
        step: PlanStep,
        column_map: Optional[Dict[str, str]],
        amount_sign: int,
        out_dir: str,
        interactive: bool,
    ) -> None:
        name = step.name
        self.console.print(f"\n[cyan]Running step:[/cyan] {name}")

        if name == "ingest_transactions":
            self.txs = ingest_csv(
                step.payload["input_path"],
                month=None,
                column_map=column_map,
                amount_sign=amount_sign,
            )
            self.month_txs = [tx for tx in self.txs if tx.date.strftime("%Y-%m") == self.month]
            self.console.print(f"Loaded {len(self.txs)} total transactions (history)")
            self.console.print(f"Loaded {len(self.month_txs)} transactions for {self.month}")

        elif name == "categorize_transactions":
            for i in range(len(self.txs)):
                self.txs[i] = categorize_transaction(self.txs[i], self.memory)

            self.month_txs = [tx for tx in self.txs if tx.date.strftime("%Y-%m") == self.month]

            if interactive:
                self._clarify_low_confidence()

        elif name == "detect_duplicates":
            dups = detect_duplicates(self.month_txs)
            self.anomalies.extend(dups)
            self.console.print(f"Duplicate flags (month-only): {len(dups)}")

        elif name == "detect_unusual_amounts":
            un = detect_unusual_amounts_month_only(self.month_txs, self.txs)
            self.anomalies.extend(un)
            self.console.print(f"Unusual-amount flags (month-only): {len(un)}")

            trained = train_autoencoder(self.txs)
            if trained is None:
                self.console.print("ML-pattern flags skipped (not enough history).")
            else:
                ml_flags = score_month_transactions(self.month_txs, trained)
                self.anomalies.extend(ml_flags)
                self.console.print(f"ML-pattern flags (month-only): {len(ml_flags)}")

        elif name == "detect_subscriptions":
            self.subscriptions = detect_subscriptions(self.txs)
            self.console.print(f"Subscription candidates (history): {len(self.subscriptions)}")

        elif name == "generate_reports":
            self.console.print("Report generation scheduled.")

        else:
            self.console.print(f"[yellow]Unknown step:[/yellow] {name}")

    def _clarify_low_confidence(self) -> None:
        unclear = [tx for tx in self.month_txs if needs_clarification(tx)]
        if not unclear:
            self.console.print("[green]No clarifications needed.[/green]")
            return

        self.console.print(
            f"[bold yellow]Need clarification for {len(unclear)} transaction(s) in {self.month}.[/bold yellow]"
        )
        max_q = min(12, len(unclear))

        for tx in unclear[:max_q]:
            self.console.print(
                f"\nMerchant: [bold]{tx.merchant}[/bold] | Amount: {tx.amount:,.2f} | "
                f"Current: {tx.category} (conf={float(tx.category_confidence or 0.0):.2f})"
            )

            choices = DEFAULT_CATEGORIES + ["Skip"]
            self.console.print("[dim]Choices: " + ", ".join(choices) + "[/dim]")

            # Manual input validation (NO DEFAULTS; Enter is rejected)
            cat: Optional[str] = None
            while True:
                raw = self.console.input("Choose category (type exactly, or 'Skip'): ").strip()

                if raw == "":
                    self.console.print("[red]You must type a category (or 'Skip').[/red]")
                    continue

                match = None
                for c in choices:
                    if raw.lower() == c.lower():
                        match = c
                        break

                if match is None:
                    self.console.print("[red]Invalid choice. Type one of the listed categories (or 'Skip').[/red]")
                    continue

                if match == "Skip":
                    self.console.print("[yellow]Skipped—will ask again next run.[/yellow]")
                    cat = None
                    break

                cat = match
                break

            # If user skipped, do NOT write memory / do NOT overwrite category
            if cat is None:
                continue

            # Update tx locally
            tx.category = cat
            try:
                tx.category_source = "user"
            except Exception:
                pass
            tx.category_confidence = CONF_CAP

            # Persist memory
            self.memory.set_category(tx.merchant, cat, confidence=CONF_CAP, source="user")

            # Audit
            if self.audit:
                self.audit.log(
                    event_type="user_clarification",
                    merchant=_norm(tx.merchant),
                    date=tx.date.isoformat(),
                    amount=float(tx.amount),
                    details={"chosen_category": cat},
                )

        if len(unclear) > max_q:
            self.console.print(f"[dim]Skipped {len(unclear)-max_q} additional unclear items.[/dim]")

    def _apply_policy_and_audit_to_anomalies(self) -> None:
        if not self.policy and not self.audit:
            return

        filtered = []
        for a in self.anomalies:
            t = a.get("type", "")
            merchant = _norm(a.get("merchant") or a.get("key", {}).get("merchant") or "")
            date = a.get("date") or a.get("key", {}).get("date")
            amount = a.get("amount") or a.get("key", {}).get("amount") or 0.0

            if self.policy:
                decision = self.policy.should_allow_flag(merchant, t, float(amount))
                if not decision.allow_flag:
                    if self.audit:
                        self.audit.log(
                            event_type="policy_suppressed_flag",
                            merchant=merchant,
                            date=date,
                            amount=float(amount),
                            details={"type": t, "reason": decision.reason},
                        )
                    continue

            filtered.append(a)
            if self.audit:
                self.audit.log(
                    event_type="flagged_anomaly",
                    merchant=merchant,
                    date=date,
                    amount=float(amount),
                    details={"type": t},
                )

        self.anomalies = filtered

    def _apply_anomaly_notes(self) -> None:
        def tx_key(tx: Transaction) -> Tuple[str, str, float]:
            return (tx.date.isoformat(), _norm(tx.merchant), round(float(tx.amount), 2))

        idx = {tx_key(tx): tx for tx in self.month_txs}

        for a in self.anomalies:
            t = a.get("type", "")

            if t == "duplicate":
                k = a.get("key", {})
                kk = (k.get("date"), _norm(k.get("merchant", "")), round(float(k.get("amount", 0.0)), 2))
                tx = idx.get(kk)
                if tx:
                    tx.notes = (tx.notes + " | " if tx.notes else "") + "Needs review: possible duplicate transaction."

            elif t == "unusual_amount":
                kk = (a.get("date"), _norm(a.get("merchant", "")), round(float(a.get("amount", 0.0)), 2))
                tx = idx.get(kk)
                if tx:
                    tx.notes = (tx.notes + " | " if tx.notes else "") + "Needs review: unusually high amount vs this merchant's history."

            elif t == "ml_unusual_pattern":
                kk = (a.get("date"), _norm(a.get("merchant", "")), round(float(a.get("amount", 0.0)), 2))
                tx = idx.get(kk)
                if tx:
                    tx.notes = (tx.notes + " | " if tx.notes else "") + "Needs review: ML model flagged unusual spending pattern."

    def _build_result(self) -> CloseResult:
        income_total = sum(-tx.amount for tx in self.month_txs if tx.amount < 0)
        expense_total = sum(tx.amount for tx in self.month_txs if tx.amount > 0)
        net_total = income_total - expense_total

        by_cat: Dict[str, float] = {}
        for tx in self.month_txs:
            if tx.amount <= 0:
                continue
            cat = tx.category or "Uncategorized"
            by_cat[cat] = by_cat.get(cat, 0.0) + float(tx.amount)

        return CloseResult(
            month=self.month,
            transactions=self.month_txs,
            summary_by_category=by_cat,
            income_total=income_total,
            expense_total=expense_total,
            net_total=net_total,
            anomalies=self.anomalies,
            subscriptions=self.subscriptions,
        )

    def _write_outputs(self, result: CloseResult, out_dir: str) -> None:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)

        xlsx = out / f"monthly_close_{result.month}.xlsx"
        md = out / f"monthly_close_{result.month}.md"
        anom = out / f"anomalies_{result.month}.json"
        subs = out / f"subscriptions_{result.month}.json"
        actions_path = out / f"action_center_{result.month}.json"
        tax_path = out / f"tax_export_{result.month}.csv"

        write_excel(result, xlsx)
        write_markdown(result, md)
        write_json(result.anomalies, anom)
        write_json(result.subscriptions, subs)

        actions = build_action_center(result.month, result.transactions, result.anomalies)
        write_json(actions, actions_path)

        if self.policy:
            write_tax_export_csv(result.month, result.transactions, self.policy, tax_path)

        self.console.print("\n[bold green]Done.[/bold green]")
        self.console.print(f"- Excel: {xlsx}")
        self.console.print(f"- Markdown: {md}")
        self.console.print(f"- Anomalies: {anom}")
        self.console.print(f"- Subscriptions: {subs}")
        self.console.print(f"- Action Center: {actions_path}")
        if self.policy:
            self.console.print(f"- Tax export: {tax_path}")
