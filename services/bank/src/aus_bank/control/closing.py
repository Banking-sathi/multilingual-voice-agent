"""May the call end now? Decided from the caller's own last words, never by the LLM alone.

Found in the finale demo (22 Dec 2026): the caller asked "India ke President ka naam bata
sakte hain?" and the LLM called `end_call` without a word. The prompt already said to decline
such questions; the LLM did not follow it on a long call. So `end_call` now succeeds only when
the caller's last words close the call: a goodbye or thanks, "that's all", or a plain "no"
(to "anything else?"). Otherwise the bank refuses and the LLM answers the caller instead.

The lists are generous on purpose. Wrongly keeping a call open costs one more sentence and the
caller can still hang up; wrongly ending it loses the caller.
"""

import re

from aus_bank.control.confirmation import Reply, classify_text

# Single words, matched as whole tokens.
_WORDS = {
    # English
    "bye", "goodbye", "byebye", "thanks", "thank", "thx", "done", "enough", "later", "stop",
    "nothing", "finished",
    # Hindi and Hinglish, Roman
    "bas", "shukriya", "dhanyavaad", "dhanyawad", "dhanyavad", "alvida", "tata",
    # Hindi, Devanagari (Marathi shares some)
    "बाय", "धन्यवाद", "शुक्रिया", "बस", "अलविदा", "थैंक्स", "थैंक", "पुरे", "धन्यवादम्",
    # Punjabi, Gujarati, Bengali, Tamil, Telugu, Kannada
    "ਧੰਨਵਾਦ", "ਬੱਸ", "ਬਾਏ",
    "આભાર", "બસ",
    "ধন্যবাদ", "বিদায়", "ব্যস",
    "நன்றி", "போதும்", "பை",
    "ధన్యవాదాలు", "చాలు", "బై",
    "ಧನ್ಯವಾದ", "ಧನ್ಯವಾದಗಳು", "ಸಾಕು", "ಬೈ",
}  # fmt: skip

# Phrases, matched anywhere in the lowered text.
_PHRASES = (
    "that's all", "thats all", "that is all", "that's it", "thats it", "no more",
    "see you", "talk later", "hang up", "end the call", "cut the call",
    "baad mein", "baad me", "phir baat", "call cut", "cut kar", "phone rakh", "rakhta hoon",
    "rakhti hoon", "band kar", "itna hi", "kuch nahi", "aur kuch nahi",
    "बाद में", "फिर बात", "कॉल कट", "काट दो", "फ़ोन रख", "फोन रख", "रखता हूँ", "रखती हूँ",
    "इतना ही", "कुछ नहीं", "और कुछ नहीं", "बंद कर",
)  # fmt: skip

_TOKEN = re.compile(r"[\w'\u0900-\u0963\u0966-\u0dff]+")  # Indic vowel signs are not \w


def caller_is_done(text: str | None) -> bool:
    """True when the caller's last words close the call (or there were none at all)."""
    if text is None or not text.strip():
        return True  # nothing said: no question is cut off
    lowered = text.lower()
    if any(p in lowered for p in _PHRASES):
        return True
    if any(t.strip("'") in _WORDS for t in _TOKEN.findall(lowered)):
        return True
    return classify_text(text) is Reply.NO  # "no" / "nahi" to "anything else?"
