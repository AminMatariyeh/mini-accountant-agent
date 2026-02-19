from __future__ import annotations
import argparse
from pathlib import Path

from .core.memory import MemoryStore
from .core.policy import PolicyStore
from .core.audit import AuditLog
from .finance.agent import FinanceCloseAgent
from .finance.watch import watch_folder


DEFAULT_DB = "data/agent_ledger.db"


def _build_agent(db_path: str) -> FinanceCloseAgent:
    memory = MemoryStore(db_path=db_path)
    policy = PolicyStore(db_path=db_path)
    audit = AuditLog(db_path=db_path)
    return FinanceCloseAgent(memory=memory, policy=policy, audit=audit)


def main():
    p = argparse.ArgumentParser(prog="mini_accountant")
    sub = p.add_subparsers(dest="cmd", required=True)

    # close
    c = sub.add_parser("close", help="Run monthly close on a CSV export")
    c.add_argument("--input", required=True)
    c.add_argument("--month", required=True, help="YYYY-MM")
    c.add_argument("--out", required=True)
    c.add_argument("--db", default=DEFAULT_DB)
    c.add_argument("--noninteractive", action="store_true")

    # watch
    w = sub.add_parser("watch", help="Watch a folder for new CSVs and auto-run close")
    w.add_argument("--folder", required=True)
    w.add_argument("--month", required=True, help="YYYY-MM")
    w.add_argument("--out", required=True)
    w.add_argument("--db", default=DEFAULT_DB)

    # trust/untrust
    t = sub.add_parser("trust", help="Mark merchant as trusted (never flagged)")
    t.add_argument("merchant")
    t.add_argument("--db", default=DEFAULT_DB)

    ut = sub.add_parser("untrust", help="Remove merchant from trusted list")
    ut.add_argument("merchant")
    ut.add_argument("--db", default=DEFAULT_DB)

    # suppress/unsuppress
    s = sub.add_parser("suppress", help="Suppress a flag type for a merchant")
    s.add_argument("merchant")
    s.add_argument("flag_type")
    s.add_argument("--db", default=DEFAULT_DB)

    us = sub.add_parser("unsuppress", help="Remove suppression for a merchant flag type")
    us.add_argument("merchant")
    us.add_argument("flag_type")
    us.add_argument("--db", default=DEFAULT_DB)

    # threshold
    th = sub.add_parser("threshold", help="Set max amount threshold for merchant before flags")
    th.add_argument("merchant")
    th.add_argument("max_amount", type=float)
    th.add_argument("--db", default=DEFAULT_DB)

    # business tag
    b = sub.add_parser("business", help="Set business_use tag for a merchant (true/false)")
    b.add_argument("merchant")
    b.add_argument("value", choices=["true", "false"])
    b.add_argument("--db", default=DEFAULT_DB)

    args = p.parse_args()

    # Ensure data dir exists if using default db
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)

    if args.cmd == "close":
        agent = _build_agent(args.db)
        res = agent.run_monthly_close(
            input_path=args.input,
            month=args.month,
            out_dir=args.out,
            interactive=(not args.noninteractive),
        )
        # Exit after run
        return

    if args.cmd == "watch":
        watch_folder(args.folder, args.month, args.out, args.db)
        return

    # policy commands
    policy = PolicyStore(args.db)

    if args.cmd == "trust":
        policy.trust(args.merchant)
        print(f"Trusted: {args.merchant}")
        return

    if args.cmd == "untrust":
        policy.untrust(args.merchant)
        print(f"Untrusted: {args.merchant}")
        return

    if args.cmd == "suppress":
        policy.suppress_flag(args.merchant, args.flag_type)
        print(f"Suppressed {args.flag_type} for {args.merchant}")
        return

    if args.cmd == "unsuppress":
        policy.unsuppress_flag(args.merchant, args.flag_type)
        print(f"Unsuppressed {args.flag_type} for {args.merchant}")
        return

    if args.cmd == "threshold":
        policy.set_threshold(args.merchant, args.max_amount)
        print(f"Set threshold for {args.merchant} to {args.max_amount}")
        return

    if args.cmd == "business":
        policy.set_business_use(args.merchant, args.value == "true")
        print(f"Business use for {args.merchant}: {args.value}")
        return
