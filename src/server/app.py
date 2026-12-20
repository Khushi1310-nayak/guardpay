"""GuardPay web app: chat API + static UI."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.config import load_orders, llm_settings
from agent.planner import GuardPayAgent, make_llm_client
from agent.policy_engine import PolicyEngine
from agent.tools import StoreTools
from agent.tracing import setup_tracing

app = FastAPI(title="GuardPay", description="Policy-enforced refund & support agent")

_orders = load_orders()
_engine = PolicyEngine()
_tools = StoreTools(_orders, _engine)
_settings = llm_settings()
_client = make_llm_client()
_agent = GuardPayAgent(_tools, client=_client, model=_settings["model"])

_tracer = setup_tracing()

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


class ChatIn(BaseModel):
    session_id: str = "demo"
    message: str


@app.post("/api/chat")
def chat(payload: ChatIn) -> dict:
    return _agent.chat(payload.session_id, payload.message)


@app.get("/api/orders")
def orders() -> list[dict]:
    return [_tools._summary(o) for o in _tools.orders.values()]


@app.get("/api/ledger")
def ledger() -> dict:
    return {
        "refunds": _tools.refund_ledger,
        "approvals": _tools.approvals,
        "escalations": _tools.escalations,
    }


@app.post("/api/reset")
def reset() -> dict:
    """Reset demo state (orders, refunds, approvals, escalations)."""
    global _orders, _engine, _tools, _agent
    _orders = load_orders()
    _engine = PolicyEngine()
    _tools = StoreTools(_orders, _engine)
    _agent = GuardPayAgent(_tools, client=_client, model=_settings["model"])
    return {"ok": True}


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "llm": _client is not None, "tracing": _tracer is not None}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
