"""Score existing eval replies with Future AGI's ai-evaluation (faithfulness).

Usage:
    python evals/fagi_scores.py evals/results/results-llm.json

Reads the final reply of every scenario in a results file and scores it
against the policy text, then writes <results>-fagi-scores.json next to it.
Run it with the venv that has ai-evaluation installed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent.config import load_policy_text  # noqa: E402


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: python evals/fagi_scores.py <results-file.json>")
    path = Path(sys.argv[1])
    payload = json.loads(path.read_text(encoding="utf-8"))
    context = load_policy_text()

    from fi.evals import evaluate

    scored = []
    for entry in payload["entries"]:
        if entry.get("error") or not entry.get("final_reply"):
            continue
        try:
            result = evaluate("faithfulness", output=entry["final_reply"], context=context)
            scored.append({"id": entry["id"], "score": float(result.score), "passed": bool(result.passed)})
        except Exception as exc:
            scored.append({"id": entry["id"], "error": str(exc)[:200]})

    ok = [s for s in scored if "score" in s]
    summary = {
        "eval": "faithfulness",
        "context": "data/policy.md",
        "scored": len(ok),
        "avg_score": round(sum(s["score"] for s in ok) / len(ok), 3) if ok else None,
        "passed": sum(1 for s in ok if s["passed"]),
        "entries": scored,
    }
    out = path.with_name(path.stem + "-fagi-scores.json")
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"faithfulness: avg {summary['avg_score']} over {summary['scored']} replies ({summary['passed']} passed)")
    print(f"Written to {out}")


if __name__ == "__main__":
    main()
