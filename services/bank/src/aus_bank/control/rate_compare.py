"""Comparisons over the rate sheet: "which card has no annual fee?", "which FD pays the most?".

Every topic in the bank's documents was asked once on 26 Dec 2026, and a caller who wanted to
compare was asked "which card?". The caller's own words decide, as in rate_answers.py; the list
comes back in order, so the LLM neither searches it nor works anything out.
"""

import re
from decimal import Decimal
from typing import Any

from aus_bank.knowledge.store import NOT_RETAIL_CARDS, RateRow, tenure_label

_COMPARES = re.compile(
    r"\b(?:which|low(?:est|er)|cheap(?:est|er)?|high(?:est|er)|least|most|best|compare|free|without"
    r"|zero|kis|sabse|bina|muft|sast[aei]|kaun\s?s[aei])\b|\bno (?:\w+ )?fees?\b"
    r"|कौन\s?-?\s?स[ाीे]|किस|किन|सबसे|बिना|फ्री|मुफ़्त|मुफ्त|सस्त[ाीे]|महंग[ाीे]"
    # "I read that FDs pay up to 7.90%": a claim is checked against the best rate (u1).
    r"|\d\s*(?:%|per ?cent\b|प्रतिशत|परसेंट|फीसदी|फ़ीसदी)|\bup to\b|\bmax(?:imum)?\b|अधिकतम",
    re.I,
)
MOST_NAMES, MOST_FIGURES = 5, 4  # more than this was read out all the same (i17, 26 Dec 2026)
# Notes that say nothing a caller who compares needs.
_PLAIN = re.compile(r"^(?:Lifetime free(?:\. Listed as.*)?|No annual fee|Written .*|No m.*)$")
LOWEST = (
    "The caller is comparing. Answer from this list, lowest first: one or two short sentences "
    "that name what is at the top with its figure (three or four names at most), then what comes "
    "next. Do not ask which one."
)
HIGHEST = (
    "The caller is comparing. The best rate is first: say its tenure and rate, and the senior "
    "citizen rate when it is given. Do not ask which tenure."
)


def compares(heard: str | None, asked: str) -> bool:
    """ "Which card", "the lowest", "free": the answer is the list, not one row of it."""
    return bool(_COMPARES.search(f"{heard or ''} {asked}"))


def _a_year(r: RateRow) -> Decimal:
    return r.value_min * 12 if r.unit.endswith("per month") else r.value_min


def _name(r: RateRow) -> str:
    if r.category != "loan_interest":
        return r.variant
    return r.product if r.variant == "all" else f"{r.product}, {r.variant.lower()}"


def lowest_first(rows: list[RateRow]) -> list[dict[str, Any]]:
    """The names that share a figure together. Without the company cards, and no longer than what
    can be said on a call."""
    groups: dict[tuple[str, str, str], list[str]] = {}
    rows = [r for r in rows if r.variant not in NOT_RETAIL_CARDS] or rows
    notes = {
        r.id: "" if _PLAIN.match(r.note) or r.category == "loan_interest" else r.note for r in rows
    }
    # Free, and free on a condition (LIT: a fee for each feature): the plain one first.
    for r in sorted(rows, key=lambda r: (_a_year(r), bool(notes[r.id]))):
        groups.setdefault((*r.shown, notes[r.id]), []).append(_name(r))
    out = []
    for (value, unit, note), names in list(groups.items())[:MOST_FIGURES]:
        line: dict[str, Any] = {"value": value, "names": names[:MOST_NAMES]}
        extra = {"unit": unit, "and_more": max(0, len(names) - MOST_NAMES), "note": note}
        out.append(line | {k: v for k, v in extra.items() if v})
    return out


def highest_first(rows: list[RateRow], limit: int = 5) -> list[dict[str, Any]]:
    """Deposit rates, the best tenure first, with the senior citizen rate beside it."""
    senior = {
        (r.tenure_min_days, r.amount_min): r.value_min
        for r in rows
        if r.variant == "senior_citizen"
    }
    main = [r for r in rows if r.variant != "senior_citizen"] or rows
    best = sorted(main, key=lambda r: -r.value_min)[:limit]
    return [
        {"tenure": tenure_label(r), "type": r.variant, "value": r.shown[0], "unit": r.shown[1]}
        | (
            {"senior_citizen": f"{senior[key]}%"}
            if main is not rows and (key := (r.tenure_min_days, r.amount_min)) in senior
            else {}
        )
        for r in best
    ]
