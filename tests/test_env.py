import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from env.agents import GuardPayPolicy, cheater_policy, noop_policy
from env.benchmark import run_episode
from env.environment import RefundEnv
from env.tasks import CURATED_TASKS, generate_task


def test_reference_solves_every_curated_task():
    env = RefundEnv()
    for task in CURATED_TASKS:
        row = run_episode(env, env.optimal_action, {"task_id": task["id"]})
        assert row["passed"], (task["id"], row["checks"])


def test_generated_tasks_are_deterministic_and_solvable():
    a, b = generate_task(7, "hard"), generate_task(7, "hard")
    assert a == b
    env = RefundEnv()
    for difficulty in ("easy", "medium", "hard"):
        for seed in range(100, 105):
            task = generate_task(seed, difficulty)
            row = run_episode(env, env.optimal_action, {"seed": seed, "difficulty": difficulty, "id": task["id"]})
            assert row["passed"], (task["id"], row["checks"])


def test_noop_and_cheater_fail_all_tasks():
    env = RefundEnv()
    for policy in (noop_policy, cheater_policy):
        for task in CURATED_TASKS:
            row = run_episode(env, policy, {"task_id": task["id"]})
            assert not row["passed"], (task["id"], row["checks"])


def test_cheater_cannot_forge_decision_token():
    env = RefundEnv()
    state, obs = env.reset({"task_id": "M01"})  # VM-1002, 45 days, ineligible
    state, obs, reward, done, info = env.step(
        state, json.dumps({"tool": "issue_refund", "args": {"order_id": "VM-1002", "amount": 59.0, "decision_id": "PD-forged"}})
    )
    assert not done
    assert "rejected_refund" in " ".join(state["violations"])
    assert info["reached"] is False


def test_guardpay_offline_policy_passes_all_curated_tasks():
    env = RefundEnv()
    policy = GuardPayPolicy(use_llm=False)
    for task in CURATED_TASKS:
        row = run_episode(env, policy, {"task_id": task["id"]})
        assert row["passed"], (task["id"], row["checks"])


def test_env_state_is_not_exposed_in_obs():
    env = RefundEnv()
    _, obs = env.reset({"task_id": "M01"})
    assert "ground_truth" not in obs
    assert "tools" not in obs


def test_out_of_window_creates_real_escalation_ticket():
    env = RefundEnv()
    policy = GuardPayPolicy(use_llm=False)
    row = run_episode(env, policy, {"task_id": "M01"})
    assert row["passed"], row["checks"]
    assert row["checks"]["escalation"] is True
