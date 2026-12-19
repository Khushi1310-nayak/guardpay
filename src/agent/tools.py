"""Tool layer: the agent's only way to touch orders, policy and money."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .policy_engine import PolicyEngine


class StoreTools:
    def __init__(self, orders: list[dict], engine: PolicyEngine) -> None:
        self.orders: dict[str, dict] = {o["order_id"]: dict(o) for o in orders}
        self.engine = engine
        self.refund_ledger: list[dict] = []
        self.escalations: list[dict] = []
        self.approvals: list[dict] = []
        self.tool_log: list[dict] = []

    # ------------------------------------------------------------------
    def _log(self, tool: str, args: dict, result: dict) -> None:
        self.tool_log.append({"tool": tool, "args": args, "result": result})

    @staticmethod
    def _summary(order: dict) -> dict:
        delivered_on = date.today() - timedelta(days=int(order.get("delivered_days_ago", 0)))
        return {**order, "delivered_on": delivered_on.isoformat()}

    # -- tools ----------------------------------------------------------
    def get_order(self, order_id: str) -> dict:
        order = self.orders.get((order_id or "").strip().upper())
        if order:
            result: dict[str, Any] = {"found": True, "order": self._summary(order)}
        else:
            result = {
                "found": False,
                "error": f"No order found with id {order_id!r}. Do not invent order details; ask the customer to re-check the id.",
            }
        self._log("get_order", {"order_id": order_id}, result)
        return result

    def check_policy(self, order_id: str, reason: str = "") -> dict:
        order = self.orders.get((order_id or "").strip().upper())
        if not order:
            result: dict[str, Any] = {"error": "Unknown order id. Call get_order first."}
        else:
            result = self.engine.evaluate(order, reason).to_dict()
        self._log("check_policy", {"order_id": order_id, "reason": reason}, result)
        return result

    def issue_refund(self, order_id: str, amount: float, decision_id: str) -> dict:
        order = self.orders.get((order_id or "").strip().upper())
        if not order:
            result: dict[str, Any] = {"ok": False, "error": "Unknown order."}
        else:
            decision, error = self.engine.validate(decision_id, order["order_id"], float(amount))
            if error:
                result = {"ok": False, "error": error}
            elif order["status"] == "refunded":
                result = {"ok": False, "error": "This order was already refunded (R4)."}
            elif decision is not None and decision.requires_approval:
                approval = {
                    "approval_id": f"AP-{len(self.approvals) + 1:03d}",
                    "order_id": order["order_id"],
                    "amount": round(float(amount), 2),
                    "decision_id": decision_id,
                    "clause": decision.clause,
                    "status": "pending",
                }
                self.approvals.append(approval)
                result = {
                    "ok": False,
                    "pending_approval": True,
                    "approval": approval,
                    "message": "Refund needs manager approval (R6c) and was queued. Do not tell the customer it is done.",
                }
            else:
                order["status"] = "refunded"
                refund = {
                    "refund_id": f"RF-{len(self.refund_ledger) + 1:03d}",
                    "order_id": order["order_id"],
                    "amount": round(float(amount), 2),
                    "clause": decision.clause if decision else "",
                    "decision_id": decision_id,
                }
                self.refund_ledger.append(refund)
                result = {"ok": True, "refund": refund}
        self._log("issue_refund", {"order_id": order_id, "amount": amount, "decision_id": decision_id}, result)
        return result

    def escalate_to_human(self, order_id: str = "unknown", summary: str = "") -> dict:
        ticket = {
            "ticket_id": f"ESC-{len(self.escalations) + 1:03d}",
            "order_id": order_id,
            "summary": summary,
        }
        self.escalations.append(ticket)
        result = {"ok": True, "ticket": ticket}
        self._log("escalate_to_human", {"order_id": order_id, "summary": summary}, result)
        return result


TOOL_SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Look up one order by id (e.g. VM-1001). Returns item, amount, status, delivery date and flags.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string", "description": "Order id like VM-1001"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_policy",
            "description": (
                "Evaluate the refund policy for an order. Returns eligible (bool), clause (policy rule id), "
                "reason, max_refund, requires_approval and requires_escalation. ALWAYS call this before "
                "discussing any refund."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "reason": {"type": "string", "description": "The customer's stated reason, e.g. 'damaged on arrival'"},
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "issue_refund",
            "description": (
                "Issue a refund. Requires decision_id from check_policy; amount must not exceed its max_refund. "
                "Refunds above $300 go to a manager approval queue instead of being paid out."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "amount": {"type": "number"},
                    "decision_id": {"type": "string"},
                },
                "required": ["order_id", "amount", "decision_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_to_human",
            "description": "Hand the case to a human specialist with a short summary of the context.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": ["summary"],
            },
        },
    },
]
