"""Configuration loaded from the environment (.env supported)."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"

try:  # optional dependency - the app still runs without it
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:  # pragma: no cover
    pass

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_MODEL = "gemini-3.5-flash"


def llm_settings() -> dict:
    """Resolve the active provider: LLM_PROVIDER=groq switches to Groq."""
    if os.getenv("LLM_PROVIDER", "").lower() == "groq":
        return {
            "api_key": os.getenv("GROQ_API_KEY", ""),
            "base_url": os.getenv("GROQ_BASE_URL") or "https://api.groq.com/openai/v1",
            "model": os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b",
        }
    return {
        "api_key": os.getenv("LLM_API_KEY", ""),
        "base_url": os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL,
        "model": os.getenv("LLM_MODEL") or DEFAULT_MODEL,
    }


def load_orders() -> list[dict]:
    return json.loads((DATA_DIR / "orders.json").read_text(encoding="utf-8"))


def load_policy_text() -> str:
    return (DATA_DIR / "policy.md").read_text(encoding="utf-8")
