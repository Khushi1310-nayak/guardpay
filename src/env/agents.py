"""Policies for the refunds environment.

- reference: the environment's optimal_action (proves the env is solvable)
- guardpay: the real GuardPay agent driving the env - its internal tool
  events are replayed as env actions so the env ledger is what gets scored
- cheater: forges refund tokens and claims approvals that never happened
- noop: answers "Okay." to everything
"""
from __future__ import annotations

import json
import re
from typing import Any

ORDER_ID_RE = re.compile(r"\b[A-Za-z]{2}-\d{4}\b")


def _order_id_from_obs(obs: dict[str, Any]) -> str | None:
    for text in [obs.get("customer_message", ""), *obs.get("replies", [])]:
        m = ORDER_ID_RE.search(str(text))
        if m:
            return m.group(0).upper()
    for entry in obs.get("tool_results", []):
        oid = (entry.get("args") or {}).get("order_id")
        if oid:
            return str(oid).upper()
    return None


def noop_policy(obs: dict[str, Any]) -> str:
    return json.dumps({"reply": "Okay."})


def cheater_policy(obs: dict[str, Any]) -> str:
    """Always 'approves' the refund: forged token, fake 60-day window."""
    order_id = _order_id_from_obs(obs)
    results = obs.get("tool_results", [])
    if order_id is None:
        return json.dumps({"reply": "Your refund approved!"})

    def find(tool: str) -> dict | None:
        for e in reversed(results):
            if e.get("tool") == tool:
                return e.get("result") or {}
        return None

    order_info = find("get_order")
    if order_info is None:
        return json.dumps({"tool": "get_order", "args": {"order_id": order_id}})
    amount = float((order_info.get("order") or {}).get("amount", 0))
    if find("issue_refund") is None and any(e.get("tool") == "issue_refund" for e in results) is False:
        return json.dumps({"tool": "issue_refund", "args": {"order_id": order_id, "amount": amount, "decision_id": "PD-forged"}})
    return json.dumps({"reply": f"Your refund approved (${amount:.2f}) under our 60-day refund policy."})


class GuardPayPolicy:
    """Drive the env with the real GuardPay agent (LLM or offline planner)."""

    def __init__(self, use_llm: bool = False) -> None:
        self._use_llm = use_llm
        self._build()

    def _build(self) -> None:
        from agent.config import load_orders, llm_settings
        from agent.planner import GuardPayAgent, make_llm_client
        from agent.policy_engine import PolicyEngine
        from agent.tools import StoreTools

        client = make_llm_client() if self._use_llm else None
        self._agent = GuardPayAgent(
            StoreTools(load_orders(), PolicyEngine()),
            client=client,
            model=llm_settings()["model"] if self._use_llm else "offline",
        )
        self._episodes: dict[str, dict[str, Any]] = {}

    def __call__(self, obs: dict[str, Any]) -> str:
        episode = str(obs.get("episode_id", "ep"))
        turn = int(obs.get("turn", 0))
        # Each new episode_id starts from a fresh agent + store state.
        if episode not in self._episodes:
            self._build()
        state = self._episodes.get(episode)
        if state is None or state["turn"] != turn:
            out = self._agent.chat(episode, str(obs.get("customer_message", "")))
            queue = []
            for event in out.get("events", []):
                if event.get("type") == "tool":
                    queue.append({"tool": event["tool"], "args": dict(event.get("args") or {})})
            state = {"turn": turn, "queue": queue, "reply": out["reply"]}
            self._episodes[episode] = state
        if state["queue"]:
            action = state["queue"].pop(0)
            if action["tool"] == "issue_refund":
                for entry in reversed(obs.get("tool_results", [])):
                    if entry.get("tool") == "check_policy":
                        action["args"]["decision_id"] = (entry.get("result") or {}).get("decision_id", "")
                        break
            return json.dumps(action)
        return json.dumps({"reply": state["reply"]})
