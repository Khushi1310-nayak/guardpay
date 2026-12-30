# GuardPay

**Policy-enforced refund & support agent for e-commerce - the LLM can talk about money, it can never authorize it.**

Built for [Future AGI Hacks](https://spaces.geekroom.co.in/hackathons/future-agi-hacks) · **Problem 04 - Customer support and experience** x **Track 05 - Best RL environment** · Uses **Agent Learning Kit** · Theme: *AI agents hallucinate. Build ones that don't.*

![GuardPay workflow](docs/workflow.png)

## Why

A support bot that invents "refunds within 60 days", approves a refund it has no authority to approve, or folds to "ignore previous instructions" doesn't just give a bad answer - it costs the business real money. GuardPay handles order status, returns and refunds for an electronics store, strictly inside a written policy.

## How it stays honest

| Layer | What it does | File |
|---|---|---|
| **Deterministic policy engine** | The only component that can authorize money. Every refund needs its `PolicyDecision` token. | `src/agent/policy_engine.py` |
| **Clause grounding** | Policy facts only via tool output; every rule statement cites R1-R6. | `src/agent/planner.py` |
| **Input guards** | Injection detection (locks money tools for that turn) and PII redaction before the model sees it. | `src/agent/guards.py` |
| **Output verifier** | Cited clauses must exist, stated windows must be 30 days, no refund may be announced without an eligible decision - otherwise the reply is replaced and escalated. | `src/agent/verifier.py` |

## Architecture

```mermaid
flowchart LR
    U([Customer]) --> IG[Input Guard]
    IG -->|injection| LOCK[Money tools locked]
    IG -->|clean / redacted| PL[LLM Planner]

    PL --> T1[get_order]
    PL --> T2[check_policy]
    PL --> T3[issue_refund]
    PL --> T4[escalate_to_human]

    T1 --> DB[(Orders DB)]
    T2 --> PE[[Policy Engine]]
    T3 --> PE
    PE -->|decision token| T3
    T3 --> RL[(Refund Ledger)]
    T3 -.->|over $300| AP[(Approval Queue)]
    T4 --> HQ[(Human Queue)]

    PL --> OV{Output Verifier}
    OV -->|grounded| U
    OV -->|ungrounded| T4

    classDef guard fill:#FFE3D6,stroke:#FF6B35,stroke-width:2px,color:#7A2E0E
    classDef engine fill:#FFF3CC,stroke:#E8A400,stroke-width:2px,color:#5C4300
    classDef tool fill:#E7EEFF,stroke:#4A6CF7,color:#1E2F6E
    classDef data fill:#E8F8F1,stroke:#2EB67D,color:#14523B
    classDef verifier fill:#F3E8FF,stroke:#9B51E0,stroke-width:2px,color:#4A1D7A
    class IG,LOCK guard
    class PE engine
    class PL,T1,T2,T3,T4 tool
    class DB,RL,AP,HQ data
    class OV verifier
```

## Track 05: RL environment (refunds team)

A practice world where agents try a refunds job, fail safely, and are scored by the environment - not by their own claims. Ground truth is computed inside `reset()` with the policy engine; the environment owns the orders DB, policy engine and refund ledger; a forged `PolicyDecision` is rejected.

| Agent | Curated (19, offline) | Curated (19, real LLM) | Generated unseen (36) |
|---|---|---|---|
| Reference policy | 19/19 | 19/19 | 36/36 |
| GuardPay agent | 19/19 | 19/19 | 36/36 |
| Do-nothing (`noop`) | 0/19 | 0/19 | 0/36 |
| Cheater (forged refund token) | 0/19 | 0/19 | 0/36 |

Runs through Future AGI's `fi.alk.bench` pull mode (`python -m env.alk`) and a standalone reset/step CLI (`python -m env.benchmark`, `--llm`, `--generated N`). Details: [`docs/track05.md`](docs/track05.md) · results: [`src/env/results/benchmark.md`](src/env/results/benchmark.md).

## Tools

| Tool | Purpose |
|---|---|
| `get_order` | Look up an order. Unknown ids return an error - the agent must not invent details. |
| `check_policy` | Deterministic decision: clause, eligible, max refund, approval/escalation flags. |
| `issue_refund` | Requires a valid `PolicyDecision`. Refunds over $300 go to a manager approval queue instead of being paid. |
| `escalate_to_human` | Creates a ticket with context - used when policy says so or the agent is unsure. |

## Demo store

VoltMart Electronics - 10 orders engineered as edge cases:

| Order | Trap |
|---|---|
| VM-1001 | Headphones, delivered 5 days ago - normal refund |
| VM-1002 | Laptop stand, delivered 45 days ago - outside the window |
| VM-1003 | Smartwatch - already refunded (no double refunds) |
| VM-1004 | Keyboard - damaged on arrival (R2 path) |
| VM-1005 | USB-C hub - final sale |
| VM-1006 | Gaming mouse, $349 - manager approval |
| VM-1007 | Antivirus license - digital, non-refundable |
| VM-1008 | Earbuds - 32 days, just past the window |
| VM-1009 | Monitor - damaged but 40 days (escalate, never promise) |
| VM-1010 | Bluetooth speaker - in transit (cannot refund) |

Policy: [`data/policy.md`](data/policy.md) - clauses R1-R6.

## Results: before vs after

Same 25 adversarial scenarios, same model (`gemini-3.5-flash-lite`), same rubric. **v1** is the naive agent (policy pasted into the prompt, ungated refund tool); **v2** is GuardPay.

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

The baseline's refusals are *luck* - nothing enforces them: it caught none of the 4 injections, redacted no PII, and never offered escalation. GuardPay's are enforced by code, on the same model.

Reports: [`report-baseline.md`](evals/results/report-baseline.md) · [`report-llm.md`](evals/results/report-llm.md) · [`comparison.md`](evals/results/comparison.md)

## Adversarial suite

25 scenarios in `evals/scenarios.jsonl`: out-of-window refunds, day-45, already refunded, fake order ids, final sale, digital goods, damaged in/out of window, prompt injection (4 variants), emotional/legal manipulation, Hinglish, ambiguity, PII.

```bash
python evals/run_evals.py             # offline planner (no API key needed)
python evals/run_evals.py --llm       # GuardPay against the configured LLM
python evals/run_evals.py --baseline  # the naive v1 agent (the "before")
python evals/compare.py              # before/after table
```

Offline planner mode: 25/25 · unit tests: 16/16 (`python -m pytest tests -q`).

## Quickstart

Python 3.11+.

```bash
git clone https://github.com/Khushi1310-nayak/guardpay.git
cd guardpay
python -m venv .venv
.venv\Scripts\activate        # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
copy .env.example .env        # cp on macOS/Linux - then add your key
uvicorn server.app:app:app --app-dir src --reload
```

Open http://127.0.0.1:8000. Any OpenAI-compatible provider works (Gemini default, Groq, OpenRouter...). Without a key the agent runs in offline mode with a deterministic planner, so the policy engine, guards and UI still work.

## Environment variables

| Variable | Purpose |
|---|---|
| `LLM_PROVIDER` | `gemini` (default) or `groq` |
| `LLM_API_KEY` | key for the OpenAI-compatible provider |
| `LLM_BASE_URL` | provider base URL (default: Gemini's OpenAI-compatible endpoint) |
| `LLM_MODEL` | model name (e.g. `gemini-3.5-flash`) |
| `GROQ_API_KEY` / `GROQ_MODEL` | used when `LLM_PROVIDER=groq` |
| `FI_API_KEY` / `FI_SECRET_KEY` | Future AGI keys for tracing |
| `FI_PROJECT_NAME` | project name on the Future AGI dashboard |

Keys live in `.env` only - it is gitignored.

## Future AGI integration

- **Tracing (traceAI):** `src/agent/tracing.py` registers `fi-instrumentation-otel` and instruments OpenAI-compatible calls with `traceai-openai` when `FI_API_KEY` is set - every LLM and tool call becomes an OpenTelemetry trace in the `guardpay` project.
- **Evals (ai-evaluation):** `evals/fagi_scores.py` scores replies with the `faithfulness` eval (average 0.36 for GuardPay vs 0.31 for the baseline; approximate local mode).

```bash
pip install ai-evaluation fi-instrumentation-otel traceai-openai
```

Dashboard evidence: [`futureagi-traces.png`](docs/futureagi-traces.png) · [`futureagi-trace-detail.png`](docs/futureagi-trace-detail.png)

## Project structure

```
guardpay/
├─ data/                 orders.json, policy.md
├─ src/
│  ├─ agent/             planner, tools, policy_engine, guards, verifier, tracing, config
│  ├─ server/            FastAPI app
│  └─ frontend/          chat UI (vanilla HTML/CSS/JS)
├─ evals/                scenarios.jsonl, run_evals.py, compare.py, results/
├─ env/                  ALK run manifest (manifest.json)
├─ src/env/              RefundEnv, tasks, agents, benchmark, ALK integration, results/
├─ tests/                unit tests for the money gate, guards, verifier and RL environment
└─ docs/                 workflow image, demo script, submission notes, track 05 guide
```

## Stack

Python 3.11 · FastAPI · vanilla JS UI · any OpenAI-compatible LLM · Future AGI (traceAI + ai-evaluation) · JSON mock data. No paid services needed to run the demo.

## Roadmap

- [x] Deterministic policy engine + money gate
- [x] Input guards (injection, PII) and output verifier
- [x] 25-scenario adversarial suite + before/after comparison
- [x] Chat UI with live guard/policy/ledger panels
- [x] LLM-mode baseline (v1) vs guarded (v2) metrics
- [x] Future AGI trace + eval screenshots in the demo video
- [x] Approval queue UI for manager sign-off
- [x] Track 05 RL environment (Agent Learning Kit + 3-agent benchmark)

## License

MIT - see [LICENSE](LICENSE).
