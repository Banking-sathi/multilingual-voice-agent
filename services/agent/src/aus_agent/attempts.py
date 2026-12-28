"""A caller who has to ask for the same thing again (AU-20261229-011293).

"Can you tell me about AU distributor registration?" was heard correctly, and it is in the bank's
papers, yet the answer was "I have no information". The caller then tried five more times. Speech
recognition wrote "SIF" as Xcite, Laksya, SIP, Xylo and XIF, and each time we asked about the wrong
word. The words that stayed the same, "distributor registration", were the answer all along.

This keeps the attempts together, finds the part of the approved content that fits all of them, and
tells the LLM what a person would notice: this is the same question again.
"""

import re

from aus_agent.brain.prompt import approved_about
from aus_agent.safety.grounding import says_no_information

_LOST = re.compile(  # our reply shows that we did not know what they meant
    r"समझ नहीं|पूछ रह[ेी] हैं|\b(?:didn'?t catch|did you mean|do you mean|are you asking)\b"
    r"|\bpoochh? rah[ei] hain",
    re.I,
)
_CORRECTS_US = re.compile(
    r"(?:बोल|पूछ|कह|बता) रह[ाी]|\b(?:bol|poochh?|puchh?|keh|kah) rah[ai]\b"
    r"|\bI (?:said|mean|meant|asked)\b|\bI(?:'m| am) (?:asking|saying|talking)\b"
    r"|\bnot (?:that|this)\b|\bthat'?s not\b",
    re.I,
)
_BEGINS_WITH_NO = re.compile(r"^\W*(?:no|nahin?|नहीं|नही)(?![\w\u0900-\u0963])", re.I)
_WORD = re.compile(r"[a-z]{4,}")
_SAYS_NOTHING = set(
    "about tell know what which where when please information detail details want need bank ask "  # noqa: SIM905
    "asking else okay hello have yours with your this that small finance "
    "mujhe mein aapke baare batao bataiye chahiye".split()
)

ASKED_AGAIN_NOTE = (
    "The caller has now asked for the same thing {n} times and still has no answer. Speech "
    "recognition is writing one word of it wrongly, and differently each time. Read their last {n} "
    "lines together: the words that stay the same are the topic, and an odd product name among "
    "them is probably not what they said. Answer what they most likely mean now, in one or two "
    "sentences, from the approved content. Do not ask the same question again and do not offer a "
    "product they did not ask for. If nothing in the approved content fits, say plainly that we do "
    "not have this information, and offer our team."
)
FITS_NOTE = " This part of the approved content fits their words:\n{}"


_OFFERS_TWO = re.compile(  # "would you like to know its limits, or how to do it?"
    r"(?=.*(?:जानना चाह|जानकारी चाह|बता(?:ऊँ|ऊं|एँ|एं| दूँ)|\b(?:like|want) (?:to know|details|more)"
    r"|\bshall I tell\b|\btell you\b))(?=.*(?:\sया\s|\bor\b))"
    r"(?!.*(?:जोड़|\bconnect\b|\bteam\b|\bdesk\b)).*\?\s*$",
    re.I | re.S,
)
_JUST_YES = re.compile(
    r"^\W*(?:(?:जी|हाँ|हां|हा|तो|ठीक है|बिल्कुल|बताइए|बताइये|बताओ|बता दीजिए|दोनों"
    r"|yes|yeah|yep|sure|ok(?:ay)?"
    r"|please|ha+n?|ji|bata(?:o|iye|do)|dono|both|go ahead|tell me)(?![\w\u0900-\u0963])\W*)+$",
    re.I,
)
SAID_YES_NOTE = (
    "The caller said yes to your offer of two things. Tell them now, both if you can, in two or "
    "three short sentences. Do not ask which one first. If you do not have one of the two, give "
    "the other and do not offer the missing one again."
)


def _topic(text: str) -> set[str]:
    return set(_WORD.findall(text.lower())) - _SAYS_NOTHING


class Attempts:
    def __init__(self) -> None:
        self.tries: list[str] = []
        self.section = ""  # the approved content that fits what they asked
        self._ours = ""  # what we have said since their last line
        self._told = ("", 0)
        self._last_ours = ""

    def we_said(self, text: str) -> None:
        self._ours += f" {text}"

    def heard(self, text: str) -> str | None:
        """A note for the LLM when this is the same question again."""
        ours, self._ours = self._ours, ""
        if not re.search(r"\w", text):
            return None
        if self.tries and not ours.strip():
            self.tries[-1] += f" {text}"  # the rest of the same sentence
        elif self.tries and self._again(text, ours):
            self.tries.append(text)
        else:
            self.tries = [text]
        self._last_ours = ours if ours.strip() else self._last_ours
        self.section = approved_about(" ".join(self.tries[-4:]))
        n = len(self.tries)
        # Twice may be chance: only with an answer at hand. The third time is a pattern.
        if n < 2 or (n < 3 and not self.section) or self._told == (self.section, n):
            return None
        self._told = (self.section, n)
        note = ASKED_AGAIN_NOTE.format(n=n)
        return note + FITS_NOTE.format(self.section) if self.section else note

    def yes_to_both(self, text: str) -> str | None:
        """A note when they say yes to "its limits, or how to do it?" (AU-20261229-011525)."""
        offered = re.split(r"(?<=[।.!])\s+", self._last_ours.strip())[-1]
        return SAID_YES_NOTE if _JUST_YES.search(text) and _OFFERS_TWO.search(offered) else None

    def _again(self, text: str, ours: str) -> bool:
        if not (_LOST.search(ours) or says_no_information(ours)):
            return False
        words = re.findall(r"[\w\u0900-\u0963]+", text)
        same_topic = any(_topic(text) & _topic(t) for t in self.tries)
        named = bool(_topic(text)) or bool(re.search(r"\b[A-Z]{3}", text))
        a_name = len(words) <= 2 and named  # "Xylo.", "XIF"
        denied = bool(_BEGINS_WITH_NO.search(text)) and len(words) <= 4 and bool(_topic(text))
        return bool(_CORRECTS_US.search(text)) or same_topic or a_name or denied
