"""Builds the system prompt: rules plus the approved knowledge base (decision 46).

The result is byte-stable for a given set of files, so the LLM provider's prompt cache holds.
Per-call notes (recognised caller, language) go in later messages, never in this prefix.
Rates are not included: figures come from `get_rate`, so each one is checkable.
"""

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from aus_agent.config import REPO_ROOT
from aus_agent.safety.numbers import figures_with_units
from aus_shared.formatting import today_in_india

PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "system.md"
PASSAGES_PATH = REPO_ROOT / "kb" / "built" / "passages.jsonl"
PROMPT_DOCUMENTS = ("casa_td", "assets", "mf_insurance_3in1", "phone_service")


def _passages() -> list[dict]:
    with PASSAGES_PATH.open(encoding="utf-8") as f:
        return [
            p
            for line in f
            if line.strip()
            if (p := json.loads(line))["document"] in PROMPT_DOCUMENTS
        ]


@lru_cache
def system_prompt() -> str:
    rules = PROMPT_PATH.read_text(encoding="utf-8").strip()
    blocks = [f"[{p['passage_id']}]\n{p['text']}" for p in _passages()]
    return (
        f"{rules}\n\n# APPROVED CONTENT\nCondensed from the knowledge base AU Small Finance "
        "Bank provided for this demo, plus the team's note on what this line can do; the bank "
        "and its customers are simulated. "
        "Cite nothing else.\n\n" + "\n\n".join(blocks)
    )


@lru_cache
def kb_numbers() -> frozenset[str]:
    """Every figure that appears in the approved content: the grounding check accepts them."""
    text = "\n".join(p["text"] for p in _passages())
    return frozenset(figures_with_units(text))


def today_note(today: date | None = None) -> str:
    """The LLM had no idea of the date: asked on 24 Dec what falls due in the next seven days,
    it listed an EMI dated 15 Dec and left out a bill due on 25 Dec (organiser test run)."""
    today = today or today_in_india()
    return (
        f"Today is {today.strftime('%A')}, {today.day} {today.strftime('%B')} {today.year}. "
        "A date before today is in the past: say it was due, never that it is coming up. For "
        "what falls due in a period, use the dates the tools return. "
    )


def call_note(recognised: bool, today: date | None = None) -> str:
    if recognised:
        return today_note(today) + (
            "Call context: the caller is calling from a registered mobile number. They are not "
            "verified yet."
        )
    return today_note(today) + (
        "Call context: the caller's number is not registered with the bank. You can help with "
        "products and connect a colleague; personal details and card actions are not possible "
        "on this call."
    )
