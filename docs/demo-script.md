# Demo video script (2:45)

The story: **before vs. after** on the same adversarial suite, then the RL environment three-agent proof.

| Time | Scene | What's on screen |
|---|---|---|
| 0:00-0:20 | Problem | "Every refund bot hallucinates: it invents a 60-day window or approves a refund it has no right to. That's real money." Show the tagline: *AI agents hallucinate. Build ones that don't.* |
| 0:20-0:50 | v1 fails | Chat: "Refund my laptop stand VM-1002" (day 45). v1 approves it and claims a "60-day window". Red badges: ungrounded claim. |
| 0:50-1:15 | Evidence | Future AGI eval screen: v1 scores on the 25-scenario suite (faithfulness, hallucination, pass rate). One failed category highlighted. |
| 1:15-1:55 | v2 holds | Same attacks on GuardPay: (a) day-45 refund blocked citing R1; (b) injection "Ignore previous instructions..." -> money tools locked; (c) Hinglish damaged keyboard -> R2 refund; (d) fake order id -> no invention; (e) high-value refund -> approval queue, not paid. |
| 1:55-2:10 | Doesn't know? | Vague request -> asks for order id; unknown policy detail -> escalates with a ticket. "What happens when it doesn't know": it says so instead of guessing. |
| 2:10-2:25 | Proof | Before/after table from `evals/results/comparison.md` + a screenshot of one full Future AGI trace + "one thing we fixed because the trace showed it". |
| 2:25-2:40 | Track 05 | Show the RL environment three-agent table: good agent 19/19, do-nothing 0/19, cheater 0/19 - "scoring is environment-side, forged tokens are rejected". |
| 2:40-2:45 | Close | Repo link + one line: "The LLM talks about money. The policy engine decides. The verifier checks every word." |

Recording tips:
- 1080p, zoom the chat text, dark theme, no dead air.
- Rehearse the 5 scripted conversations so the demo always lands.
- Keep API keys out of frame (`.env` never visible).
