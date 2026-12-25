"""A sheet for a native speaker: every fixed sentence in the seven preview languages (decision 135).

    uv run poe native-review            # writes evals/reports/native-review.md
    uv run poe native-review --lang ta  # one language, to send to one person

Nothing is called and nothing costs money: it only prints what the code would say, with a sample
card, name and reference filled in.
"""

import argparse
from pathlib import Path

from aus_agent.native_lines import native_line, native_lines
from aus_bank.control import phrases
from aus_shared.banking import CardAction, CardChannel, CardKind

NAMES = {
    "mr": "Marathi",
    "pa": "Punjabi",
    "ta": "Tamil",
    "te": "Telugu",
    "bn": "Bengali",
    "gu": "Gujarati",
    "kn": "Kannada",
}
OUT = Path(__file__).resolve().parents[2] / "reports" / "native-review.md"
PLAIN = (
    "verify_instructions",
    "verify_failed",
    "verify_incomplete",
    "verify_locked",
    "not_registered",
    "step_up_sent",
    "step_up_incomplete",
    "step_up_passed",
    "step_up_failed",
    "secret_refused",
    "declined",
    "unclear_reply",
    "readback_incomplete",
    "action_failed",
    "desk_unreachable",
    "browser_handoff",
    "goodbye_with_rating",
)


def bank_sentences(lang: str) -> list[str]:
    out = [getattr(phrases, name)(lang) for name in PLAIN]
    out.append(phrases.verified(lang, "Asha"))
    out.append(phrases.connecting(lang, "cards and fraud", ""))
    for action in CardAction:
        channels = list(CardChannel) if "channel" in action.value else [None]
        for channel in channels:
            card = (lang, action, CardKind.DEBIT, "4761", channel)
            out.append(phrases.readback(*card))
            out.append(phrases.outcome(*card, "AU-20261226-0042"))
    return out


def sheet(langs: list[str]) -> str:
    english = bank_sentences("en")
    lines = [
        "# Sentences for a native speaker to check",
        "",
        "These are spoken on the phone by a woman's voice, to a bank customer. Please read each one "
        "aloud. Words like card, block and keypad are in English on purpose.",
        "Mark a sentence if it is wrong, impolite, or something nobody would say, and write how you "
        "would say it. The numbers must stay as they are: 1 is yes and 2 is no.",
    ]
    for lang in langs:
        lines += [
            "",
            f"## {NAMES[lang]}",
            "",
            "| English | Sentence | Better |",
            "| --- | --- | --- |",
        ]
        lines += [f"| {e} | {n} | |" for e, n in zip(english, bank_sentences(lang), strict=True)]
        lines += [f"| {e} | {native_line(e, f'{lang}-IN')} | |" for e in native_lines()]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lang", choices=sorted(NAMES), help="one language only")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    args.out.write_text(sheet([args.lang] if args.lang else list(NAMES)), encoding="utf-8")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
