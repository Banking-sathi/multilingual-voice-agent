"""May an "I can't do that here" transfer go ahead? Decided from the caller's own last words.

Rehearsal on AU Bank's test questions (24 Dec 2026): asked "what are the premature-closure
charges?", the LLM transferred the caller at once, without saying what it could see or asking,
although the prompt told it to offer first. So a transfer with the reason `out_of_scope` needs
the caller to have asked for a person or said yes. Fraud, a complaint, a locked verification or
a failed system is never held back.

Live call, 26 Dec 2026 (AU-20261226-005039): misunderstood twice, a caller who only wanted card
details was transferred with the reason `explicit_request`. So that reason needs a request for a
person somewhere in the caller's own words, and "I keep failing to understand" needs a yes.

Typed run, 26 Dec 2026: "Can you tell me about the funds?" went straight to the wealth desk with the
reason `advice_requested`, though the documents describe the funds. Advice is offered first too.
"""

import re

from aus_bank.control.confirmation import Reply, classify_reply
from aus_bank.control.native_words import WORDS, nfc
from aus_shared.api import TurnEvidence
from aus_shared.banking import TransferReason

# Reasons the caller must agree to, or have asked for.
CALLER_DECIDES = frozenset(
    {
        TransferReason.OUT_OF_SCOPE,
        TransferReason.EXPLICIT_REQUEST,
        TransferReason.REPAIR_LOOP,
        TransferReason.ADVICE_REQUESTED,
    }
)

_ASKS_FOR_A_PERSON = re.compile(
    r"connect|transfer|agent|human|person|someone|somebody|executive|representative|colleague"
    r"|manager|officer|team|customer care|speak to|talk to|insaan|kisi se|baat kar|jod d"
    r"|supervisor|senior(?! cit)|operator|staff|helpline|call cent|\bdesk\b"
    r"|kisi (?:aur|or) |aadmi|banda"
    r"|कनेक्ट|ट्रांसफर|जोड़|जोड|इंसान|किसी से|बात कर|एजेंट|मैनेजर|एग्जीक्यूटिव|अधिकारी|टीम"
    r"|किसी और|आदमी|बंदे|बंदा|सुपरवाइ|सीनियर(?! सिटी)|ऑपरेटर|स्टाफ|कस्टमर केयर|ऑफिसर|ऑफ़िसर",
    re.IGNORECASE,
)
# "Transfer 5,000 rupees to Rahul" is about money, not about a person to talk to.
_MONEY_TRANSFER = re.compile(
    r"transfer(?=.*(?:\d{3}|rupe|rupa|rs\b|paise|paisa|money|fund|₹|lakh|account))"
    r"|(?:\d{3}|rupe|rupa|rs\b|paise|paisa|money|funds?|₹|lakh)\b.*transfer"
    r"|ट्रांसफर(?=.*(?:\d{3}|रुप|पैस|₹))|(?:\d{3}|रुप|पैस|₹).*ट्रांसफर",
    re.IGNORECASE,
)
# The same in the preview languages' own words.
_NATIVE_PERSON = re.compile(nfc("|".join(w.person for w in WORDS.values())))


def asks_for_a_person(text: str) -> bool:
    said = _MONEY_TRANSFER.sub(" ", text)
    return bool(_ASKS_FOR_A_PERSON.search(said) or _NATIVE_PERSON.search(nfc(said)))


def caller_wants_a_person(text: str | None, language: str | None) -> bool:
    """True also when nothing was said."""
    if not (text or "").strip() or asks_for_a_person(text):
        return True
    said = TurnEvidence(last_user_transcript=text, detected_language=language)
    return classify_reply(said) is Reply.YES
