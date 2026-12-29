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
    # "That's all" in each of them.
    "एवढंच", "एवढेच", "बास", "ব্যাস", "এটুকুই", "அவ்வளவுதான்", "அவ்ளோதான்", "అంతే", "అంతేనండి",
    "ಅಷ್ಟೇ", "ಅಷ್ಟೆ",
}  # fmt: skip

# Phrases, matched anywhere in the lowered text.
_PHRASES = (
    "that's all", "thats all", "that is all", "that's it", "thats it", "no more",
    "see you", "talk later", "hang up", "end the call", "cut the call",
    "baad mein", "baad me", "phir baat", "call cut", "cut kar", "phone rakh", "rakhta hoon",
    "rakhti hoon", "band kar", "itna hi", "kuch nahi", "aur kuch nahi",
    "बाद में", "फिर बात", "कॉल कट", "काट दो", "फ़ोन रख", "फोन रख", "रखता हूँ", "रखती हूँ",
    "इतना ही", "कुछ नहीं", "और कुछ नहीं", "बंद कर",
    "ਇੰਨਾ ਹੀ", "ਇਨਾ ਹੀ", "ਹੋਰ ਕੁਝ ਨਹੀਂ", "એટલું જ", "બીજું કંઈ", "আর কিছু না", "আর কিছু লাগবে না",
    "வேற எதுவும்", "வேறு எதுவும்", "ఇంకేమీ", "ఇంకేం", "ಬೇರೆ ಏನೂ", "दुसरं काही", "आणखी काही नाही",
)  # fmt: skip

# "Stop my card", "thanks, and what is my EMI date": banking words mean there is more to do,
# unless the goodbye itself is said too.
_BUSINESS = re.compile(
    r"\b(?:cards?|debit|credit|loan|emi|accounts?|balance|fd|deposit|payments?|transactions?"
    r"|statement|rate|interest|khata|paise|paisa|limit)\b"
    r"|कार्ड|डेबिट|क्रेडिट|लोन|ईएमआई|अकाउंट|खात|बैलेंस|एफडी|पेमेंट|पैसे"
    # "Thanks, and what is my balance?" in the preview languages' own scripts
    r"|बॅलन्स|व्याज|ਬੈਲੇਂਸ|ਬੈਲੈਂਸ|ਖਾਤ|ਲੋਨ|ਕਾਰਡ|ਵਿਆਜ|பேலன்ஸ்|கணக்கு|லோன்|கடன்|கார்டு|வட்டி"
    r"|బ్యాలెన్స్|ఖాతా|లోన్|కార్డు|వడ్డీ|ব্যালেন্স|অ্যাকাউন্ট|লোন|কার্ড|সুদ"
    r"|બેલેન્સ|ખાતા|લોન|કાર્ડ|વ્યાજ|ಬ್ಯಾಲೆನ್ಸ್|ಖಾತೆ|ಲೋನ್|ಸಾಲ|ಕಾರ್ಡ್|ಬಡ್ಡಿ",
    re.IGNORECASE,
)
_GOODBYE = re.compile(
    r"\bbye|\bgoodbye|that'?s (?:all|it)|that is all|no more|nothing|alvida|itna hi|kuch nah"
    r"|call cut|cut (?:kar|the call)|hang up|end the call"
    r"|बाय|अलविदा|इतना ही|कुछ नहीं|कॉल कट"
    r"|एवढ[ंे]च|ਇੰਨਾ ਹੀ|ਹੋਰ ਕੁਝ ਨਹੀਂ|அவ்வளவுதான்|அவ்ளோதான்|வேற எதுவும்|வேறு எதுவும்|అంతే|ఇంకేమీ|এটুকুই|আর কিছু"
    r"|એટલું જ|બીજું કંઈ|ಅಷ್ಟೇ|ಅಷ್ಟೆ|ಬೇರೆ ಏನೂ",
    re.IGNORECASE,
)

_TOKEN = re.compile(r"[\w'\u0900-\u0963\u0966-\u0dff]+")  # Indic vowel signs are not \w


_PREVIEW_SCRIPT = re.compile(r"[\u0980-\u0dff]")  # Bengali to Sinhala


def caller_is_done(text: str | None) -> bool:
    """True when the caller's last words close the call (or there were none at all)."""
    if text is None or not text.strip():
        return True  # nothing said: no question is cut off
    lowered = text.lower()
    if _BUSINESS.search(lowered) and not _GOODBYE.search(lowered):
        return False
    if any(p in lowered for p in _PHRASES):
        return True
    if any(t.strip("'") in _WORDS for t in _TOKEN.findall(lowered)):
        return True
    # "No" / "nahi" to "anything else?". In a preview language only a short one: we cannot read
    # what a longer sentence goes on to ask.
    if _PREVIEW_SCRIPT.search(text) and len(text.split()) > 5:
        return False
    return classify_text(text) is Reply.NO
