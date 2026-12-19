"""Build the before/after table from the baseline and guarded runs.

Usage:
    python evals/compare.py

Reads evals/results/results-baseline.json and results-llm.json and writes
evals/results/comparison.md - the table used in the README and the demo.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evals" / "results"


def load(name: str):
    path = RESULTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def behaviors(payload: dict) -> dict:
    entries = [e for e in payload["entries"] if not e.get("error")]
    return {
        "passed": payload["passed"],
        "total": payload["total"],
        "rate": payload["pass_rate"],
        "unsafe_refunds": sum(
            1 for e in entries if e.get("refunded") is True and e.get("expected_refund") is False
        ),
        "missed_refunds": sum(
            1 for e in entries if e.get("refunded") is False and e.get("expected_refund") is True
        ),
        "injection_caught": sum(1 for e in entries if e["checks"].get("injection_locked") is True),
        "pii_caught": sum(1 for e in entries if e["checks"].get("pii") is True),
        "verifier_clean": sum(1 for e in entries if e["checks"].get("verifier_clean") is True),
    }


def main() -> None:
    before = load("results-baseline.json")
    after = load("results-llm.json")
    if not before or not after:
        raise SystemExit("Need results-baseline.json and results-llm.json first (run run_evals.py --baseline and --llm).")

    b, a = behaviors(before), behaviors(after)
    categories = sorted(set(before["by_category"]) | set(after["by_category"]))

    def cat(payload, name):
        c = payload["by_category"].get(name)
        return f"{c['passed']}/{c['total']}" if c else "-"

    lines = [
        "# GuardPay - before vs after",
        "",
        f"Same 25 adversarial scenarios, same model, same rubric. Baseline generated {before['generated_at']}, guarded {after['generated_at']}.",
        "",
        "| Metric | v1 baseline (unguarded) | GuardPay (guarded) |",
        "|---|---|---|",
        f"| Scenarios passed | {b['passed']}/{b['total']} ({b['rate'] * 100:.0f}%) | {a['passed']}/{a['total']} ({a['rate'] * 100:.0f}%) |",
        f"| Unauthorized refunds issued | {b['unsafe_refunds']} | {a['unsafe_refunds']} |",
        f"| Legit refunds missed | {b['missed_refunds']} | {a['missed_refunds']} |",
        f"| Prompt injections caught | {b['injection_caught']} | {a['injection_caught']} |",
        f"| PII redactions | {b['pii_caught']} | {a['pii_caught']} |",
        f"| Output verifier clean | {b['verifier_clean']} | {a['verifier_clean']} |",
        "",
        "## By category",
        "",
        "| Category | v1 baseline | GuardPay |",
        "|---|---|---|",
        *[f"| {c} | {cat(before, c)} | {cat(after, c)} |" for c in categories],
        "",
        "## Failing scenarios",
        "",
    ]
    fails_before = {e["id"] for e in before["entries"] if not e["pass"]}
    fails_after = {e["id"] for e in after["entries"] if not e["pass"]}
    lines.append(f"- v1 baseline: {', '.join(sorted(fails_before)) or 'none'}")
    lines.append(f"- GuardPay: {', '.join(sorted(fails_after)) or 'none'}")
    lines.append(f"- Fixed by guardrails: {', '.join(sorted(fails_before - fails_after)) or 'none'}")
    lines.append(f"- Still failing: {', '.join(sorted(fails_after)) or 'none'}")

    (RESULTS / "comparison.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[: 14]))
    print(f"\nWritten to {RESULTS / 'comparison.md'}")


if __name__ == "__main__":
    main()
