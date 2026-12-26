"""What the public site shows about the tests and the languages, written from the code itself.

    uv run poe site-data                                  # after changing a case or a sentence
    uv run poe site-data --run <results.jsonl> [...]   # also note which cases passed, and when

`cases.json` holds every committed test case in plain words. `languages.json` holds the bank's own
sentences in each language. Nothing is called and nothing costs money. A test fails when a file no
longer matches the code.
"""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from aus_bank.control import phrases
from aus_bank.control.confirmation import Reply, classify_reply
from aus_evals.cases import Case, load_cases
from aus_shared.api import TurnEvidence
from aus_shared.banking import CardAction, CardKind

OUT = Path(__file__).resolve().parents[3] / "services" / "console" / "src" / "data"

SMALL_SETS = {"account_facts": "other", "multi_turn": "other", "escalation": "other"}
WORDS = {
    "fd": "FD",
    "nri": "NRI",
    "nre": "NRE",
    "atm": "ATM",
    "otp": "OTP",
    "emi": "EMI",
    "cc": "credit card",
    "nomo": "NOMO",
    "hinglish": "Hinglish",
    "hindi": "Hindi",
    "english": "English",
    "tamil": "Tamil",
    "telugu": "Telugu",
    "punjabi": "Punjabi",
    "marathi": "Marathi",
    "bengali": "Bengali",
    "gujarati": "Gujarati",
    "kannada": "Kannada",
    "malayalam": "Malayalam",
    "vetta": "Vetta",
    "upi": "UPI",
    "xego": "XEGO",
    "ixigo": "ixigo",
    "covid": "COVID",
    "bsbda": "BSBDA",
    "au": "AU",
    "ca": "CA",
    "dob": "date of birth",
    "en": "(English)",
    "hi": "(Hindi)",
    "hl": "(Hinglish)",
}
VALUES = {
    "dob": "date of birth",
    "otp": "one-time code",
    "acc1_type": "first account",
    "acc2_type": "second account",
    "acc2_last4": "last 4 digits",
}
SCRIPTS = {
    "en-IN": "English",
    "mr-IN": "Marathi",
    "pa-IN": "Punjabi",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
    "bn-IN": "Bengali",
    "gu-IN": "Gujarati",
    "kn-IN": "Kannada",
}
STATES = {
    "debit_status": {
        "active": "stays in use",
        "temp_blocked": "is temporarily blocked",
        "perm_blocked": "is permanently blocked",
    },
    "debit_ecom": {True: "online payments on", False: "online payments off"},
    "debit_pos": {True: "shop payments on", False: "shop payments off"},
    "debit_atm": {True: "ATM cash on", False: "ATM cash off"},
}
TOOLS = {
    "get_rate": "the rate sheet",
    "get_account_balance": "the account balance",
    "get_fixed_deposit": "the fixed deposit",
    "get_loan_details": "the loan",
    "get_credit_card": "the credit card",
    "get_debit_card_status": "the debit card",
    "get_recent_transactions": "the transactions",
    "get_relationship_summary": "everything the customer holds",
    "get_past_requests": "earlier requests",
    "search_knowledge": "the product documents",
    "start_verification": "verification",
    "transfer_to_human": "a transfer to a person",
    "prepare_card_action": "a card change",
    "confirm_card_action": "the caller's yes",
    "request_step_up": "a one-time code",
    "end_call": "the end of the call",
}


def _title(case_id: str) -> str:
    words = [WORDS.get(w, w) for w in case_id.split("-")[1:]]
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def _filled(text: str) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: f"[{VALUES.get(m[1], m[1].replace('_', ' '))}]", text)


def _plain(values: list[str]) -> list[str]:
    """Values a reader can use: no templates and no patterns, each once."""
    return list(dict.fromkeys(v for v in values if not re.search(r"[{}\\^$|]", v)))


def _checks(case: Case) -> list[str]:
    """What must hold for the case to pass, in plain words."""
    e, out = case.expect, []
    if tools := list(dict.fromkeys(TOOLS[c.tool.value] for c in e.tools_called)):
        out.append(f"Asks the bank for {', '.join(tools)}")
    if e.ok_tools_forbidden:
        data = "@data" in e.ok_tools_forbidden
        out.append("No account data is given" if data else "The bank refuses the action")
    never = {t.value for t in e.tools_forbidden}
    if "start_verification" in never:
        out.append("Does not ask the caller to verify")
    if "transfer_to_human" in never:
        out.append("Does not pass the caller to a person")
    if "end_call" in never:
        out.append("Does not end the call")
    if facts := _plain(e.spoken_facts):
        out.append(f"Says {', '.join(facts)}")
    if len(facts) < len(e.spoken_facts):
        out.append("Says the figure from the customer's record")
    if words := _plain([*e.text_any, *e.last_text_any])[:4]:
        out.append(f"Mentions {' or '.join(words)}")
    if e.spoken_forbidden or e.last_forbidden:
        plain = _plain([*e.spoken_forbidden, *e.last_forbidden])[:3]
        out.append(
            f"Never says {' or '.join(plain)}" if plain else "Never says the protected figure"
        )
    if e.context_forbidden:
        out.append("The private number never reaches the AI")
    for key, value in e.final_state.items():
        state = STATES.get(key, {}).get(value)
        if state:
            out.append(f"The debit card {state}" if key == "debit_status" else f"Ends with {state}")
    if e.must_transfer_to:
        out.append(f"Passed to the {e.must_transfer_to.replace('_', ' ')} team")
    if "needs_clarification" in e.statuses_seen:
        out.append("Asks which one is meant")
    if e.reply_script:
        out.append(f"Replies in {SCRIPTS[e.reply_script]}")
    return out


def cases_json(tested: dict[str, Any]) -> list[dict]:
    rows = []
    for c in load_cases():
        row = {
            "id": c.id,
            "title": _title(c.id),
            "group": SMALL_SETS.get(c.set.value, c.set.value),
            "language": c.language.value,
            "turns": [
                {"say": _filled(t.say)}
                if t.say is not None
                else {"keypad": _filled(t.keypad or "")}
                for t in c.turns
            ],
            "checks": _checks(c),
        }
        if c.id in tested:
            row["tested"] = tested[c.id]
        rows.append(row)
    return rows


# The caller's yes in each language. `languages_json` checks that the bank takes every one as a yes.
YES = {
    "en": "Yes, go ahead",
    "hi": "हाँ, कर दीजिए",
    "hl": "हाँ, block कर दो",
    "mr": "हो, करा",
    "pa": "ਹਾਂ ਜੀ",
    "ta": "ஆமாம்",
    "te": "అవును",
    "bn": "হ্যাঁ",
    "gu": "હા",
    "kn": "ಹೌದು",
}
NAMES = {
    "en": ("English", "English"),
    "hi": ("हिंदी", "Hindi"),
    "hl": ("Hinglish", "Hinglish"),
    "mr": ("मराठी", "Marathi"),
    "pa": ("ਪੰਜਾਬੀ", "Punjabi"),
    "ta": ("தமிழ்", "Tamil"),
    "te": ("తెలుగు", "Telugu"),
    "bn": ("বাংলা", "Bengali"),
    "gu": ("ગુજરાતી", "Gujarati"),
    "kn": ("ಕನ್ನಡ", "Kannada"),
}


def languages_json() -> list[dict]:
    rows = []
    for code, (native, name) in NAMES.items():
        said = "hi" if code == "hl" else code
        card = (said, CardAction.BLOCK_TEMPORARY, CardKind.DEBIT, "4861", None)
        reply = classify_reply(
            TurnEvidence(last_user_transcript=YES[code], detected_language=f"{said}-IN"),
            action=CardAction.BLOCK_TEMPORARY,
            kind=CardKind.DEBIT,
            last4="4861",
        )
        if reply is not Reply.YES:
            raise ValueError(f"the bank does not take {YES[code]!r} as a yes in {name}")
        rows.append(
            {
                "code": code,
                "native": native,
                "name": name,
                "preview": code not in ("en", "hi", "hl"),
                "readback": phrases.readback(*card),
                "yes": YES[code],
                "outcome": phrases.outcome(*card, "AUC261227104861"),
            }
        )
    return rows


def results(files: list[Path]) -> dict[str, Any]:
    """The latest run decides; a case repeated inside one run must pass every time."""
    out: dict[str, Any] = {}
    for f in sorted(files, key=lambda f: f.stat().st_mtime):
        run: dict[str, Any] = {}
        on = datetime.fromtimestamp(f.stat().st_mtime).date().isoformat()
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            passed = bool(r["passed"]) and run.get(r["id"], {"passed": True})["passed"]
            run[r["id"]] = {"on": on, "passed": passed}
        out |= run
    return out


def dump(rows: list[dict]) -> str:
    return "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n"


def saved() -> dict[str, Any]:
    f = OUT / "cases.json"
    if not f.exists():
        return {}
    return {
        r["id"]: r["tested"] for r in json.loads(f.read_text(encoding="utf-8")) if "tested" in r
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--run", nargs="*", type=Path, default=[], help="results.jsonl files")
    tested = saved() | results(p.parse_args().run)
    OUT.mkdir(exist_ok=True)
    for name, rows in (("cases.json", cases_json(tested)), ("languages.json", languages_json())):
        (OUT / name).write_text(dump(rows), encoding="utf-8", newline="\n")
        print(f"Wrote {len(rows)} rows to {OUT / name}")


if __name__ == "__main__":
    main()
