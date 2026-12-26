"""Finding figures in text: amounts, rates, counts and dates, in a canonical form.

Canonical numbers drop grouping, currency and trailing zeros: '₹2,05,023.50' -> '205023.5',
'7.25%' -> '7.25'. Dates become ISO: '27 May 2027' or '27 मई 2027' -> '2027-05-27'.
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from aus_shared.formatting import ascii_digits

MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7,
    "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9,
    "sept": 9, "oct": 10, "nov": 11, "dec": 12,
    "जनवरी": 1, "फ़रवरी": 2, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6,
    "जुलाई": 7, "अगस्त": 8, "सितंबर": 9, "सितम्बर": 9, "अक्टूबर": 10, "नवंबर": 11,
    "नवम्बर": 11, "दिसंबर": 12, "दिसम्बर": 12,
}  # fmt: skip
# The same in the preview languages, January to December; "/" separates two spellings.
NATIVE_MONTHS = (
    "जानेवारी फेब्रुवारी मार्च एप्रिल मे जून जुलै ऑगस्ट सप्टेंबर ऑक्टोबर नोव्हेंबर डिसेंबर",
    "ਜਨਵਰੀ ਫਰਵਰੀ/ਫ਼ਰਵਰੀ ਮਾਰਚ ਅਪ੍ਰੈਲ ਮਈ ਜੂਨ ਜੁਲਾਈ ਅਗਸਤ ਸਤੰਬਰ ਅਕਤੂਬਰ ਨਵੰਬਰ ਦਸੰਬਰ",
    "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்",
    "జనవరి ఫిబ్రవరి మార్చి ఏప్రిల్ మే జూన్ జూలై/జులై ఆగస్టు/ఆగస్ట్ సెప్టెంబర్/సెప్టెంబరు అక్టోబర్/అక్టోబరు "
    "నవంబర్/నవంబరు డిసెంబర్/డిసెంబరు",
    "জানুয়ারি/জানুয়ারী ফেব্রুয়ারি/ফেব্রুয়ারী মার্চ এপ্রিল মে জুন জুলাই আগস্ট/অগাস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর",
    "જાન્યુઆરી ફેબ્રુઆરી માર્ચ એપ્રિલ મે જૂન જુલાઈ ઓગસ્ટ/ઑગસ્ટ સપ્ટેમ્બર ઓક્ટોબર/ઑક્ટોબર નવેમ્બર ડિસેમ્બર",
    "ಜನವರಿ ಫೆಬ್ರವರಿ ಮಾರ್ಚ್ ಏಪ್ರಿಲ್ ಮೇ ಜೂನ್ ಜುಲೈ ಆಗಸ್ಟ್ ಸೆಪ್ಟೆಂಬರ್ ಅಕ್ಟೋಬರ್ ನವೆಂಬರ್ ಡಿಸೆಂಬರ್",
)
MONTHS |= {
    name: number
    for language in NATIVE_MONTHS
    for number, names in enumerate(language.split(), start=1)
    for name in names.split("/")
}
_MONTH_ALT = "|".join(sorted(map(re.escape, MONTHS), key=len, reverse=True))
_DATE_DMY = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_ALT})\.?,?\s+(\d{{4}})", re.I)
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def canonical(value: str | Decimal | int | float) -> str:
    """'2,05,023.50' -> '205023.5'; '7.250' -> '7.25'; '500000.00' -> '500000'."""
    text = str(value).replace(",", "").replace("₹", "").strip()
    try:
        d = Decimal(text)
    except InvalidOperation:
        return text
    d = d.normalize()
    s = format(d, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def find_dates(text: str) -> tuple[set[str], str]:
    """ISO dates in the text, and the text with those dates removed."""
    t = ascii_digits(text)
    found: set[str] = set()

    def dmy(m: re.Match) -> str:
        try:
            d = date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
            found.add(d.isoformat())
        except (ValueError, KeyError):
            return m.group()
        return " "

    def iso(m: re.Match) -> str:
        found.add(m.group())
        return " "

    t = _DATE_DMY.sub(dmy, t)
    t = _DATE_ISO.sub(iso, t)
    return found, t


def find_numbers(text: str) -> set[str]:
    """Canonical numbers in text that is already free of dates."""
    t = ascii_digits(text)
    return {canonical(m.group()) for m in _NUMBER.finditer(t)}


_UNIT = re.compile(
    r"(\d+(?:\.\d+)?)\s*(lakh|lac|लाख|crore|cr|करोड़|thousand|hazaar|हज़ार|हजार)", re.I
)
_UNIT_VALUE = {"lakh": 10**5, "lac": 10**5, "लाख": 10**5, "crore": 10**7, "cr": 10**7,
               "करोड़": 10**7, "thousand": 10**3, "hazaar": 10**3, "हज़ार": 10**3,
               "हजार": 10**3}  # fmt: skip


def unit_values(text: str) -> set[str]:
    """'1 lakh' -> '100000', '1.5 lakh' -> '150000', '2 crore' -> '20000000'."""
    t = ascii_digits(text)
    return {canonical(Decimal(m.group(1)) * _UNIT_VALUE[m.group(2).lower()])
            for m in _UNIT.finditer(t)}  # fmt: skip


def figures_with_units(text: str) -> set[str]:
    """Every figure a passage supports: the numerals and their lakh/crore values."""
    _, rest = find_dates(text)
    return find_numbers(rest) | unit_values(rest)


def figures(text: str) -> tuple[set[str], set[str]]:
    """(numbers, dates) mentioned in the text."""
    dates, rest = find_dates(text)
    return find_numbers(rest), dates
