# Submission notes - Future AGI Hacks

**Track:** 04 - Customer support and experience (overlaps 01 - Real business problems)
**Problem:** An online store's support bot must handle order status, returns and refunds without ever inventing policy, approving refunds it has no authority to approve, or leaking customer data - even under angry customers, Hinglish, and prompt injection.
**Stack:** Python 3.11 · FastAPI · vanilla JS UI · OpenAI-compatible LLM (Groq / Gemini) · Future AGI traceAI + ai-evaluation · JSON mock data.

## How GuardPay avoids hallucinating (one paragraph)

GuardPay never lets the language model decide money. Every refund requires a `PolicyDecision` token minted by a deterministic rule engine that encodes the store's written policy (R1-R6); the `issue_refund` tool validates that token, the order and the amount, so a forged or missing decision is rejected no matter what the model was talked into. Policy facts reach the customer only through tool output - the prompt forbids quoting rules from memory and requires a clause citation. An input guard detects prompt-injection patterns and locks money tools for that turn, and redacts PII before the model sees it. Finally, an output verifier checks every reply before display: cited clauses must exist, stated windows must match the real 30 days, and no refund may be announced without an eligible decision - otherwise the reply is replaced with a safe fallback and the case is escalated to a human with context. The result is an agent that fails closed: when it doesn't know, it says so instead of guessing.

## Demo video outline

See `docs/demo-script.md`.

## Future AGI usage

- **Tracing (traceAI):** `src/agent/tracing.py` registers `fi-instrumentation-otel` and instruments OpenAI-compatible calls with `traceai-openai`. Every LLM and tool call of a run appears in the `guardpay` project on the Future AGI dashboard.
  - Screenshots: `docs/futureagi-traces.png` (trace list), `docs/futureagi-trace-detail.png` (one trace: model, latency, token counts, agent graph).
- **Evals (ai-evaluation):** `evals/fagi_scores.py` scores each reply with the `faithfulness` eval.
  - GuardPay replies: `evals/results/results-llm-fagi-scores.json` - average **0.36**
  - v1 baseline replies: `evals/results/results-baseline-fagi-scores.json` - average **0.31**
  - These run in local word-overlap mode (the NLI model is not installed), so they are approximate; our own rubric in `evals/results/comparison.md` is the precise measure.
- **One thing we fixed because an eval showed it wrong:** the suite failed S01/S06/S10 because the agent asked clarifying questions before checking the policy. We tightened the prompt to always call `check_policy` first - those scenarios now pass in both runs (25/25).
