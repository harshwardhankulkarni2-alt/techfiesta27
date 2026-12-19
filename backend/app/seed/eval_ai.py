"""Evaluate question-to-CO AI/mock mapper against dbms_ground_truth.json (docs/06 §7)."""

import json
from pathlib import Path

from app.services.ai.mock import mock_question_co_map

GROUND_TRUTH_PATH = Path(__file__).parent / "fixtures" / "dbms_ground_truth.json"

DBMS_COS = [
    {
        "code": "CO1",
        "statement": "Design ER diagrams and relational schemas for given requirements",
    },
    {"code": "CO2", "statement": "Write SQL queries including joins, subqueries and aggregates"},
    {
        "code": "CO3",
        "statement": "Apply normalization techniques to decompose relations up to BCNF",
    },
    {
        "code": "CO4",
        "statement": "Analyze transaction schedules for serializability and recoverability",
    },
    {"code": "CO5", "statement": "Use NoSQL databases and explain when to choose them"},
]


def evaluate() -> dict:
    if not GROUND_TRUTH_PATH.exists():
        raise FileNotFoundError(
            "Ground truth fixture missing. Run `python -m app.seed.seed` first."
        )
    truth = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    pred = mock_question_co_map({"cos": DBMS_COS, "questions": truth})
    pred_by_q = {item["q_no"]: item["co_codes"][0]["co_code"] for item in pred["items"]}

    correct = sum(1 for row in truth if pred_by_q.get(row["q_no"]) == row["co_code"])
    total = len(truth)
    accuracy = round(correct / total, 3) if total else 0.0
    return {"correct": correct, "total": total, "accuracy": accuracy, "predictions": pred_by_q}


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
