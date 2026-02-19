from agent.core.memory import MemoryStore
from pathlib import Path
from agent.finance.ingest import ingest_csv
from agent.finance.categorize import categorize_transaction

def test_ingest_and_categorize(tmp_path):
    db = tmp_path/"mem.sqlite3"
    mem = MemoryStore(db_path=db)
    mem.init()
    # use sample csv
    here = Path(__file__).resolve().parents[1]
    csv = here/"data"/"sample_transactions.csv"
    txs = ingest_csv(str(csv), month="2026-01")
    assert len(txs) > 0
    tx = categorize_transaction(txs[0], mem)
    assert tx.category is not None
