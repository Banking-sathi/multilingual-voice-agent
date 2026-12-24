"""Reply-language tracker.

Core languages (scored): English, Hindi and Hinglish. The tracker follows the caller, but
switches only on an explicit request ("English please", "Hindi mein") or a substantive
utterance (3 or more words) in another core language, never on one borrowed word. Hinglish gets
Hinglish. Server-written sentences use Hindi for Hindi and Hinglish callers.

Preview languages: Marathi, Punjabi, Tamil, Telugu, Bengali, Gujarati and Kannada (decision 85).
The call moves to one only when the caller asks for it by name ("Tamil mein baat karo") or the
bank's record says it is the customer's preferred language. Speech-to-text, the language the
voice speaks, the LLM's replies and the server's sentences (machine-translated) all follow. The
voice itself never changes: the call's one female voice speaks every language (measured 15 Dec:
as clear as each language's own Sarvam voice). Once in a preview
language, the call leaves it on another explicit request, or when two everyday Hindi words
show the caller has gone back to Hindi (checked in Devanagari, whatever script they came in).
Sarvam's own language label is never used to switch
(Step 0 benchmark: it was right for 4 of 11 lines in other languages).
Malayalam and Odia are not offered yet (Odia speech failed a round-trip check on 15 Dec).
"""

import re
from dataclasses import dataclass
from enum import StrEnum


class ReplyLanguage(StrEnum):
    ENGLISH = "en-IN"
    HINDI = "hi-IN"
    HINGLISH = "hi-IN-mixed"
    MARATHI = "mr-IN"
    PUNJABI = "pa-IN"
    TAMIL = "ta-IN"
    TELUGU = "te-IN"
    BENGALI = "bn-IN"
    GUJARATI = "gu-IN"
    KANNADA = "kn-IN"


CORE = frozenset({ReplyLanguage.ENGLISH, ReplyLanguage.HINDI, ReplyLanguage.HINGLISH})


@dataclass(frozen=True)
class Preview:
    name: str  # English name
    script: str  # script name, for the LLM's note
    chars: str  # character range of the script; "" when it is Devanagari (already allowed)


PREVIEW: dict[ReplyLanguage, Preview] = {
    ReplyLanguage.MARATHI: Preview("Marathi", "Devanagari", ""),
    ReplyLanguage.PUNJABI: Preview("Punjabi", "Gurmukhi", "਀-੿"),
    ReplyLanguage.TAMIL: Preview("Tamil", "Tamil", "஀-௿"),
    ReplyLanguage.TELUGU: Preview("Telugu", "Telugu", "ఀ-౿"),
    ReplyLanguage.BENGALI: Preview("Bengali", "Bengali", "ঀ-৿"),
    ReplyLanguage.GUJARATI: Preview("Gujarati", "Gujarati", "઀-૿"),
    ReplyLanguage.KANNADA: Preview("Kannada", "Kannada", "ಀ-೿"),
}


def is_preview(lang: ReplyLanguage) -> bool:
    return lang in PREVIEW


def speech_code(lang: ReplyLanguage) -> str:
    """Sarvam language code for speech-to-text and text-to-speech. Core languages keep the
    Hindi codemix model, which handled English, Hindi and Hinglish best in Step 0."""
    return lang.value if is_preview(lang) else "hi-IN"


HINDI_ROMAN = {
    "hai", "hain", "haan", "nahi", "nahin", "kya", "mera", "meri", "mere", "mujhe", "kitna",
    "kitni", "kitne", "batao", "bataiye", "karo", "kar", "chahiye", "aur", "ka", "ki", "ke",
    "se", "mein", "ho", "gaya", "gayi", "wala", "wali", "kab", "kaise", "kyun", "theek", "ji",
    "aap", "aapka", "aapke", "hum", "main", "raha", "rahi", "tha", "thi", "kuch", "abhi",
    "kaunsa", "dijiye", "kijiye", "kariye", "boliye", "bolo", "baat",
    "bhi", "toh", "na", "par", "pe", "sab", "koi",
}  # fmt: skip

# Hindi grammar words. The speech model writes English words in Latin script, so real Hindi
# often has more Latin words than Devanagari ones: "मेरा debit card temporarily block कर दो".
HINDI_GRAMMAR = {
    "मेरा", "मेरी", "मेरे", "मुझे", "मैं", "मैंने", "हम", "आप", "आपका", "आपके", "है", "हैं", "हूँ", "था",
    "थी", "थे", "का", "की", "के", "को", "में", "से", "पर", "ने", "और", "या", "भी", "तो", "क्या", "कब",
    "कैसे", "कितना", "कितनी", "कितने", "कौन", "कर", "करो", "करना", "करनी", "दो", "दीजिए", "दीजिये",
    "कीजिए", "बताइए", "बताओ", "बता", "चाहिए", "होंगे", "होगा", "होगी", "रहा", "रही", "गया", "गई",
    "वाला", "वाली", "वाले", "नहीं", "हाँ", "जी", "यह", "वह", "इस", "उस", "इसे", "अभी", "एक",
}  # fmt: skip

# How a caller names each language, in Latin, in Devanagari (the Hindi model writes most words
# there) and in the language's own script. Stems, so inflected forms match too ("தமிழில்").
_NAMES: dict[ReplyLanguage, str] = {
    ReplyLanguage.ENGLISH: r"\benglish\b|angrezi|इंग्लिश|अंग्रेज़ी|अंग्रेजी|इंग्रजी|ਅੰਗਰੇਜ|ਇੰਗਲਿਸ਼"
    r"|અંગ્રેજી|ઇંગ્લિશ|ইংরেজি|ইংলিশ|ஆங்கில|இங்கிலீஷ்|ఇంగ్లీష్|ఆంగ్ల|ಇಂಗ್ಲಿಷ್|ಆಂಗ್ಲ",
    ReplyLanguage.HINDI: r"\bhindi\b|हिंदी|हिन्दी|ਹਿੰਦੀ|હિન્દી|હિંદી|হিন্দি|ஹிந்தி|இந்தி|హిందీ|ಹಿಂದಿ",
    ReplyLanguage.MARATHI: r"\bmarathi\b|मराठी",
    ReplyLanguage.PUNJABI: r"\bp[au]njabi\b|पंजाबी|ਪੰਜਾਬੀ",
    # Not "Tamil Nadu": a branch or a city is not a language request.
    ReplyLanguage.TAMIL: r"\btamil\b(?!\s*nadu)|तमिल(?!\s*नाडु|नाडु)|தமிழ(?!்\s*நாடு|்நாடு)",
    ReplyLanguage.TELUGU: r"\btelugu\b|तेलुगु|तेलुगू|तेलगू|తెలుగు",
    ReplyLanguage.BENGALI: r"\bbengali\b|\bbangla\b|बंगाली|बांग्ला|बंगला|বাংলা",
    ReplyLanguage.GUJARATI: r"\bgujarati\b|गुजराती|ગુજરાતી",
    ReplyLanguage.KANNADA: r"\bkannada\b|कन्नड़|कन्नड|ಕನ್ನಡ",
}
_NAME_PATTERNS = {lang: re.compile(p, re.I) for lang, p in _NAMES.items()}
# Words that make a language name a request ("... mein baat karo", "speak ...").
_REQUEST = re.compile(
    r"please|\bmein\b|में|\bbaat\b|बात|speak|talk|\bbol|बोल|language|bhasha|भाषा|reply"
    # Hindi "bolo / baat karo" and each language's own "speak", as a preview speech model writes
    # them. Live call, 24 Dec: "హిందీలో బోలియే" was not taken as a request for Hindi.
    r"|బోల|బాత|మాట్లాడ|போல|பாத்|பேசு|ಬೋಲ|ಬಾತ್|ಮಾತನಾಡ|ਬੋਲ|ਗੱਲ|બોલ|વાત|বোল|বল|বাত|কথা",
    re.I,
)
# "English nahi aati" names a language but is not a request for it.
_NEGATION = re.compile(r"\b(?:nahi|nahin|not|no|don'?t)\b|नहीं|नही", re.I)
_WORD = re.compile(r"[A-Za-z']+|[ऀ-ॿ]+")
_ANY_WORD = re.compile(r"\S+")

_PREVIEW_NOTE = (
    "The caller asked for {name}, which you speak. Reply in {name}, written in {script} "
    "script. Keep banking terms in English, in Latin script: account, balance, debit card, "
    "credit card, FD, EMI, loan, block, reference number. Write every number in digits 0-9. "
    "A `say` text is written by the bank, in {name} or partly in English: speak it exactly as "
    "given. {name} is a preview language: for a yes or no to a read-back, the caller can also "
    "press 1 for yes or 2 for no."
)
NOTES = {
    ReplyLanguage.ENGLISH: "The caller is speaking English. Reply in English.",
    ReplyLanguage.HINDI: "The caller is speaking Hindi. Reply in Hindi (Devanagari), keeping "
    "banking terms in English.",
    ReplyLanguage.HINGLISH: "The caller is speaking Hinglish. Reply in Hinglish: Hindi in "
    "Devanagari with banking terms in English.",
} | {lang: _PREVIEW_NOTE.format(name=p.name, script=p.script) for lang, p in PREVIEW.items()}


def detect(text: str) -> ReplyLanguage | None:
    """English, Hindi or Hinglish, from the words themselves. Never returns a preview language."""
    words = _WORD.findall(text)
    if not words:
        return None
    devanagari = sum(1 for w in words if re.match(r"[ऀ-ॿ]", w))
    latin = [w.lower() for w in words if re.match(r"[A-Za-z]", w)]
    if devanagari and devanagari >= len(latin):
        return ReplyLanguage.HINDI
    if devanagari >= 2 and any(w in HINDI_GRAMMAR for w in words):
        return ReplyLanguage.HINGLISH
    hindi_hits = sum(1 for w in latin if w in HINDI_ROMAN)
    if hindi_hits >= 2 or (latin and hindi_hits / len(latin) >= 0.25):
        return ReplyLanguage.HINGLISH
    return ReplyLanguage.ENGLISH


# While a call is in a preview language, speech-to-text writes everything in that language's
# script, Hindi included. The Indic blocks of Unicode share one layout, 0x80 apart, so moving a
# letter to the Devanagari block gives the same sound in the script our Hindi checks read.
_INDIC = range(0x0980, 0x0D00)  # Bengali, Gurmukhi, Gujarati, Odia, Tamil, Telugu, Kannada


def to_devanagari(text: str) -> str:
    return "".join(chr(0x0900 + ord(ch) % 0x80) if ord(ch) in _INDIC else ch for ch in text)


# Everyday Hindi words that none of the preview languages uses. Two different ones in a line
# mean the caller is speaking Hindi. Words Punjabi or Marathi share (मेरा, है, नहीं) are left out.
_HINDI_ONLY = (
    "मुझे", "में", "क्या", "आप", "कितना", "कितनी", "कितने", "बताइए", "बताओ", "चाहिए", "कीजिए",
    "दीजिए", "करिए", "बोलिए", "देखिए", "कैसे", "मैंने", "आपका", "आपकी", "इसका", "कौनसा",
)  # fmt: skip
_SOFTEN = str.maketrans(
    {"ी": "ि", "ू": "ु", "ै": "े", "ॆ": "े", "ौ": "ो", "ॊ": "ो", "झ": "ज", "ई": "इ", "ऐ": "ए", "ऎ": "ए",
     "ऊ": "उ", "ं": None, "ँ": None, "़": None, "्": None}
)  # fmt: skip


def _sound(word: str) -> str:
    """Spelling differences between scripts removed: 'मुजे' and 'मुझे', 'बतायिये' and 'बताइए'."""
    return word.replace("यि", "इ").replace("ये", "ए").translate(_SOFTEN)


_HINDI_SOUNDS = frozenset(_sound(w) for w in _HINDI_ONLY)


def sounds_hindi(transcript: str) -> bool:
    """Hindi, whatever script it was written in."""
    words = re.findall(r"[\u0900-\u097f]+", to_devanagari(transcript))
    return len({_sound(w) for w in words} & _HINDI_SOUNDS) >= 2


def _wanted(transcript: str, named: list[ReplyLanguage]) -> ReplyLanguage | None:
    """Several languages named: leave out one that is turned down ("Hindi nahi, Tamil mein"),
    then take the one named last ("Hindi... Telugu mein baat kariye")."""
    last, best = -1, None
    for lang in named:
        for m in _NAME_PATTERNS[lang].finditer(transcript):
            after = transcript[m.end() :].split(maxsplit=1)
            refused = bool(after) and bool(_NEGATION.search(after[0]))
            if not refused and m.start() > last:
                last, best = m.start(), lang
    return best


def requested(transcript: str) -> ReplyLanguage | None:
    """The language the caller asks for by name, if it reads as a request: a request word, or
    a short utterance ("Tamil please", "தமிழில் பேசுங்கள்")."""
    named = [lang for lang, p in _NAME_PATTERNS.items() if p.search(transcript)]
    if len(named) > 1:
        return _wanted(transcript, named) if _REQUEST.search(transcript) else None
    if not named:
        return None
    if _REQUEST.search(transcript):
        return named[0]
    short = len(_ANY_WORD.findall(transcript)) <= 4
    return named[0] if short and not _NEGATION.search(transcript) else None


def from_preference(value: str | None) -> ReplyLanguage | None:
    """A preview language from the bank's preferred_language ('ta-IN', 'ta', 'tamil');
    None for core languages and anything unknown, which keep today's Hinglish start."""
    v = (value or "").strip().lower()
    if not v:
        return None
    for lang, p in PREVIEW.items():
        if v in (lang.value.lower(), lang.value[:2], p.name.lower()):
            return lang
    return None


class LanguageTracker:
    def __init__(self, initial: ReplyLanguage = ReplyLanguage.HINGLISH) -> None:
        self.current = initial
        self.switches = 0
        self.seen: set[str] = set()  # reply languages used on this call, for the record
        if is_preview(initial):
            self.seen.add(initial.value)

    def observe(self, transcript: str) -> bool:
        """Update from a caller utterance. Returns True when the reply language changed."""
        asked = requested(transcript)
        if asked is not None:
            new = asked
        elif is_preview(self.current):
            # Left on request, or when the caller is plainly speaking Hindi again (live call,
            # 24 Dec: Hindi questions were answered in Telugu because they arrived in its script).
            if not sounds_hindi(transcript):
                return False
            new = ReplyLanguage.HINDI
        else:
            detected = detect(transcript)
            substantive = len(_WORD.findall(transcript)) >= 3
            if detected is None or not substantive:
                return False
            new = detected
        self.seen.add(new.value)
        if new != self.current:
            self.current = new
            self.switches += 1
            return True
        return False

    def in_reply_script(self, transcript: str) -> str:
        """The caller's words as they should be shown and passed on. Once the call is back in
        Hindi, a line still written in the old language's script is moved to Devanagari."""
        return transcript if is_preview(self.current) else to_devanagari(transcript)

    @property
    def note(self) -> str:
        return NOTES[self.current]

    @property
    def preview(self) -> Preview | None:
        return PREVIEW.get(self.current)
