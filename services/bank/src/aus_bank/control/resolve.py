"""Turn what the caller said ("Royale wala", "ending 4821", "credit card") into one of their
own products, or a list of options to ask about. Never guesses between several."""

import re
from dataclasses import dataclass, field
from typing import Any

KIND_WORDS = {
    "debit": ("debit", "डेबिट", "atm card"),
    "credit": ("credit", "क्रेडिट"),
    "savings": ("savings", "saving", "bachat", "बचत", "khata", "खाता", "account"),
    "fd": ("fd", "fixed", "deposit", "एफडी", "सावधि", "jama"),
    "loan": ("loan", "emi", "लोन", "कर्ज", "karz", "ऋण"),
}


@dataclass
class Candidate:
    kind: str  # savings | debit | credit | fd | loan
    key: str  # account number or card id; never leaves the control layer
    last4: str
    label: str  # account or card type, e.g. 'Royale', 'RuPay Platinum'
    row: dict[str, Any] = field(default_factory=dict)

    def option(self) -> str:
        credit = f"Credit card ({self.label})" if self.label else "Credit card"
        noun = {"savings": f"{self.label} savings account", "debit": f"Debit card ({self.label})",
                "credit": credit, "fd": "Fixed deposit", "loan": self.label}[self.kind]  # fmt: skip
        if self.kind in ("fd", "loan") and not self.key.isdigit():
            return noun  # an internal key, not a number the customer knows (provided data)
        return f"{noun} ending {' '.join(self.last4)}"


def _norm(text: str) -> str:
    """Lower case, and "Zenith+" as "zenith plus": callers and speech recognition say "plus"."""
    return re.sub(r"\s+", " ", text.lower().replace("+", " plus ")).strip()


_CARD = r"(debit|credit|डेबिट|क्रेडिट)"
_NOT_THIS = re.compile(
    rf"\b(?:not|except|other than|instead of)\s+(?:the |my |mera |meri )?{_CARD}"
    rf"|{_CARD}(?:\s*(?:card|कार्ड|wala|wali|वाला))*\s+(?:nahi|nahin|नहीं|नही|is fine|is ok|theek hai"
    r"|ठीक है)"
)


def _turned_down(h: str) -> tuple[set[str], str]:
    """Card kinds the caller ruled out ("not the debit card"), and the rest of the words."""
    ruled_out = {
        kind
        for m in _NOT_THIS.finditer(h)
        for kind in ("debit", "credit")
        if (m.group(1) or m.group(2)) in KIND_WORDS[kind]
    }
    return ruled_out, _NOT_THIS.sub(" ", h)


def resolve(candidates: list[Candidate], hint: str | None) -> list[Candidate]:
    """Return the matching candidates.

    - no hint: everything (one -> use it; several -> ask)
    - digits: match the last 4; a 4-digit hint that matches nothing returns []
    - words: match a product type ('royale', 'ixigo') or a kind ('credit', 'debit')
    - a hint that matches nothing in words is treated as no hint
    """
    if not hint or not candidates:
        return candidates
    ruled_out, h = _turned_down(_norm(hint))
    if ruled_out:
        cards = [c for c in candidates if c.kind in ("debit", "credit")]
        candidates = [c for c in cards or candidates if c.kind not in ruled_out]
    digits = "".join(re.findall(r"\d", h))
    if len(digits) >= 4:
        return [c for c in candidates if c.last4 == digits[-4:]]

    by_label = [
        c for c in candidates if c.label and (_norm(c.label) in h or _label_word_in(c.label, h))
    ]
    if by_label:
        return by_label
    kinds = {k for k, words in KIND_WORDS.items() if any(w in h for w in words)}
    by_kind = [c for c in candidates if c.kind in kinds]
    return by_kind or candidates


ORDINALS = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2}


def by_position(candidates: list[Candidate], hint: str | None) -> list[Candidate]:
    """ "My second savings account": the accounts are listed in the bank's own order. English
    ordinals only: "doosra" also means "the other one", so there the caller is asked."""
    words = set(_norm(hint or "").split())
    places = {i for w, i in ORDINALS.items() if w in words}
    if len(places) != 1 or (i := places.pop()) >= len(candidates):
        return []
    return [candidates[i]]


def card_kind_said(transcript: str | None) -> str | None:
    """'debit' or 'credit' when the caller's own last words name exactly one of them. Fills in
    a hint the LLM left out, so a caller who said "my debit card" is not asked which card."""
    _, h = _turned_down(_norm(transcript or ""))
    said = [k for k in ("debit", "credit") if any(w in h for w in KIND_WORDS[k])]
    return said[0] if len(said) == 1 else None


def _label_word_in(label: str, hint: str) -> bool:
    """'Royale Debit Card' matches a hint containing 'royale'; generic words do not count."""
    generic = {"card", "debit", "credit", "loan", "classic", "platinum", "gold", "plus"}
    words = [w for w in re.findall(r"[a-z0-9]+", _norm(label)) if w not in generic]
    return any(re.search(rf"\b{re.escape(w)}\b", hint) for w in words)
