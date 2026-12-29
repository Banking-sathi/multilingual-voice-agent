"""Acronyms and names respelled for the speech engine only.

All-caps abbreviations are a common text-to-speech slip: "AU" can come out as "aw", "EMI" as
"emmy". A name can go wrong too: see `SOUNDS_LIKE`. Pipecat applies this to the synthesis request
alone; the caller's transcript, the console and the LLM's history keep the text as written. A
Sarvam pronunciation dictionary (SARVAM_TTS_DICT_ID) replaces this when one is configured.
"""

import re
from dataclasses import dataclass

SPELLED = ("AU", "EMI", "ATM", "UPI", "KYC", "FD", "NEFT", "IMPS", "RTGS", "OTP", "CVV", "SMS")
# Card names the voice says wrongly. "Altura" was heard as "Altitude", "Altude" or "Altio" in every
# language but English; spelled this way it is right in eight languages of nine (26 Dec 2026).
SOUNDS_LIKE = {"altura": "अल्टुरा"}
# Written forms a voice reads badly, seen in our own answers (29 Dec 2026). The last four digits
# of a card or deposit are said one by one: "7824" is not "seven thousand eight hundred".
_ENDING = re.compile(
    r"(?<=\bending )\d{4}\b|(?<=\bending in )\d{4}\b"
    r"|(?<![\d,.₹])\d{4}(?=\s+(?:पर|par|से|में)\s+(?:ख़त्म|खत्म|समाप्त|khatm))"
    r"|(?<![\d,.₹])(?!20\d\d)\d{4}(?=\s+(?:वाला|वाले|वाली)\s)"
)
_PER_YEAR = re.compile(r"\bp\.\s?a\.?(?=\W|$)", re.I)
_PLUS = re.compile(r"(?<=[A-Za-z])\+(?!\w)")  # Zenith+
_EITHER = re.compile(
    r"(?<=[A-Za-z\u0900-\u0963\u0980-\u0d7f])/(?=[A-Za-z\u0900-\u0963\u0980-\u0d7f])"
)  # family/group
_HINDI = re.compile(r"[\u0905-\u0939]")
# Most short forms (NRE, NRO, NRI, FCNR, BSBDA, GST, POS, IFSC, TDS and others) the voice spells
# out by itself: 30 were spoken in Hindi and English and written down again on 29 Dec 2026. "PIN"
# is a word and was spelled; "EMIs" in Hindi became "E M I zed", and Hindi has no such plural. In
# English it was "E M I S", and right as "E M I's". "FCNR (B)" was read with its brackets: "left
# parenthesis B right parenthesis".
_PIN = re.compile(r"(?<![A-Za-z0-9])PIN(?![A-Za-z0-9])")
_BRACKETS = re.compile(r"\s*\(([^()]*)\)(?=(\s*[,.।?!;:])?)")
_PLURAL = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2,5})s(?![A-Za-z0-9])")
MONEY = {"USD": "US dollar", "EUR": "euro", "GBP": "pound", "CAD": "Canadian dollar"}
_MONEY = re.compile(
    rf"(?<![A-Za-z0-9])({'|'.join(MONEY)})(?![A-Za-z0-9])"
    r"(?:\s+(\d+(?:,\d+)*(?:\.\d+)?(?:\s+(?:lakh|crore|million|thousand))?))?(?=(\s+[A-Za-z]+)?)"
)
# A reference number is 12 digits after "AUC". The voice reads it digit by digit by itself, and a
# phone number and "0101" too (heard in Hindi, 29 Dec 2026); in groups they can be written down.
_REFERENCE = re.compile(r"\bAUC(\d{4})(\d{4})(\d{4})\b")
_PHONE = re.compile(  # "1800-1200-1200", "+91-1417141000", "9876543210"
    r"(?<![\w.,₹-])\+?(?:\d{2,5}(?:-\d{2,10}){1,3}|\d{10,12}|(?<=\+)\d{2}(?: \d{2,5}){2,3})"
    r"(?![\w-]|[.,]\d)"
)
_CODE = re.compile(r"\b([A-Z]{2,})-(\d{4,})\b")  # ARN-124591
_ZERO_FIRST = re.compile(r"(?<![\w.,₹-])0\d{2,4}(?![\w-]|[.,]\d)")  # the AU 0101 app
_MAIL = re.compile(r"\b([\w.-]+)@([\w-]+(?:\.[\w-]+)+)")
_MAIL_WORDS = {
    "nriservices": "N R I services", "customercare": "customer care", "aubank": "A U bank",
    "nritaxadvisory": "N R I tax advisory",
}  # fmt: skip
_RANGE = re.compile(r"(?<![\w.,₹-])(\d{1,3}%?) ?[–-] ?(\d{1,3}%?)(?![\w-]|[.,]\d)")
_ALWAYS_OPEN = re.compile(r"\b24 ?[x×*/] ?7\b", re.I)
# Right on paper, stiff on the phone: the voice said "छह दशमलव तीन पाँच" for 6.35%, "two point five
# rupees" for ₹2.50 and "एक दशमलव पाँच करोड़" for ₹1.5 crore (29 Dec 2026).
_RATE = re.compile(r"(?<![\d.,₹])(\d+)\.(\d+)%")
_PAISE = re.compile(r"₹(\d[\d,]*)\.(\d\d?)(?![\d%]|\s?(?:crore|lakh|करोड़|लाख|कोटी))")
_AND_A_HALF = re.compile(r"₹([12])\.50?\s?(crore|lakh|करोड़|लाख)(?:\s+(?:रुपये|रुपए|rupees))?")
_MARATHI = re.compile(r"आहे|आणि|साठी|तुम्ह|तुमच|किंवा|नाही|शकते|माझ|करा(?![\u0900-\u0963])|मध्ये")


@dataclass(frozen=True)
class Joins:
    """The small words we put in when a sign is said aloud."""

    to: str
    and_: str
    or_: str
    then: str
    always: str
    paise: str


_ENGLISH = Joins("to", "and", "or", "then", "24 hours, 7 days a week", "paise")
_HINDI_JOINS = Joins("से", "और", "या", "फिर", "24 घंटे, सातों दिन", "पैसे")
_MARATHI_JOINS = Joins("ते", "आणि", "किंवा", "मग", "24 तास, सातही दिवस", "पैसे")
# By script. Until 29 Dec 2026 these five got the English words, and Marathi the Hindi ones.
# Written by us, not checked by native speakers.
_BY_SCRIPT = (
    (re.compile("[\u0a00-\u0a7f]"), Joins("ਤੋਂ", "ਅਤੇ", "ਜਾਂ", "ਫਿਰ", "24 ਘੰਟੇ, ਸੱਤੇ ਦਿਨ", "ਪੈਸੇ")),
    (
        re.compile("[\u0b80-\u0bff]"),
        Joins("முதல்", "மற்றும்", "அல்லது", "பிறகு", "24 மணி நேரமும், ஏழு நாட்களும்", "பைசா"),
    ),
    (
        re.compile("[\u0c00-\u0c7f]"),
        Joins("నుంచి", "మరియు", "లేదా", "తర్వాత", "24 గంటలూ, ఏడు రోజులూ", "పైసలు"),
    ),
    (re.compile("[\u0980-\u09ff]"), Joins("থেকে", "আর", "বা", "তারপর", "24 ঘণ্টা, সাত দিনই", "পয়সা")),
    (re.compile("[\u0a80-\u0aff]"), Joins("થી", "અને", "અથવા", "પછી", "24 કલાક, સાતેય દિવસ", "પૈસા")),
    (re.compile("[\u0c80-\u0cff]"), Joins("ರಿಂದ", "ಮತ್ತು", "ಅಥವಾ", "ನಂತರ", "24 ಗಂಟೆ, ಏಳೂ ದಿನ", "ಪೈಸೆ")),
)


def _joins(text: str) -> Joins:
    for script, words in _BY_SCRIPT:
        if script.search(text):
            return words
    if not _HINDI.search(text):
        return _ENGLISH
    return _MARATHI_JOINS if _MARATHI.search(text) else _HINDI_JOINS


_NAME = re.compile(rf"(?<![A-Za-z0-9])({'|'.join(SOUNDS_LIKE)})(?![A-Za-z0-9])", re.I)
_ACRONYM = re.compile(rf"(?<![A-Za-z0-9])({'|'.join(SPELLED)})(?![A-Za-z0-9])")


def spell_acronyms(text: str) -> str:
    return _ACRONYM.sub(lambda m: " ".join(m.group(1)), text)


def respell_names(text: str) -> str:
    return _NAME.sub(lambda m: SOUNDS_LIKE[m.group(1).lower()], text)


def _money(text: str, hindi: bool) -> str:
    def said(m: re.Match[str]) -> str:
        code, amount, following = m.groups()
        # "a 2-year USD FCNR deposit": before a noun it stays single
        noun = not amount and following and following.strip() not in {"or", "and", "for", "is"}
        name = MONEY[code] + ("" if hindi or noun else "s")
        return f"{amount} {name}" if amount else name

    return _MONEY.sub(said, text)


def _no_brackets(m: re.Match[str]) -> str:
    inside, stop = m.group(1).strip(), m.group(2)
    if len(inside) <= 5:  # "(B)", "(POS)"
        return f" {inside}" if inside else ""
    return f", {inside}" + ("" if stop else ",")


def _one_by_one(m: re.Match[str]) -> str:
    """A phone number in groups a listener can write down."""
    number = m.group()
    if sum(c.isdigit() for c in number) < 10:
        return number
    groups = []
    for part in re.findall(r"\d+", number):
        size = 5 if len(part) >= 10 else 4
        groups += [" ".join(part[i : i + size]) for i in range(0, len(part), size)]
    return ("plus " if number[0] == "+" else "") + ", ".join(groups)


def _mail(m: re.Match[str]) -> str:
    name, *rest = (_MAIL_WORDS.get(p, p) for p in [m[1], *m[2].split(".")])
    return f"{name} at " + " dot ".join(rest)


def _rates_and_amounts(text: str, hindi: bool) -> str:
    marathi, join = bool(_MARATHI.search(text)), _joins(text)

    def rate(m: re.Match[str]) -> str:
        after = m[2].rstrip("0")
        if not after:
            return f"{m[1]}%"
        return f"{m[1]} point {' '.join(after)} percent" if hindi else f"{m[1]}.{after}%"

    def paise(m: re.Match[str]) -> str:
        rupees, coins = m[1], int(m[2].ljust(2, "0"))
        said = f"{coins} {join.paise}"
        if not coins:
            return f"₹{rupees}"
        return said if rupees == "0" else f"₹{rupees} {join.and_} {said}"

    def half(m: re.Match[str]) -> str:
        unit = {"crore": "करोड़", "lakh": "लाख"}.get(m[2], m[2])
        return f"{'डेढ़' if m[1] == '1' else 'ढाई'} {unit} रुपये"

    if hindi and not marathi:
        text = _AND_A_HALF.sub(half, text)
    return _PAISE.sub(paise, _RATE.sub(rate, text))


def _for_the_ear(text: str, hindi: bool) -> str:
    """Signs and numbers that are written for the eye (scan of 9,393 replies, 29 Dec 2026)."""
    join = _joins(text)
    text = _REFERENCE.sub(lambda m: "A U C, " + ", ".join(" ".join(g) for g in m.groups()), text)
    text = _PHONE.sub(_one_by_one, _MAIL.sub(_mail, text))
    text = _CODE.sub(lambda m: f"{m[1]} " + " ".join(m[2]), text)
    text = _ZERO_FIRST.sub(lambda m: " ".join(m.group()), text)
    text = _ALWAYS_OPEN.sub(join.always, text)
    text = _RANGE.sub(rf"\1 {join.to} \2", text)
    text = re.sub(r"\s+>\s+", f", {join.then} ", text)
    text = re.sub(r"\s&\s", f" {join.and_} ", text)
    text = re.sub(r"₹(?=\d+(?:\.\d+)?%)|\*\*|[•`]", "", text)
    text = re.sub(r"\bNxt\b", "Next", re.sub(r"\bRs\.? ?(?=\d)", "₹", text))
    return _rates_and_amounts(text, hindi)


def as_spoken(text: str) -> str:
    hindi = bool(_HINDI.search(text))
    text = _BRACKETS.sub(_no_brackets, _for_the_ear(text, hindi))
    text = _PIN.sub("pin", _money(_ENDING.sub(lambda m: " ".join(m.group()), text), hindi))
    text = _PLURAL.sub(lambda m: m[1] if hindi else " ".join(m[1]) + "'s", text)
    text = _PLUS.sub(" Plus", _PER_YEAR.sub("per year", text))
    return _EITHER.sub(f" {_joins(text).or_} ", text)


async def spell_acronyms_transform(text: str, text_type: str) -> str:
    return respell_names(spell_acronyms(as_spoken(text)))
