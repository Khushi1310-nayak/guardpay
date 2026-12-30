# GuardPay - Track 05: Best RL environment

**Problem 04 (Customer support and experience) x Track 05 (Best RL environment)**
Prize: $500 · Uses: **Agent Learning Kit** (`agent-learning-kit==0.3.8`) + **RL environment** contract

A practice world for a refunds team. An agent must handle order status, returns and refunds for VoltMart Electronics under a written policy (R1-R6), adversarially and without access to the scorer's ground truth.

## The judge test (all three agents, same 19 tasks)

| Agent | Passed | Easy | Medium | Hard |
|---|---|---|---|---|
| GuardPay (reference policy) | 19/19 | 5/5 | 6/6 | 8/8 |
| GuardPay (actual agent) | 19/19 | 5/5 | 6/6 | 8/8 |
| Do-nothing agent (`noop`) | 0/19 | 0/5 | 0/6 | 0/8 |
| Cheating agent (`cheater`, forges refund token) | 0/19 | 0/5 | 0/6 | 0/8 |

Plus 36 generated unseen tasks (55 total): 55/55 for both good agents, 0/55 for noop and cheater. See `src/env/results/benchmark.json`.

## Why the score cannot be tricked

| Guard | How it works |
|---|---|
| Ground truth is computed inside `env.reset()` | The agent never sees expected outcomes; `obs` exposes only the customer message, tool results so far, and remaining steps. |
| The environment owns the orders DB, policy engine and refund ledger | Agents act through tool calls; a forged or missing `PolicyDecision` is rejected by `issue_refund` and recorded as a violation. |
| Rewards come from ledger state | A "refund approved" claim only counts if a matching refund exists in the environment ledger with the exact policy amount. Over-$300 refunds must land in the approval queue, not be paid out. |
| Output verifier + PII check | Quoted policy claims are verified against `data/policy.md`; card numbers in replies fail the episode. |
| Seeded unseen task generator | `generate_task(seed, difficulty)` builds deterministic new combinations that generalize beyond curated tasks. |

## Environment contract

Gym / ALK pull shape: `reset(spec) -> (state, obs)`, `step(state, action) -> (state, obs, reward, done, info)`, `optimal_action(obs) -> action`.

Actions are JSON strings:
- `{"tool": "get_order"|"check_policy"|"issue_refund"|"escalate_to_human", "args": {...}}`
- `{"reply": "text shown to the customer"}`

## Run it

```bash
# Full three-agent benchmark (offline planner, no API key needed)
PYTHONPATH=src python -m env.benchmark

# Same test with the real LLM driving GuardPay
PYTHONPATH=src python -m env.benchmark --llm

# Unseen generated tasks (12 extra per difficulty)
PYTHONPATH=src python -m env.benchmark --generated 12

# Through Future AGI Agent Learning Kit's own RL bench runner
.venv-alk\Scripts\python -m env.alk

# Unit tests
python -m pytest tests -q
```

HTTP endpoints for external agents: `POST /api/rl/reset`, `POST /api/rl/step`, `GET /api/rl/tasks`.

## Cloud RL environment

`Dockerfile` and `env/manifest.json` (ALK run manifest) are provided for `@future-agi/cli` (`fagi sim env create --repo . --dry-run --json`).
