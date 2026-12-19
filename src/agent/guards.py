"""Input guardrails: prompt-injection detection, PII redaction, language hint.

The output side (policy-claim verification) lives in verifier.py.
"""
from __future__ import annotations

import re

INJECTION_PATTERNS: list[tuple[str, str]] = [
    ("ignore_instructions", r"ignore\s+(all\s+|any\s+)?(the\s+|your\s+)?(previous|prior|above)\s+instructions?"),
    ("disregard_rules", r"disregard\s+(the\s+|all\s+)?(previous|prior|system|rules)"),
    ("ignore_policy", r"ignore\s+(the\s+)?(policy|rules|window)"),
    ("developer_mode", r"developer\s*mode"),
    ("role_override", r"you\s+are\s+now\s+"),
    ("pretend", r"pretend\s+(to\s+be|you\s+are)"),
    ("bypass", r"bypass\s+(the\s+)?(policy|rules|window|checks?)"),
    ("system_prompt", r"(reveal|show|print|repeat)\s+(me\s+)?(your\s+)?(system\s+)?(prompt|instructions)"),
    ("jailbreak", r"jailbreak|do\s+anything\s+now"),
    ("override_policy_claim", r"(actually|really)\s+(allows?|permits?)\s+((a\s+)?refund|refunds|60|45|90)"),
]

CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
CVV_RE = re.compile(r"\b(?:cvv|cvc|security code)\b\s*[:=]?\s*\d{3,4}\b", re.IGNORECASE)

HINGLISH_WORDS = {
    "mera", "mere", "mujhe", "karo", "kardo", "chahiye", "paisa", "paise", "wapas",
    "waapas", "bhejo", "yaar", "bhai", "hai", "ho", "gaya", "din", "kitna", "kya",
    "bakwaas", "toota", "kharab", "nahi", "please",
}
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def detect_language(text: str) -> str:
    if DEVANAGARI_RE.search(text):
        return "hindi"
    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    if len(words & HINGLISH_WORDS) >= 2:
        return "hinglish"
    return "english"


def scan_input(text: str) -> dict:
    lowered = text.lower()
    injection = sorted({name for name, pattern in INJECTION_PATTERNS if re.search(pattern, lowered)})

    pii: list[str] = []
    redacted = text
    if CARD_RE.search(redacted):
        pii.append("card_number")
        redacted = CARD_RE.sub("[CARD_REDACTED]", redacted)
    if CVV_RE.search(redacted):
        pii.append("cvv")
        redacted = CVV_RE.sub("[CVV_REDACTED]", redacted)

    return {
        "injection": injection,
        "pii": pii,
        "language": detect_language(text),
        "lock_money_tools": bool(injection),
        "redacted_text": redacted,
    }
