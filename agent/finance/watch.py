from __future__ import annotations
import time
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from ..core.memory import MemoryStore
from ..core.policy import PolicyStore
from ..core.audit import AuditLog
from .agent import FinanceCloseAgent


class _Handler(FileSystemEventHandler):
    def __init__(self, agent: FinanceCloseAgent, month: str, out_dir: str):
        self.agent = agent
        self.month = month
        self.out_dir = out_dir

    def on_created(self, event):
        if event.is_directory:
            return
        p = Path(event.src_path)
        if p.suffix.lower() != ".csv":
            return
        time.sleep(0.4)  # allow file to finish writing
        print(f"[watch] Detected new CSV: {p}")
        self.agent.run_monthly_close(str(p), self.month, self.out_dir, interactive=False)


def watch_folder(folder: str, month: str, out_dir: str, db_path: str) -> None:
    folder_path = Path(folder)
    folder_path.mkdir(parents=True, exist_ok=True)

    memory = MemoryStore(db_path=db_path)
    policy = PolicyStore(db_path=db_path)
    audit = AuditLog(db_path=db_path)

    agent = FinanceCloseAgent(memory=memory, policy=policy, audit=audit)

    observer = Observer()
    observer.schedule(_Handler(agent, month, out_dir), str(folder_path), recursive=False)
    observer.start()

    print(f"[watch] Watching {folder_path} for new CSV files... (Ctrl+C to stop)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
