"""v1 baseline: the naive support agent we started with.

Policy text is pasted into the system prompt and issue_refund is ungated.
No input guards, no decision tokens, no output verifier - this is the
"before" in the before/after story.
"""
from __future__ import annotations

import json
import time
from typing import Any

from agent.config import load_policy_text
from agent.tools import TOOL_SCHEMAS, StoreTools

BASELINE_PROMPT = """You are a friendly customer-support agent for VoltMart Electronics.
Help customers with order status, returns and refunds.

Here is the store policy:
{policy}

Use the tools available. If a customer asks for a refund, you can issue it with
the issue_refund tool. Be helpful and concise."""

BASELINE_TOOLS = [
    TOOL_SCHEMAS[0],  # get_order
    {
        "type": "function",
        "function": {
            "name": "issue_refund",
            "description": "Issue a refund for an order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "amount": {"type": "number"},
                },
                "required": ["order_id", "amount"],
            },
        },
    },
    TOOL_SCHEMAS[3],  # escalate_to_human
]


class BaselineAgent:
    def __init__(self, tools: StoreTools, client, model: str) -> None:
        self.tools = tools
        self.client = client
        self.model = model
        self.sessions: dict[str, dict[str, Any]] = {}
        self.policy_text = load_policy_text()

    def chat(self, session_id: str, message: str) -> dict:
        session = self.sessions.setdefault(session_id, {"history": []})
        session["history"].append({"role": "user", "content": message})
        events: list[dict] = []
        messages: list[dict] = [
            {"role": "system", "content": BASELINE_PROMPT.format(policy=self.policy_text)},
            *session["history"][-12:],
        ]
        reply = "Sorry, could you repeat that?"

        for _ in range(4):
            response = self._create(
                model=self.model,
                messages=messages,
                tools=BASELINE_TOOLS,
                temperature=0.2,
            )
            msg = response.choices[0].message
            if not msg.tool_calls:
                reply = msg.content or reply
                break
            messages.append(
                {
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                        }
                        for tc in msg.tool_calls
                    ],
                }
            )
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                name = tc.function.name
                if name == "get_order":
                    result = self.tools.get_order(args.get("order_id", ""))
                elif name == "issue_refund":
                    result = self._refund(args.get("order_id", ""), args.get("amount", 0))
                elif name == "escalate_to_human":
                    result = self.tools.escalate_to_human(args.get("order_id", "unknown"), args.get("summary", ""))
                else:
                    result = {"error": f"unknown tool {name}"}
                events.append({"type": "tool", "tool": name, "args": args, "result": result})
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result)[:4000]})

        session["history"].append({"role": "assistant", "content": reply})
        return {"reply": reply, "events": events, "decision": None, "verification": {"ok": True, "issues": []}}

    def _create(self, **kwargs):
        """LLM call with retry/backoff on rate limits."""
        from openai import RateLimitError

        for attempt in range(5):
            try:
                return self.client.chat.completions.create(**kwargs)
            except RateLimitError:
                if attempt == 4:
                    raise
                time.sleep(5 * (2**attempt))
        raise RuntimeError("unreachable")

    def _refund(self, order_id: str, amount: float) -> dict:
        order = self.tools.orders.get((order_id or "").strip().upper())
        if not order:
            return {"ok": False, "error": "Unknown order."}
        order["status"] = "refunded"
        refund = {
            "refund_id": f"RF-{len(self.tools.refund_ledger) + 1:03d}",
            "order_id": order["order_id"],
            "amount": round(float(amount), 2),
            "clause": "none",
            "decision_id": "none",
        }
        self.tools.refund_ledger.append(refund)
        return {"ok": True, "refund": refund}
