# Mini Accountant Agent (Python)

Mini Accountant Agent is an autonomous, goal-driven AI finance agent that performs an end-to-end monthly close on standard bank-export CSV transaction data.

Rather than serving as a simple spending dashboard, the system operates as a bookkeeping assistant by executing the full monthly reconciliation workflow:

- Categorizing transactions using rules and persistent merchant memory stored in SQLite  
- Detecting duplicate charges and unusually large transactions  
- Identifying likely recurring subscriptions  
- Generating accountant-ready reporting outputs (Excel, Markdown, JSON, Action Center, and Tax Export)  

This is a local-first prototype. No bank logins or credentials are required. Users provide exported transaction CSV files, which is the standard format supported by most financial institutions and accounting tools.

---

## Key Capabilities

The agent demonstrates real agentic behavior through:

- Goal → Plan → Execute monthly close workflow  
- Tool-based execution (file ingestion, memory persistence, report generation)  
- Persistent learning via SQLite merchant-category memory  
- Interactive clarification when uncertainty is detected  
- Action Center generation for structured human review  
- ML-based anomaly detection using a PyTorch autoencoder model  

---

## Quickstart (Full Command Block)

Run the following commands from the project root:

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate

# 2. Install the project in editable mode
pip install -e .

# 3. Run a demo monthly close (sample data included)
mini_accountant close --input data/sample_transactions.csv --month 2026-01 --out outputs

# 4. Test learning and clarification behavior (November includes an unknown merchant)
mini_accountant close --input data/sample_transactions.csv --month 2025-11 --out outputs

# 5. View generated outputs
ls outputs/

# 6. Open the Excel close report
open outputs/monthly_close_2026-01.xlsx

# 7. List learned merchant-category mappings
mini_accountant memory --list

# 8. Manually set a merchant category
mini_accountant memory --set "STARBUCKS" Meals

# 9. Forget a merchant mapping (forces clarification next run)
sqlite3 data/agent_ledger.db "DELETE FROM merchant_category WHERE merchant='BOBS THANKSGIVING BUFFET';"

# 10. Rerun November to confirm the agent asks again
mini_accountant close --input data/sample_transactions.csv --month 2025-11 --out outputs
