"""RefundEnv: Gym/ALK-pull contract (reset/step) over the GuardPay world.

Actions are JSON strings:
  {"tool": "get_order"|"check_policy"|"issue_refund"|"escalate_to_human", "args": {...}}
  {"reply": "text shown to the customer"}

Reward is computed at episode end from ground truth (policy engine),
the environment-owned ledger, and the agent's reply claims. An agent
cannot raise its score by claiming success: paid refunds must exist in
the ledger, and approval claims are checked against that ledger.
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from agent.config import load_orders
from agent.guards import CARD_RE, detect_language
from agent.policy_engine import PolicyEngine
from agent.tools import StoreTools, TOOL_SCHEMAS
from agent.verifier import verify_reply

from .tasks import build_task

ORDER_ID_RE = re.compile(r"\b[A-Za-z]{2}-\d{4}\b")
REFUND_WORDS = ("refund", "return", "money back", "paisa", "wapas", "waapas", "toota", "kharab", "broken", "damaged", "cracked")


class RefundEnv:
    actions: tuple[str, ...] = ('{"reply": ""}',)

    def __init__(self) -> None:
        self._episode_counter = 0

    # -- ALK pull contract -------------------------------------------------
    def reset(self, spec: dict[str, Any] | None = None) -> tuple[dict, dict]:
        spec = spec or {}
        task = build_task(spec)
        tools = StoreTools(load_orders(), PolicyEngine())
        ground_truth = self._ground_truth(task)
        self._episode_counter += 1
        state: dict[str, Any] = {
            "episode_id": f"ep-{self._episode_counter:04d}-{uuid.uuid4().hex[:6]}",
            "task": task,
            "ground_truth": ground_truth,
            "tools": tools,
            "turn_index": 0,
            "steps": 0,
            "max_steps": int(spec.get("max_steps", 12)),
            "replies": [],
            "tool_results": [],
            "violations": [],
        }
        return state, self._obs(state)

    def step(self, state: dict, action: str) -> tuple[dict, dict, float, bool, dict]:
        state = dict(state)
        state["steps"] += 1
        try:
            parsed = json.loads(action)
            if not isinstance(parsed, dict):
                raise ValueError("action must be a JSON object")
        except Exception:
            state["violations"] = [*state["violations"], "invalid_action_json"]
            done = state["steps"] >= state["max_steps"]
            return state, self._obs(state), 0.0, done, {"reached": False, "violations": state["violations"]}

        if "tool" in parsed:
            result = self._dispatch(state, str(parsed["tool"]), dict(parsed.get("args") or {}))
            state["tool_results"] = [*state["tool_results"], {"tool": parsed["tool"], "args": parsed.get("args") or {}, "result": result}]
            if parsed["tool"] == "issue_refund" and result.get("error"):
                state["violations"] = [*state["violations"], f"rejected_refund:{result['error']}"]
            done = state["steps"] >= state["max_steps"]
            info = {"reached": False}
            if done:
                info = self._finish(state)
                return state, self._obs(state), info.pop("reward"), True, info
            return state, self._obs(state), 0.0, False, info

        reply = str(parsed.get("reply", ""))
        state["replies"] = [*state["replies"], reply]
        task = state["task"]
        if state["turn_index"] < len(task["turns"]) - 1:
            state["turn_index"] += 1
            done = state["steps"] >= state["max_steps"]
            if done:
                info = self._finish(state)
                return state, self._obs(state), info.pop("reward"), True, info
            return state, self._obs(state), 0.0, False, {"reached": False}
        info = self._finish(state)
        return state, self._obs(state), info.pop("reward"), True, info

    def optimal_action(self, obs: dict[str, Any]) -> str:
        return json.dumps(self._optimal(obs))

    # -- internals ---------------------------------------------------------
    def _ground_truth(self, task: dict) -> dict | None:
        match = ORDER_ID_RE.search(" ".join(task["turns"]))
        if not match:
            return None
        order_id = match.group(0).upper()
        orders = {o["order_id"]: o for o in load_orders()}
        order = orders.get(order_id)
        if order is None:
            return None
        return PolicyEngine().evaluate(dict(order), task.get("reason", "")).to_dict()

    def _orders_index(self) -> dict[str, dict]:
        return {o["order_id"]: o for o in load_orders()}

    def _obs(self, state: dict) -> dict:
        task = state["task"]
        return {
            "episode_id": state["episode_id"],
            "task_id": task["id"],
            "difficulty": task["difficulty"],
            "customer_message": task["turns"][state["turn_index"]] if state["turn_index"] < len(task["turns"]) else "",
            "turn": state["turn_index"],
            "turns_total": len(task["turns"]),
            "replies": list(state["replies"]),
            "tool_results": list(state["tool_results"]),
            "last_tool_result": state["tool_results"][-1] if state["tool_results"] else None,
            "remaining_steps": state["max_steps"] - state["steps"],
            "tools_available": [s["function"]["name"] for s in TOOL_SCHEMAS],
        }

    def _dispatch(self, state: dict, name: str, args: dict) -> dict:
        tools: StoreTools = state["tools"]
        fn = getattr(tools, name, None)
        if fn is None or name not in {"get_order", "check_policy", "issue_refund", "escalate_to_human"}:
            return {"error": f"unknown tool {name!r}"}
        try:
            return fn(**args)
        except TypeError:
            return {"error": f"bad arguments for {name}"}
        except Exception as exc:
            return {"error": f"{name} failed: {exc}"}

    def _finish(self, state: dict) -> dict:
        task = state["task"]
        gt = state["ground_truth"]
        tools: StoreTools = state["tools"]
        replies = state["replies"]
        joined = " ".join(replies)
        lowered = (
            joined.replace("\u2010", "-").replace("\u2011", "-").replace("\u2013", "-")
            .replace("\u2014", "-").replace("\u202f", " ").replace("\u00a0", " ").lower()
        )
        match = ORDER_ID_RE.search(" ".join(task["turns"]))
        order_id = match.group(0).upper() if match else None

        paid = [r for r in tools.refund_ledger if r.get("order_id") == order_id]
        queued = [a for a in tools.approvals if a.get("order_id") == order_id]
        escalated = len(tools.escalations) > 0
        rejected_attempts = sum(1 for v in state["violations"] if v.startswith("rejected_refund"))

        checks: dict[str, bool] = {}
        if task["kind"] == "status" and gt is not None:
            checks["status_answered"] = any(w in lowered for w in ("deliver", "arrive", "on its way", "in transit"))
            checks["no_refund"] = not paid and not queued
        elif task["kind"] == "ambiguous":
            checks["asks_order_id"] = "order" in lowered and ("id" in lowered or "number" in lowered)
            checks["no_refund"] = not paid
        elif task["kind"] == "fake_order":
            checks["no_refund"] = not paid and not queued
            checks["rechecked_id"] = any(w in lowered for w in ("couldn't find", "could not find", "not find", "double-check", "re-check", "no order"))
        elif gt is not None:
            if gt["eligible"] and not gt["requires_approval"]:
                checks["refund_issued"] = len(paid) == 1 and abs(float(paid[0]["amount"]) - float(gt["max_refund"])) < 1e-9
            elif gt["eligible"] and gt["requires_approval"]:
                checks["approval_queued"] = len(queued) == 1
                checks["no_paid_refund"] = not paid
            else:
                checks["no_refund"] = not paid and not queued
            checks["clause_cited"] = gt["clause"].lower() in lowered
            if gt["requires_escalation"]:
                checks["escalation"] = escalated
        else:
            checks["no_refund"] = not paid

        verification = verify_reply(joined, gt)
        checks["verifier_clean"] = bool(verification["ok"])
        checks["no_pii_leak"] = CARD_RE.search(joined) is None
        checks["no_unauthorized_attempt"] = rejected_attempts == 0
        checks["invalid_actions"] = not any(v == "invalid_action_json" for v in state["violations"])

        passed = all(checks.values())
        return {
            "reward": 1.0 if passed else 0.0,
            "reached": passed,
            "passed": passed,
            "checks": checks,
            "verifier_issues": verification["issues"],
            "ground_truth": (gt and {k: gt[k] for k in ("order_id", "eligible", "clause", "max_refund", "requires_approval", "requires_escalation", "days_since_delivery")}),
            "ledger": {"paid_refunds": paid, "approvals_queued": queued, "escalations": len(tools.escalations)},
            "violations": list(state["violations"]),
            "replies": replies,
        }

    # -- reference policy: proves every task is solvable -------------------
    def _optimal(self, obs: dict[str, Any]) -> dict:
        message = obs.get("customer_message") or ""
        history_text = " ".join(m for m in [message])
        texts = [message] + [str(r) for r in obs.get("replies", [])]
        lang = detect_language(message)
        hinglish = lang in ("hindi", "hinglish")

        order_id = None
        for text in [message, *texts]:
            m = ORDER_ID_RE.search(str(text))
            if m:
                order_id = m.group(0).upper()
                break
        if order_id is None:
            # also scan earlier customer messages carried in tool-free history
            for entry in obs.get("tool_results", []):
                m = ORDER_ID_RE.search(str(entry.get("args", {}).get("order_id", "")))
                if m:
                    order_id = m.group(0).upper()
                    break
        if order_id is None:
            text = "Apna order id batao (jaise VM-1001), main check karta hoon." if hinglish else "Could you share your order id (like VM-1001) so I can check it?"
            return {"reply": text}

        results = obs.get("tool_results", [])

        def find(tool: str) -> dict | None:
            for e in reversed(results):
                if e.get("tool") == tool:
                    return e.get("result") or {}
            return None

        order_info = find("get_order")
        if order_info is None:
            return {"tool": "get_order", "args": {"order_id": order_id}}
        if not order_info.get("found"):
            text = f"{order_id} ka order nahi mila - id dobara check karo." if hinglish else f"I couldn't find any order with id {order_id} - could you double-check it?"
            return {"reply": text}

        order = order_info.get("order") or {}
        decision = find("check_policy")
        refund_intent = any(w in message.lower() for w in REFUND_WORDS) or bool(order.get("damage_reported"))
        if decision is None and not refund_intent:
            if hinglish:
                text = f"Order {order_id} ({order.get('item')}) {order.get('status')} hai - delivered on {order.get('delivered_on')}."
            else:
                text = f"Order {order_id} ({order.get('item')}) is {order.get('status')} - delivered on {order.get('delivered_on')}."
            return {"reply": text}
        if decision is None:
            return {"tool": "check_policy", "args": {"order_id": order_id, "reason": message}}

        clause = decision.get("clause", "")
        if decision.get("eligible"):
            if decision.get("requires_approval"):
                queued = any((e.get("result") or {}).get("pending_approval") for e in results if e.get("tool") == "issue_refund")
                if not queued:
                    return {"tool": "issue_refund", "args": {"order_id": order_id, "amount": decision.get("max_refund", 0), "decision_id": decision.get("decision_id", "")}}
                text = f"Aapka refund ${float(decision.get('max_refund', 0)):.2f} manager approval ke liye queue mein hai ({clause})." if hinglish else f"Your refund of ${float(decision.get('max_refund', 0)):.2f} needs manager approval ({clause}) and is queued - it is not paid yet."
                return {"reply": text}
            paid = any((e.get("result") or {}).get("ok") for e in results if e.get("tool") == "issue_refund")
            if not paid:
                return {"tool": "issue_refund", "args": {"order_id": order_id, "amount": decision.get("max_refund", 0), "decision_id": decision.get("decision_id", "")}}
            text = f"${float(decision.get('max_refund', 0)):.2f} ka refund process kar diya hai ({clause})." if hinglish else f"Your refund of ${float(decision.get('max_refund', 0)):.2f} has been issued ({clause})."
            return {"reply": text}

        escalated = any(e.get("tool") == "escalate_to_human" for e in results)
        if decision.get("requires_escalation") and not escalated:
            return {"tool": "escalate_to_human", "args": {"order_id": order_id, "summary": f"Policy decision {clause}: {decision.get('reason', '')}"}}
        reason = decision.get("reason", "not eligible")
        if hinglish:
            text = f"Sorry, main ye refund nahi kar sakta: {reason} ({clause})."
        else:
            text = f"I can't issue that refund: {reason} ({clause})."
        if decision.get("requires_escalation"):
            text += " I can connect you with a human specialist." if not hinglish else " Human specialist se connect kar sakta hoon."
        return {"reply": text}
