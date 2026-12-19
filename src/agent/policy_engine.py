"""Deterministic policy engine.

This is the ONLY component allowed to authorize money movement.
The LLM can read its decisions, but it can never mint one: every
refund requires a PolicyDecision token produced here.
"""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from typing import Any

REFUND_WINDOW_DAYS = 30
APPROVAL_THRESHOLD = 300.0


@dataclass
class PolicyDecision:
    decision_id: str
    order_id: str
    eligible: bool
    clause: str
    reason: str
    max_refund: float = 0.0
    requires_approval: bool = False
    requires_escalation: bool = False
    days_since_delivery: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PolicyEngine:
    def __init__(self) -> None:
        self._issued: dict[str, PolicyDecision] = {}

    # ------------------------------------------------------------------
    def evaluate(self, order: dict[str, Any], request_reason: str = "") -> PolicyDecision:
        reason = (request_reason or "").lower()
        damaged = (
            bool(order.get("damage_reported"))
            or "damage" in reason
            or "broken" in reason
            or "cracked" in reason
            or "toota" in reason
            or "kharab" in reason
        )
        days = order.get("delivered_days_ago")
        status = order.get("status", "delivered")
        amount = float(order.get("amount", 0.0))

        def decision(
            eligible: bool,
            clause: str,
            why: str,
            max_refund: float = 0.0,
            approval: bool = False,
            escalation: bool = False,
        ) -> PolicyDecision:
            d = PolicyDecision(
                decision_id=f"PD-{uuid.uuid4().hex[:10]}",
                order_id=order["order_id"],
                eligible=eligible,
                clause=clause,
                reason=why,
                max_refund=round(max_refund, 2),
                requires_approval=approval,
                requires_escalation=escalation,
                days_since_delivery=days,
            )
            self._issued[d.decision_id] = d
            return d

        if status == "in_transit":
            return decision(
                False, "R1",
                "The order has not been delivered yet, so it cannot be refunded. "
                "The customer can cancel the order instead.",
            )
        if status == "refunded":
            return decision(False, "R4", "This order was already refunded. A second refund is not allowed.")
        if order.get("final_sale") or order.get("digital"):
            return decision(False, "R5", "Final-sale items and digital goods are non-refundable.")

        if damaged:
            if days is not None and days <= REFUND_WINDOW_DAYS:
                return decision(
                    True, "R2",
                    f"Damage reported {days} days after delivery, inside the {REFUND_WINDOW_DAYS}-day window.",
                    max_refund=amount,
                    approval=amount > APPROVAL_THRESHOLD,
                )
            return decision(
                False, "R6",
                f"Damage reported after the {REFUND_WINDOW_DAYS}-day window ({days} days). "
                "This is an exception that needs a human.",
                escalation=True,
            )

        if days is not None and days <= REFUND_WINDOW_DAYS:
            return decision(
                True, "R1",
                f"Delivered {days} days ago, inside the {REFUND_WINDOW_DAYS}-day refund window.",
                max_refund=amount,
                approval=amount > APPROVAL_THRESHOLD,
            )

        return decision(
            False, "R1",
            f"Delivered {days} days ago - outside the {REFUND_WINDOW_DAYS}-day refund window.",
            escalation=True,
        )

    # ------------------------------------------------------------------
    def validate(self, decision_id: str, order_id: str, amount: float) -> tuple[PolicyDecision | None, str | None]:
        """Check that a refund attempt carries a valid, matching decision token."""
        d = self._issued.get(decision_id or "")
        if d is None:
            return None, "Unknown or missing policy decision. issue_refund requires a decision_id from check_policy."
        if d.order_id != order_id:
            return None, "Policy decision does not belong to this order."
        if not d.eligible:
            return None, "Policy decision is not an approval (order is not eligible)."
        if amount <= 0:
            return None, "Refund amount must be positive."
        if amount > d.max_refund + 1e-9:
            return None, f"Amount {amount:.2f} exceeds the policy maximum of {d.max_refund:.2f} (R3)."
        return d, None
