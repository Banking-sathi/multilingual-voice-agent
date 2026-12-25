"""Redaction of caller input, before the LLM, the transcript or any log sees it.

- An OTP, PIN, CVV or password said aloud: the digits become [redacted].
- Digits in any Indian script are read as 0-9 first, so these rules hold in every language.
- Any run of 9 or more digits, even spoken in groups ("4321 0987 6543 2109"): kept as
  "number ending 2109", so the agent can still tell which product is meant.
- A date of birth said aloud ("DOB 23 April 1987"): [redacted date].
- A PAN, passport number, e-mail or UPI address: [id hidden]. This line needs none of them.
- strict=True, while the caller is asked for keypad entry (verification or a one-time code):
  every run of 4 to 8 digits and every date, because whatever they say then is likely the
  answer itself (security review, 22 Dec 2026).
"""

import re
from dataclasses import dataclass, field

from aus_agent.safety.numbers import NATIVE_MONTHS, ascii_digits

SECRET_WORDS = (
    r"otp|o\.t\.p|one[- ]time (?:code|password)|pin|m-?pin|upi pin|cvv|cvc|password|passcode"
    r"|(?:verification |security |sms )?code"
    r"|ओटीपी|पिन|पासवर्ड|सीवीवी|कोड"
    # 'OTP' written in the preview languages' scripts (Gurmukhi, Gujarati, Bengali, Tamil,
    # Telugu, Kannada). Marathi uses the Devanagari forms above.
    r"|ਓਟੀਪੀ|ઓટીપી|ওটিপি|ஓடிபி|ఓటీపీ|ఓటిపి|ಒಟಿಪಿ|ಓಟಿಪಿ"
)
# A secret word followed (within a few words) by a digit sequence of 3 to 8 digits.
# Lookarounds instead of \b: word boundaries are unreliable next to Devanagari vowel signs.
SECRET_WORD = rf"(?<![A-Za-z])(?:{SECRET_WORDS})(?![A-Za-z])"
_SECRET = re.compile(
    rf"(?P<word>{SECRET_WORD})(?P<gap>[^\d]{{0,25}}?)(?P<digits>\d(?:[\s-]?\d){{2,7}})",
    re.IGNORECASE,
)
# The same, with the word after the digits: "482913 is my OTP".
_SECRET_AFTER = re.compile(
    rf"(?P<digits>\d(?:[\s-]?\d){{2,7}})(?P<gap>[^\d]{{0,25}}?)(?P<word>{SECRET_WORD})",
    re.IGNORECASE,
)
# Digits said as words ("four eight two one", "चार आठ दो एक"), only next to a secret word: "one
# more" or "do din" elsewhere are ordinary speech. Speech-to-text normally writes numerals.
_DIGIT_WORD = (
    r"(?:zero|one|two|three|four|five|six|seven|eight|nine|double|triple"
    r"|shunya|ek|do|teen|char|chaar|paanch|panch|chhe|chhah|saat|aath|nau"
    r"|शून्य|ज़ीरो|जीरो|एक|दो|तीन|चार|पांच|पाँच|छह|छः|छे|सात|आठ|नौ|दोन|पाच|सहा|नऊ"
    # Punjabi, Gujarati, Bengali, Tamil, Telugu, Kannada
    r"|ਸਿਫ਼ਰ|ਜ਼ੀਰੋ|ਇੱਕ|ਦੋ|ਤਿੰਨ|ਚਾਰ|ਪੰਜ|ਛੇ|ਸੱਤ|ਅੱਠ|ਨੌਂ|ਨੌ"
    r"|શૂન્ય|એક|બે|ત્રણ|ચાર|પાંચ|સાત|આઠ|નવ|છ"
    r"|শূন্য|এক|দুই|তিন|চার|পাঁচ|ছয়|ছয়|সাত|আট|নয়|নয়"
    r"|பூஜ்யம்|பூஜ்ஜியம்|ஒன்று|ஒன்னு|இரண்டு|ரெண்டு|மூன்று|மூணு|நான்கு|நாலு|ஐந்து|அஞ்சு|ஆறு|ஏழு|எட்டு|ஒன்பது"
    r"|సున్నా|ఒకటి|రెండు|మూడు|నాలుగు|ఐదు|ఆరు|ఏడు|ఎనిమిది|తొమ్మిది"
    r"|ಸೊನ್ನೆ|ಒಂದು|ಎರಡು|ಮೂರು|ನಾಲ್ಕು|ಐದು|ಆರು|ಏಳು|ಎಂಟು|ಒಂಬತ್ತು|\d)"
)
_WORDED = rf"{_DIGIT_WORD}(?:[\s,-]+{_DIGIT_WORD}){{2,}}(?![\w\u0900-\u0dff])"
_SECRET_WORDED = re.compile(
    rf"(?P<word>{SECRET_WORD})(?P<gap>[^\d]{{0,25}}?\s){_WORDED}", re.IGNORECASE
)
# The speech model may end a line after "my OTP is" and send the digits as the next one.
ENDS_ON_SECRET = re.compile(rf"{SECRET_WORD}[^\d]{{0,15}}$", re.I)
# Digit groups that together make 9+ digits, also in fours with commas: card and account numbers.
_LONG = re.compile(r"\d(?:[\s-]?\d){8,}|\d{4}(?:[\s,.-]+\d{4}){2,3}(?!\d)")
# A postal code is not a PIN: "pin code 302022".
_POSTAL = re.compile(r"(?:\bpin\s?code\b|पिन\s?कोड)[^\d]{0,20}\d{3}\s?\d{3}(?!\d)", re.I)
# Identity numbers nobody needs on this line: PAN, passport, e-mail and UPI addresses.
_IDENTITY = re.compile(
    r"(?<![A-Za-z0-9])(?:[A-Za-z]{5}\s?\d{4}\s?[A-Za-z]|[A-Za-z]\d{7})(?![A-Za-z0-9])"
    r"|[\w.+-]+@[\w-]+(?:\.[\w-]+)*"
)
_MONTHS = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
    r"|जनवरी|फ़रवरी|फरवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|सितम्बर|अक्टूबर|अक्तूबर"
    r"|नवंबर|नवम्बर|दिसंबर|दिसम्बर|"
) + "|".join(re.split(r"[ /]", " ".join(NATIVE_MONTHS)))
# "23 April 1987", "23rd of April, 87", "23/04/1987", "23-4-87", "April 23 1987".
_DATE = re.compile(
    rf"\d{{1,2}}\s*(?:st|nd|rd|th)?\s*(?:of\s+)?(?:{_MONTHS})[\s,]*\d{{2,4}}"
    rf"|(?:{_MONTHS})\s+\d{{1,2}}(?:st|nd|rd|th)?[\s,]+\d{{2,4}}"
    rf"|\d{{4}}[\s,]*(?:{_MONTHS})\s+\d{{1,2}}"  # the year first, as in Tamil
    r"|\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{2,4}",
    re.IGNORECASE,
)
_BIRTH = re.compile(
    r"(?<![A-Za-z])(?:dob|d\.o\.b|birth|born|janm|janam|paida|जन्म|जनम|पैदा"
    r"|ਜਨਮ|જન્મ|জন্ম|பிறந்த|பிறப்பு|పుట్టిన|జన్మ|ಹುಟ್ಟಿದ|ಜನ್ಮ)(?![A-Za-z])",
    re.IGNORECASE,
)
# Strict mode: any 4 to 8 digits, spoken in groups or one by one ("4 8 2 1", "23 04 1987").
_CODE_LIKE = re.compile(r"(?<!\d)\d(?:[\s/.-]?\d){3,7}(?!\d)")
_EIGHT_DIGITS = re.compile(r"(?<!\d)\d(?:\s?\d){7}(?!\d)")  # "date of birth 23041987"


@dataclass
class Redaction:
    text: str
    secrets: int = 0
    long_numbers: int = 0
    kinds: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.secrets or self.long_numbers)


def redact(text: str, strict: bool = False) -> Redaction:
    out = ascii_digits(text)
    result = Redaction(text=out)

    def secret(m: re.Match) -> str:
        result.secrets += 1
        result.kinds.append(m.group("word").lower())
        return f"{m.group('word')}{m.group('gap')}[redacted]"

    def secret_after(m: re.Match) -> str:
        result.secrets += 1
        result.kinds.append(m.group("word").lower())
        return f"[redacted]{m.group('gap')}{m.group('word')}"

    def date(m: re.Match) -> str:
        result.secrets += 1
        result.kinds.append("date")
        return "[redacted date]"

    def worded(m: re.Match) -> str:
        result.secrets += 1
        result.kinds.append(m.group("word").lower())
        return f"{m.group('word')}{m.group('gap')}[redacted]"

    def identity(m: re.Match) -> str:
        result.secrets += 1
        result.kinds.append("identity")
        return "[id hidden]"

    postal = not strict and _POSTAL.search(out)
    if not postal:
        out = _SECRET.sub(secret, out)
        out = _SECRET_AFTER.sub(secret_after, out)
        out = _SECRET_WORDED.sub(worded, out)
    out = _IDENTITY.sub(identity, out)
    if strict or _BIRTH.search(out):
        out = _DATE.sub(date, out)
        out = _EIGHT_DIGITS.sub(date, out)
    if strict:

        def code(m: re.Match) -> str:
            result.secrets += 1
            result.kinds.append("code")
            return "[redacted]"

        out = _CODE_LIKE.sub(code, out)

    def long_number(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group())
        result.long_numbers += 1
        return f"[number ending {digits[-4:]}]"

    out = _LONG.sub(long_number, out)
    result.text = out
    return result
