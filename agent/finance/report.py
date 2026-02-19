from __future__ import annotations
from typing import List, Dict
from pathlib import Path
import pandas as pd
from openpyxl import Workbook
from openpyxl.utils.dataframe import dataframe_to_rows
from ..core.schemas import Transaction, CloseResult

def _txs_to_df(txs: List[Transaction]) -> pd.DataFrame:
    return pd.DataFrame([{
        "date": t.date.isoformat(),
        "merchant": t.merchant,
        "amount": t.amount,
        "category": t.category,
        "confidence": round(float(t.category_confidence or 0.0), 3),
        "notes": t.notes or "",
    } for t in txs])

def write_markdown(result: CloseResult, out_path: Path) -> None:
    lines = []
    lines.append(f"# Monthly Close Report — {result.month}")
    lines.append("")
    lines.append("## Totals")
    lines.append(f"- Income total: **{result.income_total:,.2f}**")
    lines.append(f"- Expense total: **{result.expense_total:,.2f}**")
    lines.append(f"- Net: **{result.net_total:,.2f}**")
    lines.append("")
    lines.append("## By Category (Expenses)")
    if result.summary_by_category:
        for cat, amt in sorted(result.summary_by_category.items(), key=lambda x: -abs(x[1])):
            lines.append(f"- {cat}: {amt:,.2f}")
    else:
        lines.append("- (no expenses)")
    lines.append("")
    lines.append("## Flags")
    lines.append(f"- Anomalies: **{len(result.anomalies)}**")
    lines.append(f"- Subscriptions detected: **{len(result.subscriptions)}**")
    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")

def write_excel(result: CloseResult, out_path: Path) -> None:
    wb = Workbook()
    ws1 = wb.active
    ws1.title = "Transactions"

    df_txs = _txs_to_df(result.transactions)
    for r in dataframe_to_rows(df_txs, index=False, header=True):
        ws1.append(r)

    ws2 = wb.create_sheet("Summary")
    ws2.append(["Month", result.month])
    ws2.append(["Income total", float(result.income_total)])
    ws2.append(["Expense total", float(result.expense_total)])
    ws2.append(["Net", float(result.net_total)])
    ws2.append([])
    ws2.append(["Category", "Total"])
    for cat, amt in sorted(result.summary_by_category.items(), key=lambda x: -abs(x[1])):
        ws2.append([cat, float(amt)])

    ws3 = wb.create_sheet("Anomalies")
    ws3.append(["type", "details"])
    for a in result.anomalies:
        ws3.append([a.get("type",""), str(a)])

    ws4 = wb.create_sheet("Subscriptions")
    ws4.append(["merchant", "months_seen", "approx_amount", "months", "category"])
    for s in result.subscriptions:
        ws4.append([s.get("merchant"), s.get("months_seen"), s.get("approx_amount"), ", ".join(s.get("months", [])), s.get("category")])

    wb.save(out_path)

def write_json(obj: object, out_path: Path) -> None:
    import json
    out_path.write_text(json.dumps(obj, indent=2), encoding="utf-8")
