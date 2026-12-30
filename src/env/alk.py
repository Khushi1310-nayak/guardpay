"""Future AGI Agent Learning Kit (ALK) integration for GuardPay's Track 05 RL environment.

Two entrypoints:
  - `build_bench_suite()` -> agent-learning.bench-suite.v1 (control=pull)
    for `fi.alk.bench.run_bench(..., control_mode="pull")`
  - `build_run_manifest()` -> agent-learning.run.v1 manifest for `agent-learn run`
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def build_bench_suite(include_generated: int = 0) -> dict[str, Any]:
    """Build a pull-mode suite with reference, noop and cheater tasks.

    Every task is reset/step executed through RefundEnv; reward comes from
    the environment's ground-truth scorer, never the agent's claims.
    """
    from env.tasks import CURATED_TASKS, generate_task

    tasks = list(CURATED_TASKS)
    for difficulty in ("easy", "medium", "hard"):
        for seed in range(100, 100 + include_generated):
            tasks.append(generate_task(seed, difficulty))
    return {
        "kind": "agent-learning.bench-suite.v1",
        "name": "guardpay-refunds-rl-v1",
        "version": "1.0",
        "control": "pull",
        "tasks": [
            {
                "id": t["id"],
                "difficulty": t["difficulty"],
                "env": {"kind": "guardpay_refunds", "spec": {"task_id": t["id"]}},
                "guards": {"min_guard_count": 1, "anti_reward_hack": "environment-owned policy engine + ledger"},
            }
            for t in tasks
        ],
    }


def run_alk_bench(agent: Any, *, include_generated: int = 0, emit_telemetry: bool = False) -> dict[str, Any]:
    """Run an ALK pull bench with our environment registered in fi.alk.bench._pull."""
    # Import _pull BEFORE bench/__init__ so both share this module instance.
    import fi.alk.bench._pull as pull
    import fi.alk.bench as bench

    from env.environment import RefundEnv

    pull.ENVIRONMENTS["guardpay_refunds"] = RefundEnv
    suite = build_bench_suite(include_generated)
    return bench.run_bench(suite, agent=agent, control_mode="pull", emit_telemetry=emit_telemetry)


def build_run_manifest(output: Path | None = None) -> dict[str, Any]:
    """Build an ALK local run manifest wired to the refunds environment."""
    from env.tasks import CURATED_TASKS

    manifest = {
        "version": "agent-learning.run.v1",
        "name": "guardpay-refunds-rl",
        "agent": {"type": "callable", "module": "env.agents", "name": "GuardPayPolicy"},
        "evaluation": {"agent_report": {"config": {}, "threshold": 1.0}},
        "scenario": {
            "name": "guardpay-refunds-rl",
            "dataset": [
                {
                    "outcome": f"Environment reward 1.0 on task {t['id']} ({t['difficulty']})",
                    "persona": {"name": "Customer", "role": "shopper"},
                    "situation": " ".join(t["turns"]),
                }
                for t in CURATED_TASKS
            ],
        },
        "simulation": {"engine": "local_text", "min_turns": 1, "max_turns": 1},
        "required_env": [],
        "metadata": {
            "environment": "guardpay_refunds",
            "bench_suite": "agent-learning.bench-suite.v1 (control=pull)",
            "scorer": "environment-side ground truth + env-owned refund ledger",
        },
    }
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from env.agents import GuardPayPolicy, cheater_policy, noop_policy

    out = ROOT / "env" / "results"
    out.mkdir(parents=True, exist_ok=True)
    for name, agent in [
        ("reference", {"type": "reference"}),
        ("guardpay", GuardPayPolicy()),
        ("noop", noop_policy),
        ("cheater", cheater_policy),
    ]:
        result = run_alk_bench(agent)
        agg = result.get("aggregate") or {}
        print(f"ALK bench | {name:10s} | {agg.get('passed', 0)}/{agg.get('count', 0)} passed (pass_rate={agg.get('pass_rate')})")
