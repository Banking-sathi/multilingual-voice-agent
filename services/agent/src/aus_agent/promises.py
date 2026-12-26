"""What the agent says it is doing, code makes sure is done.

Evals, 26 Dec 2026: about one time in seven the LLM said "I'll start verification now" or "please
type your details on the keypad" without calling `start_verification`. The caller was told
to type something, but never what, and then sat in silence. When a reply promises that and
nothing is awaited, code starts the verification and the bank's own instructions are played.
"""

import re

_STARTS_VERIFICATION = re.compile(
    r"\b(?:I'll|I will|I'm|I am|let me|let's)\b[^.?!।]{0,30}\b(?:start|begin|do|run)\w*\b"
    r"[^.?!।]{0,20}\bverif"
    r"|\b(?:need|have) to verify you\b"
    r"|\b(?:I'll|I will|let me) (?:first |quickly |just )?verify you\b"
    r"|\b(?:type|enter|key in)\b[^.?!।]{0,40}\b(?:details|digits|date of birth)\b[^.?!।]{0,30}"
    r"\bkeypad"
    r"|\bverification\s+(?:अभी\s+|abhi\s+)?(?:शुरू|शुरु|shuru|start)\s+(?:कर|kar)\s?"
    r"(?:रही|ती|देती|rahi|ti|deti)"
    r"|\bkeypad\s+(?:पर|par|pe)\b[^.?!।]{0,40}(?:डालिए|डालें|टाइप|दर्ज|type|enter|daliye|dalein)",
    re.IGNORECASE,
)
# "Ivy का minimum balance जानने के लिए मैं rate sheet check करती हूँ।", and no tool was called: one
# typed answer in 470 (26 Dec 2026). On a call nothing more would be said.
_WILL_LOOK = re.compile(
    r"\b(?:I'll|I will|let me)\b[^.?!।:]{0,20}"
    r"\b(?:check|look|find (?:out|that|it)|confirm|pull up)\b[^?:]*$"
    r"|(?:check|चेक|verify|confirm|पता|मालूम|जाँच|जांच)\s*कर(?:ती|\s*रही|के\s+बता(?:ती|\s+सकती))\s*(?:हूँ|हूं)\s*[।.!]?$"
    r"|देख(?:ती|\s*रही|कर\s+बता(?:ती|\s+सकती)|\s*लेती)\s*(?:हूँ|हूं)\s*[।.!]?$",
    re.IGNORECASE,
)
# In a preview language we do not read the verb: a statement that names the keypad, or a
# verification in English letters, is taken as one.
_PREVIEW = re.compile(r"[\u0980-\u0dff]")
_NAMES_THE_KEYPAD = re.compile(r"\bkeypad\b", re.IGNORECASE)


PROMISE_NOTE = (
    "You told the caller you would check, but you called no tool, and they are waiting. Call the "
    "tool now, or answer. Do not say again that you will check."
)


def promises_a_look(reply: str) -> bool:
    """Does the reply end on "I'll check"? Only its last sentence counts: what comes after a
    promise is the answer."""
    last = re.split(r"(?<=[.?!।])\s+", reply.strip().replace("\u2019", "'"))[-1]
    return bool(_WILL_LOOK.search(last))


def promises_verification(reply: str) -> bool:
    """Does the reply say verification is starting, or ask for keypad details? A question
    ("shall I start?") and "I can tell you after verification" leave it to the caller."""
    if _PREVIEW.search(reply):
        said = re.split(r"(?<=[.?!।])\s+", reply)
        return any(_NAMES_THE_KEYPAD.search(s) and not s.rstrip().endswith("?") for s in said)
    return bool(_STARTS_VERIFICATION.search(reply.replace("\u2019", "'")))
