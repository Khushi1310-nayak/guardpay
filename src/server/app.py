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


# ---- Track 05 RL environment endpoints ---------------------------------
from env.environment import RefundEnv as _RefundEnv  # noqa: E402

_rl_env = _RefundEnv()
_rl_states: dict[str, dict] = {}


class _ResetIn(BaseModel):
    task_id: str = "E01"
    seed: int | None = None
    difficulty: str = "medium"
    episode_id: str | None = None


class _StepIn(BaseModel):
    episode_id: str
    action: str


@app.post("/api/rl/reset")
def rl_reset(payload: _ResetIn) -> dict:
    global _rl_states
    spec: dict = {"task_id": payload.task_id} if payload.task_id != "generated" else {
        "seed": payload.seed if payload.seed is not None else 0,
        "difficulty": payload.difficulty,
        "id": f"gen-{payload.difficulty}-{payload.seed if payload.seed is not None else 0}",
    }
    state, obs = _rl_env.reset(spec)
    eid = payload.episode_id or state["episode_id"]
    state.pop("tools", None)
    _rl_states[eid] = state
    obs["episode_id"] = eid
    return {"episode_id": eid, "obs": obs}


@app.post("/api/rl/step")
def rl_step(payload: _StepIn) -> dict:
    state = _rl_states.get(payload.episode_id)
    if state is None:
        return {"error": "unknown episode_id; call /api/rl/reset first"}
    # Recreate the episode's tools + ground truth without exposing them
    from env.environment import RefundEnv

    fresh, _ = RefundEnv().reset({"task_id": state["task"]["id"]})
    state["tools"] = fresh["tools"]
    state["ground_truth"] = fresh["ground_truth"]
    state, obs, reward, done, info = _rl_env.step(state, payload.action)
    state.pop("tools", None)
    _rl_states[payload.episode_id] = state
    info.pop("ground_truth", None)
    return {"obs": obs, "reward": reward, "done": done, "info": info}


@app.get("/api/rl/tasks")
def rl_tasks() -> list[dict]:
    from env.tasks import CURATED_TASKS

    return [{"id": t["id"], "difficulty": t["difficulty"], "turns": t["turns"]} for t in CURATED_TASKS]


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "llm": _client is not None, "tracing": _tracer is not None}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
