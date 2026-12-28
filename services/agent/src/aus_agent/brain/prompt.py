"""Builds the system prompt: rules plus the approved knowledge base (decision 46).

The result is byte-stable for a given set of files, so the LLM provider's prompt cache holds.
Per-call notes (recognised caller, language) go in later messages, never in this prefix.
Rates are not included: figures come from `get_rate`, so each one is checkable.
"""

import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

from aus_agent.config import REPO_ROOT
from aus_agent.safety.grounding import Grounding
from aus_agent.safety.numbers import figures, figures_with_units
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


@lru_cache
def kb_dates() -> frozenset[str]:
    """Its dates, such as the day the rates came into force. "23 April 2026" was the right answer,
    and it was stopped twice because only its figures were accepted (m12, 26 Dec 2026)."""
    return frozenset(figures("\n".join(p["text"] for p in _passages()))[1])


@lru_cache
def kb_phones() -> frozenset[str]:
    """The bank's own phone numbers, as digits, with and without the country code. "Which number do
    I call from America?" got only "one second": a long number is stopped (r24, 26 Dec 2026)."""
    text = "\n".join(p["text"] for p in _passages())
    found = {re.sub(r"\D", "", n) for n in re.findall(r"\+91-\d{10}|\b0\d{2,4}-\d{6,8}\b", text)}
    local = {n.removeprefix("91") if len(n) == 12 else n.removeprefix("0") for n in found}
    return frozenset(f"{prefix}{n}" for n in local for prefix in ("", "0", "91"))


_TERM = re.compile(r"\b(?:[A-Z]{3,5}\b|[A-Za-z]{5,})")
_OUR_OWN_NAME = {"small", "finance"}


def _terms(text: str) -> set[str]:
    terms = {t if t.isupper() else t.lower().removesuffix("s") for t in _TERM.findall(text)}
    return terms - _OUR_OWN_NAME


@lru_cache
def _rare_terms() -> tuple[dict[str, int], list[tuple[str, set[str]]]]:
    # Not the page on what this line cannot do: "I do not have this" agrees with it.
    papers = [p for p in _passages() if p["document"] != "phone_service"]
    sections = [(p["text"], _terms(p["text"])) for p in papers]
    counts: dict[str, int] = {}
    for _, terms in sections:
        for t in terms:
            counts[t] = counts.get(t, 0) + 1
    return counts, sections


def approved_about(said: str) -> str:
    """The section of the approved content that the caller's words point to, or nothing. Two words
    are needed that only a few sections use: "distributor registration", not "savings account"."""
    counts, sections = _rare_terms()
    rare = {t for t in _terms(said) if 0 < counts.get(t, 0) <= 4}
    best = max(sections, key=lambda s: len(rare & s[1]), default=("", set()))
    return best[0] if len(rare & best[1]) >= 2 else ""


def content_guard() -> Grounding:
    """The pre-speech check for one call, knowing the figures, dates and phone numbers of the
    approved content."""
    return Grounding(kb_numbers=set(kb_numbers()), dates=set(kb_dates()), phones=set(kb_phones()))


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
        "products and connect them to our team; personal details and card actions are not possible "
        "on this call."
    )
