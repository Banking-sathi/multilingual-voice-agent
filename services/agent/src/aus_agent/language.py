"""Reply-language tracker.

Core languages (scored): English, Hindi and Hinglish. The tracker follows the caller, but
switches only on an explicit request ("English please", "Hindi mein") or a substantive
utterance (3 or more words, at least two of them more than "yes", "sir" or "thank you") in
another core language, never on one borrowed word. Hinglish gets Hinglish. Server-written
sentences use Hindi for Hindi and Hinglish callers.

Preview languages: Marathi, Punjabi, Tamil, Telugu, Bengali, Gujarati and Kannada (decision 85).
The call moves to one when the caller asks for it by name ("Tamil mein baat karo"), when they
simply speak it (`voice/ear.py` hears it, `heard_language` decides; decision 136), or when the
bank's record says it is the customer's preferred language. Speech-to-text, the language the
voice speaks, the LLM's replies and the server's sentences all follow. The
voice itself never changes: the call's one female voice speaks every language (measured 15 Dec:
as clear as each language's own Sarvam voice). Once in a preview
language, the call leaves it when the caller names another language, or when two everyday Hindi
words show the caller has gone back to Hindi (checked in Devanagari, whatever script they came
in). Naming is the dependable way out: speech-to-text set to Tamil, Telugu, Kannada or Marathi
often rewrites spoken Hindi into that language (measured 25 Dec), so no Hindi word is left to
find. For the same reason a name needs no request word beside it there (decision 109).
The language label of the realtime speech-to-text is never used to switch (Step 0 benchmark: it
was right for 4 of 11 lines in other languages). The one-shot service names it far better.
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
    """Sarvam language code for speech-to-text. Core languages keep the Hindi codemix model,
    which handled English, Hindi and Hinglish best in Step 0."""
    return lang.value if is_preview(lang) else "hi-IN"


def voice_code(lang: ReplyLanguage) -> str:
    """Sarvam language code for text-to-speech. It decides how digits are read: set to Hindi,
    the voice said "₹20,000" in an English sentence as "bees hazaar rupaye" (live call, 26 Dec
    2026), so English has its own."""
    return "en-IN" if lang is ReplyLanguage.ENGLISH else speech_code(lang)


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
# "Punjabi Bagh", "Bengali Market": a place, not a language (review, 26 Dec 2026).
_PLACE = (
    r"\s*(?:bagh|market|colony|mohalla|para|pada|gali|chowk|nagar|sweets?|dhaba"
    r"|बाग|मार्केट|कॉलोनी|मोहल्ला|गली|चौक|नगर)"
)
_NAMES: dict[ReplyLanguage, str] = {
    ReplyLanguage.ENGLISH: r"\benglish\b|angrezi|इंग्लिश|अंग्रेज़ी|अंग्रेजी|इंग्रजी|ਅੰਗਰੇਜ|ਇੰਗਲਿਸ਼"
    r"|अंगरेज|इंग्ल|इंग्रज|इंरेज|इंलिश"
    r"|અંગ્રેજી|ઇંગ્લિશ|ইংরেজি|ইংলিশ|ஆங்கில|இங்கிலீ|இங்கிலி|இங்லீ|ఇంగ్లీష్|ఆంగ్ల|ಇಂಗ್ಲಿಷ್|ಆಂಗ್ಲ",
    ReplyLanguage.HINDI: r"\bhindi\b|हिंदी|हिन्दी|ਹਿੰਦੀ|હિન્દી|હિંદી|হিন্দি|ஹிந்தி|இந்தி(?!யா|யன|யர|ய\s|ய$)"
    r"|हिंदि|हिन्दि|హిందీ|ಹಿಂದಿ",
    ReplyLanguage.MARATHI: r"\bmarathi\b|मराठ[ीि]|மராத்தி|மராட்டி",
    ReplyLanguage.PUNJABI: rf"\bp[au]njabi\b(?!{_PLACE})|प[ंा]*(?:न्|ञ्)?जाब[ीि](?!{_PLACE})"
    r"|ਪੰਜਾਬੀ|பஞ்சாபி",
    # Not "Tamil Nadu": a branch or a city is not a language request.
    ReplyLanguage.TAMIL: r"\btamil\b(?!\s*nadu)|ता?मि[लळ](?!ु?\s*ना)|ਤਮਿਲ(?!\s*ਨਾ)"
    r"|தமிழ(?!்\s*நாடு|்நாடு)",
    ReplyLanguage.TELUGU: r"\btelugu\b|त[ेॆ]लु?ग[ुू]|తెలుగు|தெலுங்கு|தெலுகு|ਤੇਲਗੂ|ਤੇਲੁਗੂ",
    ReplyLanguage.BENGALI: rf"\bbengali\b(?!{_PLACE})|\bbangla\b|बंगाल[ीि](?!{_PLACE})"
    r"|बांग्ला|बंगला(?=\s*(?:में|भाषा))|ब[ेॆ]ंगाल[ीि]"
    r"|বাংলা(?!দেশ)|வங்காள|பெங்காலி|ਬੰਗਾਲੀ",
    ReplyLanguage.GUJARATI: rf"\bgujarati\b(?!{_PLACE})|गुजरात[ीि]|ગુજરાતી|குஜராத்தி",
    ReplyLanguage.KANNADA: r"\bkannada\b|कन्नड|ಕನ್ನಡ|கன்னட|ਕੰਨੜ",
}
_NAME_PATTERNS = {lang: re.compile(p, re.I) for lang, p in _NAMES.items()}
# Words that make a language name a request ("... mein baat karo", "speak ...").
_REQUEST = re.compile(
    r"please|\bmein\b|में|\bbaat\b|बात|speak\b|talk|\bbol|बोल|language|bhasha|भाषा|reply"
    # Hindi "bolo / baat karo" and each language's own "speak", as a preview speech model writes
    # them. Live call, 24 Dec: "హిందీలో బోలియే" was not taken as a request for Hindi.
    r"|బోల|బాత|మాట్లాడ|చెప్ప|போல|பாத்|பேச|சொல்|ಬೋಲ|ಬಾತ್|ಮಾತನಾಡ|ಮಾತಾಡ|ಹೇಳ|ਬੋਲ|ਗੱਲ|બોલ|વાત|বোল|বল|বাত|কথা",
    re.I,
)
# "English nahi aati", "English தெரியாது": a language named to turn it down.
_NEGATION = re.compile(
    r"\b(?:nahi|nahin|not|no|don'?t|mat)\b|नहीं|नही|नाही|नको|मत(?!\S)"
    r"|வேண்டா|தெரியா|வராது|புரியா|இல்ல|వద్దు|రాదు|కాదు|తెలియదు|లేదు|ಬೇಡ|ಬರಲ್ಲ|ಬರುವುದಿಲ್ಲ|ಗೊತ್ತಿಲ್ಲ|ಅಲ್ಲ"
    r"|জানি না|পারি না|বুঝি না|চাই না|নেই|নয়|নয়|નથી|નહીં|નહિ|ਨਹੀਂ|ਨਹੀ",
    re.I,
)
_NEGATED_BEFORE = re.compile(
    r"\b(?:not|don'?t|never|stop|can'?t|cannot|without)\s+(?:[a-z]+\s+){0,2}$|\bno\s+$", re.I
)
_SOMEONE_ELSE = re.compile(r"\bspeaks\s+(?:only\s+)?$", re.I)  # "my wife speaks Tamil"
# "Why are you speaking Hindi?" complains; "aap Tamil kyun nahi bolte?" asks for it.
_WHY = re.compile(r"\bwhy\b|\bky[ou]+n?\b|क्यों", re.I)
# "Kya aap Tamil nahi bolte?" asks us to; it does not turn Tamil down.
_ASKS_US = re.compile(r"\b(?:aap|you|tum)\b|आप|तुम", re.I)
_CLAUSE_END = re.compile(r"[,.!?;।|]")
_WORD = re.compile(r"[A-Za-z']+|[ऀ-ॿ]+")
_ANY_WORD = re.compile(r"\S+")
_TOKEN = re.compile(r"[\w'\u0900-\u0963\u0966-\u0dff]+")  # Indian vowel signs are not \w

_PREVIEW_NOTE = (
    "The caller is speaking {name}, which you speak. Reply in {name}, written in {script} "
    "script, the way a polite bank employee talks on the phone: everyday spoken words, not "
    "book language, and the respectful form of address.{form} Keep banking terms in English, "
    "in Latin script: account, balance, debit card, credit card, FD, EMI, loan, interest rate, "
    "block, reference number. Write every number in digits 0-9, and give a card or account by "
    'its "last digits", not as "ending". A `say` text is written by the bank: speak it exactly '
    "as given."
)
# The voice is a woman's. Tamil, Telugu, Kannada and Bengali verbs do not show it.
_FEMALE_FORM = {
    "Marathi": ' You are a woman: "मी सांगते", "मी बघते", "मी करू शकते".',
    "Punjabi": ' You are a woman: "ਮੈਂ ਦੱਸਦੀ ਹਾਂ", "ਮੈਂ ਦੇਖ ਰਹੀ ਹਾਂ", "ਮੈਂ ਕਰ ਸਕਦੀ ਹਾਂ".',
    "Gujarati": ' You are a woman: "હું જોઈ રહી છું", "હું કરી શકું છું".',
}
NOTES = {
    ReplyLanguage.ENGLISH: "The caller is speaking English. Reply in English.",
    ReplyLanguage.HINDI: "The caller is speaking Hindi. Reply in Hindi (Devanagari), keeping "
    "banking terms in English.",
    ReplyLanguage.HINGLISH: "The caller is speaking Hinglish. Reply in Hinglish: Hindi in "
    'Devanagari with banking terms in English. Never write Hindi in Latin letters ("aap", '
    '"hai"), even when the caller\'s words are written that way.',
} | {
    lang: _PREVIEW_NOTE.format(name=p.name, script=p.script, form=_FEMALE_FORM.get(p.name, ""))
    for lang, p in PREVIEW.items()
}


def detect(text: str) -> ReplyLanguage | None:
    """English, Hindi or Hinglish, from the words themselves. Never returns a preview language."""
    words = _WORD.findall(text)
    if not words:
        return None
    devanagari = sum(1 for w in words if re.match(r"[ऀ-ॿ]", w))
    latin = [w.lower() for w in words if re.match(r"[A-Za-z]", w)]
    if devanagari and devanagari >= len(latin):
        return ReplyLanguage.HINDI
    # "Vetta की fee?", "Zenith का foreign charge?": one Hindi word holds a list of names together.
    # An English sentence has English grammar in it (26 Dec 2026).
    english = (_ENGLISH_GRAMMAR - {"please"}) & set(latin)
    hindi = any(w in HINDI_GRAMMAR for w in words)
    if hindi and devanagari and (devanagari >= 2 or not english):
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


def _word_set(text: str) -> frozenset[str]:
    return frozenset(text.split())


# Words of a short reply. Speech-to-text writes them in either script whatever the caller speaks,
# so they say nothing about the language of the call (live call, 25 Dec 2026: "जी yes sir" to a
# Hindi read-back moved the call to English).
_REPLY_WORDS = _word_set(
    "yes yeah yep yup no nope ok okay okey sir madam mam maam ma'am thank thanks thankyou you so "
    "much very please sure right correct fine good great alright hello hi hey bye goodbye sorry "
    "welcome go ahead ji jee haan han haa ha hmm hm nahi nahin achha accha acha theek thik hai "
    "shukriya dhanyavaad dhanyavad bas a um uh "
    "जी हाँ हां हा ना नहीं नही अच्छा ठीक है हम्म ओके सही बस धन्यवाद शुक्रिया सर मैडम यस नो थैंक यू "
    "थैंक्स प्लीज हेलो हैलो बाय "
    "हो होय बरं "
    "ਹਾਂ ਜੀ ਠੀਕ ਹੈ ਅੱਛਾ ਧੰਨਵਾਦ ਨਹੀਂ ਸ਼ੁਕਰੀਆ "
    "ஆம் ஆமாம் ஆமா சரி சரிங்க ஓகே நன்றி ரொம்ப மிக்க இல்லை வேண்டாம் ஹலோ வணக்கம் "
    "అవును సరే సరేనండి ఓకే ధన్యవాదాలు చాలా థాంక్స్ వద్దు లేదు హలో నమస్కారం అండి "
    "হ্যাঁ আচ্ছা ঠিক আছে ধন্যবাদ অনেক না হ্যালো নমস্কার "
    "હા ના ઠીક છે બરાબર સારું આભાર ખૂબ હેલો નમસ્તે "
    "ಹೌದು ಸರಿ ಓಕೆ ಧನ್ಯವಾದ ಧನ್ಯವಾದಗಳು ತುಂಬಾ ಬೇಡ ಇಲ್ಲ ಹಲೋ ನಮಸ್ಕಾರ"
)
# Words of a goodbye, on top of those: they never mean the caller has more to ask.
_GOODBYE_WORDS = _REPLY_WORDS | _word_set(
    "that's thats that all it is nothing else more have a nice day too take care see same to i "
    "am i'm done enough later now for the your kuch aur nahi itna hi tha aapka aapko aap bhi "
    "din shubh rahe rahiye phir milte hain alvida tata namaste namaskar "
    "कुछ और नहीं इतना ही था आपका आपको आप भी दिन शुभ रहे हो के लिए फिर मिलते हैं अलविदा टाटा नमस्ते "
    "नमस्कार बहुत अब रखता रखती हूँ हूं फ़ोन फोन बाद में बात करते "
    # "Nothing else", "that's all", "good day", "I'll hang up" in the preview languages
    "काही आणखी दुसरं एवढंच एवढेच नको नाही बास तुमचा तुम्हाला दिवस जावो ठेवते ठेवतो "
    "ਹੋਰ ਕੁਝ ਬੱਸ ਇੰਨਾ ਹੀ ਤੁਹਾਡਾ ਦਿਨ ਵੀ ਰੱਖਦਾ ਰੱਖਦੀ ਹਾਂ ਬਾਏ "
    "வேற வேறு எதுவும் ஒன்றும் ஒண்ணும் அவ்வளவுதான் அவ்ளோதான் போதும் உங்களுக்கும் இனிய நாள் பை வைக்கிறேன் "
    "ఇంకేమీ ఇంకేం ఇంకా ఏమీ అంతే అంతేనండి చాలు మీకు కూడా శుభ దినం బై పెట్టేస్తాను ఉంటాను "
    "আর কিছু লাগবে নেই এটুকুই ব্যাস আপনারও দিন শুভ হোক বাই রাখছি রাখি "
    "બીજું કંઈ નહીં નથી બસ એટલું જ તમારો દિવસ શુભ રહે પણ બાય મૂકું છું આવજો "
    "ಬೇರೆ ಏನೂ ಅಷ್ಟೇ ಅಷ್ಟೆ ಸಾಕು ನಿಮಗೂ ಶುಭ ದಿನ ಬೈ ಇಡುತ್ತೇನೆ"
)
_NOTHING_MORE = _word_set("no not nothing nahi nahin नहीं नही")


_GOODBYE = _word_set(
    "bye goodbye byebye thanks thank dhanyavaad dhanyavad shukriya alvida tata "
    "बाय धन्यवाद शुक्रिया अलविदा टाटा थैंक थैंक्स பை బై বাই બાય આવજો ಬೈ ਬਾਏ "
    "நன்றி ధన్యవాదాలు ধন্যবাদ આભાર ಧನ್ಯವಾದ ಧನ್ಯವಾದಗಳು ਧੰਨਵਾਦ"
)


def says_goodbye(transcript: str) -> bool:
    """Said after our goodbye: "thank you, bye", and nothing more to ask."""
    said = set(_TOKEN.findall(transcript.lower()))
    return bool(said & _GOODBYE) and not has_more_to_say(transcript)


def content_words(transcript: str, ignore: frozenset[str] = _REPLY_WORDS) -> list[str]:
    return [w for w in _TOKEN.findall(transcript.lower()) if w.strip("'") not in ignore]


# "Ek minute rukiye", "hold on": wait for me. Also enough to stop a goodbye.
_WAIT = re.compile(
    r"\b(?:wait|hold on|one more|just a (?:minute|second|moment|sec)|(?:one|ek|1) "
    r"(?:minute|min|second|sec|moment)|ruko|rukiye|rukiyega|rukna|suno|suniye|actually)\b"
    r"|रुको|रुकिए|रुकिये|रुकना|सुनो|सुनिए|(?:एक|1) (?:मिनट|सेकंड|सेकेंड|minute|second)"
    r"|थांबा|(?:एक|1) मिनिट|ਰੁਕੋ|ਰੁਕਿਓ|(?:ਇੱਕ|ਇਕ|1) ਮਿੰਟ|ઊભા રહો|થોભો|(?:એક|1) મિનિટ"
    r"|দাঁড়ান|একটু ধরুন|(?:এক|1) মিনিট|காத்திரு|இருங்க|(?:ஒரு|1) (?:நிமிட|நிமிஷ)"
    r"|ఆగండి|ఉండండి|(?:ఒక్క|ఒక|1) నిమిష|ತಡೆಯಿರಿ|ಇರಿ(?!ಸ)|(?:ಒಂದು|1) ನಿಮಿಷ"
    r"|(?:ஒரு|ఒక్క|ఒక|এক|એક|ಒಂದು|ਇੱਕ|एक) (?:minute|second)\b",
    re.I,
)
_LISTEN = re.compile(r"\b(?:suno|suniye|actually|one more)\b|सुनो|सुनिए", re.I)
# Said outright, in a line of any length. "जी 1 second मैं कुछ 1 second आप wait करना।" had one word
# too many, so the agent answered "जी, बताइए" and later "are you there?" (AU-20261227-011198); the
# same in AU-20261227-009311.
_WAIT_PLAINLY = re.compile(
    r"\b(?:please|just|thoda|zara|aap)\s+(?:wait|hold)\b|\bwait\s+(?:kar\w*|please|a\b|one\b|for\s+(?:me|a)\b)"
    r"|\bhold on\b|\b(?:let me|i'?ll|i am|i'm)\s+(?:just\s+)?(?:check|see|find|look|get)"
    r"|\bgive me (?:a|one|two)\s+(?:min|sec|moment)\w*|\b(?:ruko|rukiye|rukiyega|rukna)\b"
    r"|wait\s*कर(?:ना|ो|िए|िये|ें|\s*लीजिए)|रुको|रुकिए|रुकिये|रुकिएगा|रुकना"
    r"|(?:check|चेक)\s*कर(?:के\s+(?:पूछ|आ)|\s*लूँ|\s*लूं)"
    r"|(?:(?:check|चेक)\s*कर|देख|ढूँढ|ढूंढ|निकाल)\s*(?:ता|ती|रहा|रही|लेता|लेती)\s*(?:हूँ|हूं)",
    re.I,
)
# "How long do I have to wait?", "can you hold on to my card?"
_ASKS_SOMETHING = re.compile(
    r"\?|\b(?:how|what|when|why|which|kitn\w*|kya|kab|kyo?n)\b"
    r"|कितन|क्या|कब|क्यों|कौन|बताइ|बता द|चाहिए",
    re.I,
)


def asks_to_wait(transcript: str) -> bool:
    """The caller needs a moment: the silence that follows is theirs, not a dead line."""
    if _ASKS_SOMETHING.search(transcript):
        return False
    short = len(_ANY_WORD.findall(transcript)) <= 9 and not _LISTEN.search(transcript)
    return bool(_WAIT_PLAINLY.search(transcript) or (short and _WAIT.search(transcript)))


def has_more_to_say(transcript: str) -> bool:
    """Said during the goodbye: is it a new request, and not "okay, thank you, bye" or "I don't
    need anything else"?"""
    if _mentions(transcript) or _WAIT.search(transcript):
        return True
    enough = 3 if _NOTHING_MORE & set(_TOKEN.findall(transcript.lower())) else 2
    return len(content_words(transcript, _GOODBYE_WORDS)) >= enough


def _refused(transcript: str, lang: ReplyLanguage) -> bool:
    """The caller turned this language down ("no Hindi please", "Hindi mat bolo")."""
    named = _mentions(transcript)
    ends = [start for start, _, _ in named[1:]] + [len(transcript)]
    return any(
        found is lang and _turned_down(transcript, start, end, max(end, following))
        for (start, end, found), following in zip(named, ends, strict=False)
    )


def sounds_hindi(transcript: str) -> bool:
    """Hindi, whatever script it was written in."""
    words = re.findall(r"[\u0900-\u097f]+", to_devanagari(transcript))
    return len({_sound(w) for w in words} & _HINDI_SOUNDS) >= 2


def _mentions(transcript: str) -> list[tuple[int, int, ReplyLanguage]]:
    """Every language named, in order. The names are also looked for with the other Indian
    scripts moved to Devanagari (letter for letter, so the positions are the same)."""
    found = {
        (m.start(), m.end(), lang)
        for text in (transcript, to_devanagari(transcript))
        for lang, pattern in _NAME_PATTERNS.items()
        for m in pattern.finditer(text)
    }
    return sorted(found)


def _turned_down(transcript: str, start: int, end: int, next_start: int) -> bool:
    """A "no" close after the name ("Hindi nahi", "English mein nahi") or an English "not" or
    "don't" just before it, in the same clause."""
    before = _CLAUSE_END.split(transcript[:start])[-1]
    after = re.sub(r"^[^\s,.!?;।|]*", "", transcript[end:next_start])  # "-ல", "లో": case endings
    after = _CLAUSE_END.split(after)[0]
    if _WHY.search(before + after) and not _NEGATION.search(before + after):
        return True
    if "?" in transcript and _ASKS_US.search(before + after):
        return False
    return bool(_NEGATION.search(" ".join(after.split()[:3])) or _NEGATED_BEFORE.search(before))


def requested(transcript: str, current: ReplyLanguage | None = None) -> ReplyLanguage | None:
    """The language the caller asks for by name. The one named last wins, leaving out any that
    is turned down ("Hindi nahi, Tamil mein").

    In English, Hindi or Hinglish it must read as a request: a request word, or a short
    utterance ("Tamil please", "தமிழில் பேசுங்கள்"). In a preview language, naming another
    language is enough (live call AU-20261225-004280: "நீங்க English-ல பேசிட்டு பண்ணிக்கோங்க" was
    missed, and the call went on half in English, half in Tamil)."""
    named = _mentions(transcript)
    starts = [start for start, _, _ in named[1:]] + [len(transcript)]
    wanted = [
        lang
        for (start, end, lang), following in zip(named, starts, strict=False)
        if not _turned_down(transcript, start, end, max(end, following))
        and not _SOMEONE_ELSE.search(transcript[:start])
    ]
    if not wanted:
        return None
    if current is not None and is_preview(current) and wanted[-1] is not current:
        return wanted[-1]
    short = len(_ANY_WORD.findall(transcript)) <= 4 and len(set(wanted)) == 1
    return wanted[-1] if short or _REQUEST.search(transcript) else None


# "क्या आप English में बोल सकते हैं?", right after an answer: they want that answer in English. It
# got "Yes, I can speak in English. How can I help you?" (AU-20261229-011293).
_ONLY_LANGUAGE_TALK = _word_set(
    "can could you we i it this that me to in please speak talk say tell explain again answer "
    "reply want only now language kya aap mein me baat "
    "karo kar karein sakte sakti hai hain ho bol bolo "
    "boliye batao bataiye mujhe ye yeh yes no haan ji nahi "
    "क्या आप में बात करो करें कीजिए कीजिये कर "
    "सकते सकती सकता है हैं हो बोल बोलो बोलिए बोलिये बताओ बताइए बताइये मुझे मुझसे हमें ये यह वो अब हाँ हां "
    "जी नहीं प्लीज़ प्लीज ज़रा जरा भाषा"
)


def asks_only_for_language(transcript: str) -> bool:
    if requested(transcript) is None:
        return False
    rest = transcript
    for pattern in _NAME_PATTERNS.values():
        rest = pattern.sub(" ", rest)
    return not content_words(rest, ignore=_ONLY_LANGUAGE_TALK)


# English grammar words: they tell an English sentence from a list of product names.
_ENGLISH_GRAMMAR = frozenset({
    "a", "an", "the", "is", "are", "was", "were", "am", "be", "i", "you", "your", "we", "our",
    "my", "me", "it", "this", "that", "to", "of", "for", "with", "would", "can", "could", "may",
    "will", "do", "does", "did", "have", "has", "which", "what", "how", "when", "please", "or",
    "and", "like",
})  # fmt: skip


def _left_language(sentence: str, lang: ReplyLanguage) -> ReplyLanguage | None:
    """English or Hindi, when a sentence written for a preview language is wholly in it."""
    script = PREVIEW[lang].chars or "ऀ-ॿ"
    if re.search(f"[{script}]", sentence):
        return None
    if len(re.findall(r"[ऀ-ॿ]+", sentence)) >= 2:
        return ReplyLanguage.HINDI
    latin = re.findall(r"[a-z']+", sentence.lower())
    english = len(latin) >= 4 and any(w in _ENGLISH_GRAMMAR for w in latin)
    return ReplyLanguage.ENGLISH if english else None


# --- a language heard, not asked for ----------------------------------------------------------
SURE = 0.9  # the speech service's own probability; a right answer is nearly always 0.95 or more
# Languages people may try that we do not speak yet: said politely, once.
NOT_OFFERED = {"ml-IN": "Malayalam", "od-IN": "Odia", "as-IN": "Assamese"}
# Marathi, Punjabi and Gujarati share many words with Hindi, and a Hindi speaker from there has
# their accent. So one of these everyday words, which Hindi does not have, must be in the line.
_OWN_WORDS = {
    ReplyLanguage.MARATHI: _word_set(
        "आहे आहेत आहात मला माझा माझी माझे माझं माझ्या तुम्ही तुमचा तुमची तुमचे काय किती कसे कसं कसा कधी "
        "सांगा करा करायचं करायचे पाहिजे हवा हवी हवे हवंय नाही झाला झालं झाली झाले आणि च्या चा ची चे चं "
        "हरवलं हरवले शकता "
        # A question about a product (26 Dec 2026)
        "एका मिळतं मिळते मिळतो मिळेल मिळतात मिळणार लागतं लागते लागतो लागेल लागतात असतं असते असतो "
        "असेल असतात होईल साठी वर्षाच्या वर्षाची वर्षाचा वर्षाचे महिन्याच्या महिन्याची महिन्याचा "
        "खात्यात खात्याचा खात्याची खातं कोणतं कोणते कोणता कोणती "
        "बद्दल विषयी माहिती द्या नको कुठे कशी कशासाठी हरवलंय झालंय पाठवले पाठवला केला केलं"
    ),
    ReplyLanguage.PUNJABI: _word_set(
        "ਦਾ ਦੀ ਦੇ ਦੀਆਂ ਨੂੰ ਮੈਨੂੰ ਵਿੱਚ ਵਿਚ ਕਿੰਨਾ ਕਿੰਨੀ ਕਿੰਨੇ ਦੱਸੋ ਦੱਸ ਤੁਸੀਂ ਤੁਹਾਡਾ ਚਾਹੀਦਾ ਚਾਹੀਦੀ ਕਿਵੇਂ ਕਦੋਂ ਗੁੰਮ "
        "ਸਕਦੇ ਸਕਦੀ ਜਾਣਨਾ ਨਾਲ ਤੋਂ ਹੁਣ ਕਿੱਥੇ ਹੈਗਾ ਸੀ ਦਿਓ ਕੀਤਾ ਕੀਤੀ ਗੁਆਚ ਤੁਹਾਨੂੰ ਤੁਹਾਡੀ ਹੋਵੇਗੀ ਹੋਵੇਗਾ ਰੱਖਣੇ"
    ),
    ReplyLanguage.GUJARATI: _word_set(
        "છે છો છું મને મારું મારો મારી મારા શું કેટલું કેટલો કેટલા કેટલી ક્યારે કેવી કેમ જોઈએ તમે તમારું નું "
        "નો ની માટે અને આપો કહો થઈ ગયું ગયો ખોવાઈ કરવું વિશે માહિતી ક્યાં કયું કયા હતો હતું હતી મારે તમને એને "
        "મૂકવા મૂકવું જણાવો થશે મળે મળશે"
    ),
}


def heard_language(
    code: str, probability: float, transcript: str, current: ReplyLanguage
) -> ReplyLanguage | None:
    """Should the call move to the language one line was spoken in? `code` and `probability` are
    the speech service's, `transcript` its words for that line.

    Into a preview language: it is sure, and the words agree. Back to English or Hindi: a whole
    sentence of it, because a Tamil speaker also says "debit card" and "okay, thank you"."""
    if probability < SURE:
        return None
    words = _TOKEN.findall(transcript)
    lang = next((p for p in PREVIEW if p.value == code), None)
    if lang is not None:
        if lang is current or len(words) < (3 if is_preview(current) else 2):
            return None
        if sounds_hindi(transcript):
            return None  # Hindi, written in the neighbour's script
        own = _OWN_WORDS.get(lang)
        return lang if own is None or own & set(words) else None
    if not is_preview(current) or code not in ("en-IN", "hi-IN"):
        return None
    detected = detect(transcript)
    if len(content_words(transcript)) < 3:
        return None
    if code == "en-IN":
        latin = set(re.findall(r"[a-z']+", transcript.lower()))
        english = detected is ReplyLanguage.ENGLISH and bool(latin & _ENGLISH_GRAMMAR)
        return ReplyLanguage.ENGLISH if english else None
    near = current in _OWN_WORDS
    hindi = sounds_hindi(transcript) if near else bool(set(words) & HINDI_GRAMMAR)
    return (detected or ReplyLanguage.HINDI) if hindi else None


def written_language(text: str) -> str | None:
    """For typed lines (chat and evals): the code the speech service would have named, read from
    the script and, for Marathi, the words."""
    for lang, p in PREVIEW.items():
        if p.chars and re.search(f"[{p.chars}]", text):
            return lang.value
    if len(_OWN_WORDS[ReplyLanguage.MARATHI] & set(_TOKEN.findall(text))) >= 2:
        return ReplyLanguage.MARATHI.value
    return ReplyLanguage.ENGLISH.value if detect(text) is ReplyLanguage.ENGLISH else None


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


# "₹6.75%", and marks nobody can say ("।_rates"): one reply each in 1,500 (26 Dec 2026)
_RUPEE_PERCENT = re.compile(r"₹\s*(?=[\d.,]+\s*%)")
_MARKS = re.compile(r"[_*`]+")
# "bete, मैं आपको deposits team से connect कर सकती हूँ" (C14, 26 Dec 2026): a bank does not call its
# caller "son". Only as a form of address: "आपके भाई" stays.
_TOO_FAMILIAR = re.compile(
    r"(^|[।.?!]\s+)(?:bete|beta|beti|bhai|bhaiya|yaar|dear|बेटे|बेटा|बेटी|भाई|भैया|यार)\s*,\s*", re.I
)
# A Gujarati or Marathi "note" left alone after the end of a Hindi answer (26 Dec 2026).
_LONE_NOTE = re.compile(r"(?<![\u0900-\u0963])नों[धद](?![\u0900-\u0963])[:.।]?\s*$")
# The offer of a person, in English at the end of a Hindi answer: 3 replies in 326 when a whole
# section of questions was asked in one call.
_TEAM_IN_ENGLISH = re.compile(
    r"\bI can (?:also )?connect you (?:to|with) (?:an? |the |our )?([a-z ]+?)[.?!]*(?=\s*$)", re.I
)


# "मैं आपको colleague से connect कर सकती हूँ" (AU-20261229-011525): callers know "team".
_COLLEAGUE = tuple(
    (re.compile(pattern, re.I), team)
    for pattern, team in (
        (
            r"(?:(?:किसी|एक|हमारे|अपने)\s+)*(?:colleagues?\b|सहकर्मी)(?=\s+(?:से|को|के|की|का|ने))",
            "अपनी team",
        ),
        (r"\b(?:(?:an?|any|another|our|my|one of (?:our|my))\s+)+colleagues?\b", "our team"),
        (r"\bcolleagues?\b|सहकर्मी", "team"),
    )
)
# "...call किया था।-यदि आप चाहें", in the same call.
_STRAY_DASH = re.compile(r"(^|[।.?!])\s*[-\u2013\u2014]+\s*(?=[^\d\s])")


def _team_in_hindi(m: re.Match[str]) -> str:
    whom = "अपनी team" if m[1] in ("colleague", "team") else m[1].replace("colleague", "team")
    return f"मैं आपको {whom} से जोड़ सकती हूँ।"


class LanguageTracker:
    def __init__(self, initial: ReplyLanguage = ReplyLanguage.HINGLISH) -> None:
        self.current = initial
        self.switches = 0
        self.seen: set[str] = set()  # reply languages used on this call, for the record
        self.spoke_hindi = False  # the caller has said something in Hindi on this call
        if is_preview(initial):
            self.seen.add(initial.value)

    def observe(self, transcript: str, heard: ReplyLanguage | None = None) -> bool:
        """Update from a caller utterance. Returns True when the reply language changed. `heard`
        is another language they were heard speaking; one they ask for by name comes first."""
        asked = requested(transcript, self.current)
        if asked is not None or heard is not None:
            new = asked or heard
        elif is_preview(self.current):
            # Left on request, or when the caller is plainly speaking Hindi again (live call,
            # 24 Dec: Hindi questions were answered in Telugu because they arrived in its script).
            if not sounds_hindi(transcript):
                return False
            new = ReplyLanguage.HINDI
        else:
            detected = detect(transcript)
            if _refused(transcript, ReplyLanguage.HINDI):
                detected, transcript = ReplyLanguage.ENGLISH, "this caller refused Hindi"
            hindi = detected in (ReplyLanguage.HINDI, ReplyLanguage.HINGLISH)
            self.spoke_hindi |= hindi and bool(content_words(transcript))
            if (
                detected is ReplyLanguage.ENGLISH
                and self.spoke_hindi
                and (self.current is not ReplyLanguage.ENGLISH)
            ):
                # A Hindi speaker names banking things in English: "last five transactions",
                # "credit card statement". Only an English sentence moves the call.
                spoken = set(re.findall(r"[a-z']+", transcript.lower()))
                if not spoken & _ENGLISH_GRAMMAR:
                    return False
            said = content_words(transcript)
            if detected is ReplyLanguage.ENGLISH:
                # "अह जीत, bye bye, thank you": no English in it but a goodbye (26 Dec 2026).
                said = [w for w in said if w.isascii()]
            substantive = len(_WORD.findall(transcript)) >= 3 and len(said) >= 2
            if detected is None or not substantive:
                return False
            new = detected
        self.seen.add(new.value)
        if new != self.current:
            self.current = new
            self.switches += 1
            return True
        return False

    def check_reply(self, sentence: str) -> str:
        """How a sentence the LLM wrote fits the call's language: "fits"; "moved", when it
        announces the change in the new language ("Yes, I can continue in English"), so the
        caller asked in words we did not catch, and the call now follows; or "strayed"."""
        if not is_preview(self.current):
            return "fits"
        written = _left_language(sentence, self.current)
        if written is None:
            return "fits"
        if any(lang is written for _, _, lang in _mentions(sentence)):
            self.current = written
            self.seen.add(written.value)
            self.switches += 1
            return "moved"
        return "strayed"

    def in_reply_script(self, transcript: str) -> str:
        """The caller's words as they should be shown and passed on. Once the call is back in
        Hindi, a line still written in the old language's script is moved to Devanagari."""
        return transcript if is_preview(self.current) else to_devanagari(transcript)

    def reply_text(self, sentence: str) -> str:
        """The LLM's own words, put right before they are spoken: the script of the call, no
        rupee sign on a percentage, no stray marks, no English offer in a Hindi call."""
        if self.current in (ReplyLanguage.HINDI, ReplyLanguage.HINGLISH):
            sentence = _LONE_NOTE.sub("", _TEAM_IN_ENGLISH.sub(_team_in_hindi, sentence))
        for pattern, team in _COLLEAGUE:
            sentence = pattern.sub(team, sentence)
        sentence = re.sub(r"^(\s*)our team", r"\1Our team", sentence)
        sentence = _STRAY_DASH.sub(r"\1 ", sentence)
        sentence = _TOO_FAMILIAR.sub(r"\1", sentence)
        return _MARKS.sub(" ", _RUPEE_PERCENT.sub("", self.in_reply_script(sentence)))

    @property
    def note(self) -> str:
        return NOTES[self.current]

    @property
    def preview(self) -> Preview | None:
        return PREVIEW.get(self.current)
