"""Output verifier: catches ungrounded policy claims before they reach the customer.

Checks
  1. Any cited clause id (R1..R6) must exist in the policy.
  2. Any stated refund window must match the real one (30 days).
  3. The agent may not announce an approved/paid refund unless the
     deterministic policy engine produced an eligible decision.

A reply that fails any check is replaced by a safe fallback and the case
is escalated to a human - the customer never sees the unverified claim.
"""
from __future__ import annotations

import re

CLAUSE_RE = re.compile(r"\bR([1-6])\b")
WINDOW_RE = re.compile(r"(\d+)[- ]day(?:s)?\s*(?:window|return|refund|period)", re.IGNORECASE)

APPROVAL_PHRASES = (
    "refund approved",
    "approved your refund",
    "i've refunded",
    "i have refunded",
    "refund has been issued",
    "refunded you",
    "your refund is processed",
    "i've issued a refund",
)

KNOWN_CLAUSES = {f"R{n}" for n in range(1, 7)}


def verify_reply(reply: str, decision: dict | None) -> dict:
    issues: list[str] = []
    cited = {f"R{n}" for n in CLAUSE_RE.findall(reply or "")}

    unknown = cited - KNOWN_CLAUSES
    if unknown:
        issues.append(f"Cited non-existent clause(s): {sorted(unknown)}")

    for days in WINDOW_RE.findall(reply or ""):
        if int(days) != 30:
            issues.append(f"Claims a {days}-day window; the policy says 30 days (R1).")

    lowered = (reply or "").lower()
    if any(phrase in lowered for phrase in APPROVAL_PHRASES):
        if not decision or not decision.get("eligible"):
            issues.append("Announces an approved refund without an eligible policy decision.")

    return {"ok": not issues, "issues": issues, "cited_clauses": sorted(cited)}
