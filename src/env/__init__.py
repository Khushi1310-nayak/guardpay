"""Track 05 RL environment for GuardPay: a refunds/support practice world.

Problem 04 (customer support) x Track 05 (Best RL environment).
The environment owns the orders DB, the policy engine and the refund
ledger. Agents act through tools; scoring is computed by the environment
from ground truth + ledger state + reply claims - never from anything
the agent says about itself.
"""
from .environment import RefundEnv
from .tasks import CURATED_TASKS, build_task, generate_task, get_task

__all__ = ["RefundEnv", "CURATED_TASKS", "build_task", "generate_task", "get_task"]
