"""Speaking slower when the caller asks for it.

Decided in code from the caller's words, so it always happens: before 25 Dec 2026 the LLM said
"I'll speak slowly" and the voice carried on at the same speed.
"""

import re

SLOW, NORMAL = "slow", "normal"

_SPEAK = re.compile(
    r"\b(speak\w*|talk\w*|say\w*|bol\w*|baat|batao|bataiye|bataiyega|voice|slower|slowly)\b"
    r"|बोल|बात|बता|कह|सांग|ਬੋਲ|ਦੱਸ|ਗੱਲ|બોલ|કહ|વાત|বল|কথা|பேச|சொல்|మాట్లాడ|చెప్ప|ಮಾತ|ಹೇಳ",
    re.I,
)
# "Jaldi batao" is about waiting; only the act of speaking counts for faster or too fast.
_VOICE = re.compile(r"\b(speak\w*|talk\w*|bol\w*|voice)\b|बोल", re.I)
_SLOW = re.compile(
    r"\b(slow|slowly|slower|dheere|dhire|dhere|aahista|ahista|aaraam se|aram se|aaram se)\b"
    r"|धीरे|धीमे|आहिस्ता|आराम से|स्लो"
    r"|हळू|सावकाश|ਹੌਲੀ|ધીમે|ધીરે|আস্তে|ধীরে|மெதுவா|నెమ్మది|మెల్లగా|ನಿಧಾನ|ಮೆಲ್ಲಗೆ",
    re.I,
)
_SLOW_DOWN = re.compile(r"\bslow(?:er)? down\b|\btoo fast\b", re.I)
_FAST = re.compile(r"\b(fast|faster|tez|tej|jaldi|normal speed|normally)\b|तेज़|तेज|जल्दी", re.I)
_NOT = re.compile(r"\b(mat|na|nahi|nahin|not|dont|don't|too|bahut|zyada|itna|itni|so)\b"
                  r"|मत|नहीं|बहुत|ज़्यादा|ज्यादा|इतना|इतनी", re.I)  # fmt: skip
# "My app is slow, please help" is about something else.
_OTHER = re.compile(r"\b(app|internet|network|site|website|server|net|loan|refund|payment)\b"
                    r"|ऐप|एप|नेट|वेबसाइट|सर्वर", re.I)  # fmt: skip

NOTES = {
    SLOW: "The caller asked you to speak slowly. The voice is slower from now on. Say your last "
    "answer again in short, simple sentences, and do not mention the speed again.",
    NORMAL: "The caller asked for normal speed. The voice is back to normal. Carry on.",
}


def pace_request(text: str) -> str | None:
    """'slow', 'normal', or None when the caller said nothing about how fast to speak."""
    short = len(text.split()) <= 3 and _SLOW.search(text)  # "slow please", "dheere"
    if _OTHER.search(text) or not (short or _SPEAK.search(text) or _SLOW_DOWN.search(text)):
        return None
    slow, fast, negated = _SLOW.search(text), _FAST.search(text), _NOT.search(text)
    if slow:
        # "Itna dheere mat boliye" wants the opposite; "bahut dheere boliye" does not.
        against = re.search(r"\b(mat|not|dont|don't|nahi|nahin|too)\b|मत|नहीं", text, re.I)
        return NORMAL if against else SLOW
    if fast and (_VOICE.search(text) or _SLOW_DOWN.search(text)):
        return SLOW if negated else NORMAL
    return None
