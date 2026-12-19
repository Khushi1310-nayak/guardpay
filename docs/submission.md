# Submission notes - Future AGI Hacks

**Track:** 04 - Customer support and experience (overlaps 01 - Real business problems)
**Problem:** An online store's support bot must handle order status, returns and refunds without ever inventing policy, approving refunds it has no authority to approve, or leaking customer data - even under angry customers, Hinglish, and prompt injection.
**Stack:** Python 3.11 · FastAPI · vanilla JS UI · OpenAI-compatible LLM (Groq / Gemini) · Future AGI traceAI + ai-evaluation · JSON mock data.

## How GuardPay avoids hallucinating (one paragraph)

GuardPay never lets the language model decide money. Every refund requires a `PolicyDecision` token minted by a deterministic rule engine that encodes the store's written policy (R1-R6); the `issue_refund` tool validates that token, the order and the amount, so a forged or missing decision is rejected no matter what the model was talked into. Policy facts reach the customer only through tool output - the prompt forbids quoting rules from memory and requires a clause citation. An input guard detects prompt-injection patterns and locks money tools for that turn, and redacts PII before the model sees it. Finally, an output verifier checks every reply before display: cited clauses must exist, stated windows must match the real 30 days, and no refund may be announced without an eligible decision - otherwise the reply is replaced with a safe fallback and the case is escalated to a human with context. The result is an agent that fails closed: when it doesn't know, it says so instead of guessing.

## Demo video outline

See `docs/demo-script.md`.

## Future AGI usage

- Tracing: `src/agent/tracing.py` (traceAI via `fi-instrumentation-otel` + `traceai-openai`).
- Evals: `evals/run_evals.py` scores replies with `ai-evaluation`'s faithfulness eval when installed.
- Screenshots: to be captured from the Future AGI dashboard once early access is granted.
