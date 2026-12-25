"""Asking the caller to say it again: rarely, and never twice in a row.

Requested 26 Dec 2026: a person who did not catch something asks once, but an agent that keeps
asking is worse than one that guesses well. Sarvam's realtime speech-to-text sends no recognition
confidence (its reference says so), so two other signals decide:

- the caller clearly spoke and no words came out of it: code asks, once until words arrive;
- the words make no sense even as a mishearing: the LLM asks (prompt, "Unclear speech"), and
  after it has asked, code tells it not to ask again on the next turn.
"""

import re

from aus_agent.language import ReplyLanguage

NOT_HEARD = {
    ReplyLanguage.ENGLISH: "Sorry, I couldn't hear that properly. Could you say it once more?",
    ReplyLanguage.HINDI: "माफ़ कीजिए, आवाज़ ठीक से नहीं आई। एक बार फिर बोलेंगे?",
    ReplyLanguage.HINGLISH: "माफ़ कीजिए, आवाज़ ठीक से नहीं आई। एक बार फिर बोलेंगे?",
}

ASKED_ALREADY_NOTE = (
    "You have just asked the caller to repeat. Do not ask them to repeat again now. If you can "
    "tell what they want, help with it as usual. If you still cannot, say in one short sentence "
    "that the line is not clear and offer to connect a colleague."
)

_ASKS_AGAIN = re.compile(
    r"\b(?:say|repeat|tell me)\b[^.?!]{0,30}\b(?:again|once more|one more time)\b"
    r"|\b(?:could|can|would|please)\b[^.?!]{0,15}\brepeat\b"
    r"|\b(?:didn'?t|did not|couldn'?t|could not)\s+(?:quite |really |properly )?"
    r"(?:(?:catch|hear|understand)\s+(?:that|you|it|what)\b|get\s+that\s*[.,?!])"
    r"|(?:फिर से|एक बार फिर|दोबारा|दुबारा)[^।?!]{0,15}(?:बता|बोल|कह)"
    r"|दोहरा(?:एँ|एं|ए|इए|इये|ओ|\s)|(?:सुन|समझ) नहीं (?:पा|आ)|आवाज़ (?:ठीक से|साफ़) नहीं"
    # "Say it again" in the preview languages
    r"|(?:पुन्हा|परत)[^।.?!]{0,15}(?:सांग|बोल)|(?:ਫਿਰ|ਦੁਬਾਰਾ)[^।.?!]{0,15}(?:ਦੱਸ|ਬੋਲ)"
    r"|ફરી[^.?!]{0,15}(?:કહ|બોલ|જણાવ)|(?:আবার|আরেকবার)[^।.?!]{0,15}বল"
    r"|(?:மீண்டும்|இன்னொரு முறை|மறுபடி\S*)[^.?!]{0,15}(?:சொல்|கூற)"
    r"|(?:మళ్ళీ|మళ్లీ|మరోసారి|ఇంకోసారి)[^.?!]{0,15}చెప్ప|(?:ಮತ್ತೆ|ಇನ್ನೊಮ್ಮೆ|ಮತ್ತೊಮ್ಮೆ)[^.?!]{0,15}ಹೇಳ",
    re.IGNORECASE,
)


def asks_to_repeat(reply: str) -> bool:
    """Does the agent's own reply ask the caller to say it again?"""
    return bool(_ASKS_AGAIN.search(reply.replace("\u2019", "'")))
