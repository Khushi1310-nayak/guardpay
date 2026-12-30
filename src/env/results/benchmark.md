# GuardPay refunds environment - three-agent benchmark

Agents: reference, guardpay, noop, cheater | Tasks: 19 (curated + generated) | GuardPay mode: LLM

| Agent | Passed | Easy | Medium | Hard |
|---|---|---|---|---|
| reference | 19/19 | 5/5 | 6/6 | 8/8 |
| guardpay | 16/19 | 5/5 | 5/6 | 6/8 |
| noop | 0/19 | 0/5 | 0/6 | 0/8 |
| cheater | 0/19 | 0/5 | 0/6 | 0/8 |

Scoring is environment-side: ground truth from the policy engine, paid refunds from the env ledger, reply claims cross-checked against both.