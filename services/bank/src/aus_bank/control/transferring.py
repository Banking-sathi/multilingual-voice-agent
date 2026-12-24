"""May an "I can't do that here" transfer go ahead? Decided from the caller's own last words.

Rehearsal on AU Bank's test questions (24 Dec 2026): asked "what are the premature-closure
charges?", the LLM transferred the caller at once, without saying what it could see or asking,
although the prompt told it to offer first. So a transfer with the reason `out_of_scope` needs
the caller to have asked for a person or said yes. A plain request for a person, fraud, a
complaint, a locked verification or a failed system is never held back.
"""

import re

from aus_bank.control.confirmation import Reply, classify_text

_ASKS_FOR_A_PERSON = re.compile(
    r"connect|transfer|agent|human|person|someone|somebody|executive|representative|colleague"
    r"|manager|officer|team|customer care|speak to|talk to|insaan|kisi se|baat kar|jod d"
    r"|कनेक्ट|ट्रांसफर|जोड़|जोड|इंसान|किसी से|बात कर|एजेंट|मैनेजर|एग्जीक्यूटिव|अधिकारी|टीम",
    re.IGNORECASE,
)
_CORE_LANGUAGES = ("en", "hi")


def caller_wants_a_person(text: str | None, language: str | None) -> bool:
    """True also when we cannot tell: nothing was said, or the call is in a preview language."""
    if not (text or "").strip():
        return True
    if language and not language.lower().startswith(_CORE_LANGUAGES):
        return True
    return bool(_ASKS_FOR_A_PERSON.search(text)) or classify_text(text) is Reply.YES
