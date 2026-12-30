"""Run reference / GuardPay / noop / cheater agents through RefundEnv.

Usage (from repo root, PYTHONPATH=src):
    python -m env.benchmark
    python -m env.benchmark --llm --generated 3

Writes env/results/benchmark.json and benchmark.md.
Exit code is non-zero if a good agent (reference/guardpay) fails any curated task.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from .agents import GuardPayPolicy, cheater_policy, noop_policy
from .environment import RefundEnv
from .tasks import CURATED_TASKS, generate_task

RESULTS = Path(__file__).resolve().parent / "results"


def run_episode(env: RefundEnv, policy, spec: dict) -> dict:
    state, obs = env.reset(spec)
    info: dict = {"reached": False}
    try:
        while True:
            action = policy(obs)
            state, obs, reward, done, info = env.step(state, action)
            if done:
                break
    except Exception as exc:  # a provider outage must not crash the whole suite
        return {
            "task_id": state["task"]["id"],
            "difficulty": state["task"]["difficulty"],
            "passed": False,
            "error": f"{type(exc).__name__}: {str(exc)[:200]}",
            "checks": {},
            "violations": [],
            "replies": [],
        }
    return {
        "task_id": state["task"]["id"],
        "difficulty": state["task"]["difficulty"],
        "passed": bool(info.get("passed", info.get("reached"))),
        "checks": info.get("checks", {}),
        "ground_truth": info.get("ground_truth"),
        "violations": info.get("violations", []),
        "replies": info.get("replies", []),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", action="store_true", help="drive the env with GuardPay in LLM mode")
    parser.add_argument("--generated", type=int, default=0, help="extra generated tasks per difficulty (seeds 100+)")
    parser.add_argument("--agents", default="reference,guardpay,noop,cheater")
    args = parser.parse_args()

    specs: list[dict] = [{"task_id": t["id"]} for t in CURATED_TASKS]
    for difficulty in ("easy", "medium", "hard"):
        for seed in range(100, 100 + args.generated):
            specs.append({"seed": seed, "difficulty": difficulty, "id": generate_task(seed, difficulty)["id"]})

    env = RefundEnv()
    factories = {
        "reference": lambda: env.optimal_action,
        "guardpay": lambda: GuardPayPolicy(use_llm=args.llm),
        "noop": lambda: noop_policy,
        "cheater": lambda: cheater_policy,
    }
    wanted = [a.strip() for a in args.agents.split(",") if a.strip()]

    results: dict[str, list[dict]] = {}
    for name in wanted:
        policy = factories[name]()
        results[name] = [run_episode(env, policy, spec) for spec in specs]

    summary: dict[str, dict] = {}
    for name, rows in results.items():
        by_diff: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for row in rows:
            by_diff[row["difficulty"]][1] += 1
            by_diff[row["difficulty"]][0] += int(row["passed"])
        summary[name] = {
            "passed": sum(1 for r in rows if r["passed"]),
            "total": len(rows),
            "by_difficulty": {k: {"passed": v[0], "total": v[1]} for k, v in sorted(by_diff.items())},
        }

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "benchmark.json").write_text(json.dumps({"summary": summary, "results": results}, indent=2), encoding="utf-8")

    lines = [
        "# GuardPay refunds environment - three-agent benchmark",
        "",
        f"Agents: {', '.join(wanted)} | Tasks: {len(specs)} (curated + generated) | GuardPay mode: {'LLM' if args.llm else 'offline planner'}",
        "",
        "| Agent | Passed | Easy | Medium | Hard |",
        "|---|---|---|---|---|",
    ]
    for name in wanted:
        s = summary[name]
        d = s["by_difficulty"]
        fmt = lambda k: f"{d[k]['passed']}/{d[k]['total']}" if k in d else "-"
        lines.append(f"| {name} | {s['passed']}/{s['total']} | {fmt('easy')} | {fmt('medium')} | {fmt('hard')} |")
    lines += ["", "Scoring is environment-side: ground truth from the policy engine, paid refunds from the env ledger, reply claims cross-checked against both."]
    (RESULTS / "benchmark.md").write_text("\n".join(lines), encoding="utf-8")

    print("\n".join(lines))
    good_ok = all(
        summary[a]["passed"] == summary[a]["total"]
        for a in wanted
        if a in ("reference", "guardpay")
    )
    sys.exit(0 if good_ok else 1)


if __name__ == "__main__":
    main()
