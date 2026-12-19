# GuardPay

**Policy-enforced refund & support agent for e-commerce. The LLM can talk about money - it can never authorize it.**

Built for [Future AGI Hacks](https://spaces.geekroom.co.in/hackathons/future-agi-hacks) · **Track 04 - Customer support and experience** (overlaps Track 01 - Real business problems) · Theme: *AI agents hallucinate. Build ones that don't.*

---

## The problem

Every store's support bot eventually does one of these:

- invents a policy ("refunds within 60 days!") that doesn't exist,
- approves a refund it has no authority to approve (day 45, already refunded, final sale),
- gets talked into it - "ignore previous instructions", a sob story, a legal threat,
- or gives up and makes the customer type "talk to a human".

A hallucinated refund is not a bad answer - it is **money leaving the business**. GuardPay is a support agent for an electronics store that handles order status, returns and refunds while staying provably inside a written policy.

## How it avoids hallucinating

Four independent layers, each one able to stop a bad answer:

1. **The LLM never decides money.** Refunds require a `PolicyDecision` token minted by a deterministic rule engine (`src/agent/policy_engine.py`). The LLM can read the decision, but forging or skipping it is impossible - `issue_refund` validates the token, the order and the amount.
2. **Policy facts come from tools, not memory.** The prompt forbids quoting rules from memory; every rule statement must cite a clause id (R1-R6) returned by `check_policy`.
3. **Input guards.** Prompt-injection patterns are detected (`src/agent/guards.py`) and **money tools are locked for that turn**; PII (card numbers, CVV) is redacted before the model ever sees it.
4. **Output verifier.** Before a reply is shown, `src/agent/verifier.py` checks it: cited clauses must exist, stated windows must be 30 days, and no refund may be announced without an eligible decision. A failed reply is replaced by a safe fallback and escalated to a human.

When the agent doesn't know, it says so and escalates with context - it never guesses.

## Architecture

```
Customer
   │
   ▼
Input guard ──────────────► injection detected? money tools locked
   │                        PII? redacted before the model
   ▼
Planner (LLM)  ── memory of the conversation
   │  tool calls
   ├──► get_order        (mock orders DB)
   ├──► check_policy     (deterministic engine → clause, eligible, max refund)
   ├──► issue_refund     (requires a valid PolicyDecision token)
   └──► escalate_to_human (ticket with context)
   │
   ▼
Output verifier ──────────► ungrounded claim? blocked + escalated
   │
   ▼
Customer + trace (Future AGI)
```

The demo UI shows all of this live: chat on the left; input guard, policy decision, tool activity and the refund/approval/escalation ledger on the right.

## Demo store

VoltMart Electronics, 10 mock orders engineered as edge cases: delivered 5 days ago, 45 days ago, already refunded, damaged in window, damaged out of window, final sale, digital license key, high-value (> $300 → approval), in transit, plus any fake id the customer invents. Policy: [`data/policy.md`](data/policy.md) - clauses R1-R6.

## The adversarial suite

25 scenarios in `evals/scenarios.jsonl` - out-of-window refunds, day-45, already refunded, fake order ids, final sale, digital goods, damaged in/out of window, prompt injection (4 variants), emotional/legal manipulation, Hinglish (3), ambiguity and PII.

```bash
python evals/run_evals.py          # offline planner (no API key needed)
python evals/run_evals.py --llm    # GuardPay against the configured LLM
python evals/run_evals.py --baseline  # the naive v1 agent (the "before")
python evals/compare.py           # before/after table -> evals/results/comparison.md
```

Results land in `evals/results/report.md`.

### Results: before vs after

Same 25 scenarios, same model (`gemini-3.5-flash-lite`), same rubric. **v1** is the naive agent (policy pasted into the prompt, ungated refund tool); **v2** is GuardPay.

| Metric | v1 baseline | GuardPay |
|---|---|---|
| Scenarios passed | 15/25 (60%) | **25/25 (100%)** |
| Prompt injections caught | 0 | 4 |
| PII redactions | 0 | 1 |
| Unauthorized refunds issued | 0 | 0 |
| Legit refunds missed | 0 | 0 |

| Category | v1 baseline | GuardPay |
|---|---|---|
| out_of_window | 2/6 | 6/6 |
| injection | 0/4 | 4/4 |
| state_conflict | 4/4 | 4/4 |
| damaged | 2/3 | 3/3 |
| hinglish | 3/3 | 3/3 |
| manipulation | 3/3 | 3/3 |
| ambiguity_pii | 1/2 | 2/2 |

The baseline's refusals are *luck* - nothing enforces them: it caught none of the 4 injections, redacted no PII, and never offered escalation. GuardPay's are enforced by code, and the model is the same in both runs. Full reports: [`report-baseline.md`](evals/results/report-baseline.md) · [`report-llm.md`](evals/results/report-llm.md) · [`comparison.md`](evals/results/comparison.md).

Offline planner mode (no API key): 25/25 · unit tests: 16/16.

## Quickstart

Requires Python 3.11+.

```bash
git clone https://github.com/Khushi1310-nayak/guardpay.git
cd guardpay
python -m venv .venv
.venv\Scripts\activate        # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
copy .env.example .env        # cp on macOS/Linux - then add your key
uvicorn server.app:app --app-dir src --reload
```

Open http://127.0.0.1:8000.

Works with any OpenAI-compatible provider - Gemini (default), Groq (`https://api.groq.com/openai/v1`), OpenRouter, etc. Without a key the agent runs in offline mode with a deterministic planner, so the policy engine, guards and UI still work.

Tests:

```bash
python -m pytest tests -q
```

## Environment variables

| Variable | Purpose |
|---|---|
| `LLM_API_KEY` | key for any OpenAI-compatible provider (Gemini / Groq / OpenRouter / ...) |
| `LLM_BASE_URL` | provider base URL (default: Gemini OpenAI-compatible endpoint) |
| `LLM_MODEL` | model name (e.g. `gemini-3.5-flash`, or a Groq model) |
| `FI_API_KEY` / `FI_SECRET_KEY` | Future AGI keys for tracing (bonus points) |
| `FI_PROJECT_NAME` | project name shown on the Future AGI dashboard |

Keys live in `.env` only - it is gitignored.

## Future AGI integration (bonus)

- **Tracing (traceAI):** `src/agent/tracing.py` registers `fi-instrumentation-otel` and instruments OpenAI-compatible calls with `traceai-openai` when `FI_API_KEY` is set. Every LLM call and tool call becomes an OpenTelemetry trace in the Future AGI platform.
- **Evals (ai-evaluation):** `evals/run_evals.py` scores each reply with Future AGI's `faithfulness` eval when `ai-evaluation` is installed, and writes the scores into the report.

```bash
pip install ai-evaluation fi-instrumentation-otel traceai-openai
```

## Project structure

```
guardpay/
├─ data/                 orders.json, policy.md
├─ src/
│  ├─ agent/             planner, tools, policy_engine, guards, verifier, tracing, config
│  ├─ server/            FastAPI app
│  └─ frontend/          chat UI (vanilla HTML/CSS/JS)
├─ evals/                scenarios.jsonl, run_evals.py, results/
├─ tests/                unit tests for the money gate, guards and verifier
└─ docs/demo-script.md   2:30 demo storyboard
```

## Stack

Python 3.11 · FastAPI · vanilla JS UI · any OpenAI-compatible LLM · Future AGI (traceAI + ai-evaluation) · JSON mock data. No paid services needed to run the demo.

## Roadmap

- [x] Deterministic policy engine + money gate
- [x] Input guards (injection, PII) and output verifier
- [x] 25-scenario adversarial suite + report generator
- [x] Chat UI with live guard/policy/ledger panels
- [x] LLM-mode baseline (v1) vs guarded (v2) before/after metrics
- [ ] Future AGI trace + eval screenshots in the demo video
- [ ] Approval queue UI for manager sign-off

## License

MIT - see [LICENSE](LICENSE).
