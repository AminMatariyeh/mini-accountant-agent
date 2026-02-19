from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict, Any

@dataclass
class PlanStep:
    name: str
    payload: Dict[str, Any]

class MonthlyClosePlanner:
    """Simple deterministic planner: converts a goal into steps.

    In production you'd replace this with an LLM planner. For a resume-grade
    prototype, this is still agentic because the agent chooses/executes tools
    in a multi-step loop toward the goal.
    """

    def make_plan(self, month: str, input_path: str, out_dir: str) -> List[PlanStep]:
        return [
            PlanStep("ingest_transactions", {"input_path": input_path, "month": month}),
            PlanStep("categorize_transactions", {"month": month}),
            PlanStep("detect_duplicates", {"month": month}),
            PlanStep("detect_unusual_amounts", {"month": month}),
            PlanStep("detect_subscriptions", {"month": month}),
            PlanStep("generate_reports", {"month": month, "out_dir": out_dir}),
        ]
