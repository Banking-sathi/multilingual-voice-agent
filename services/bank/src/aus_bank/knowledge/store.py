"""Approved content, loaded from kb/built/ at startup.

- `lookup_rates` answers figure questions from the rates table (the only source of figures)
- `search` is a small keyword search over passages; the whole knowledge base also sits in the
  agent's cached prompt (decision 46), so this tool is a fallback and an audit aid
"""

import csv
import json
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from aus_bank.config import REPO_ROOT
from aus_shared.formatting import ascii_digits, format_inr

KB_BUILT = REPO_ROOT / "kb" / "built"

# Caller words -> rates-table product. The longest matching phrase wins, so
# "tax saver fd" is not read as "fd".
PRODUCT_ALIASES: dict[str, tuple[str, ...]] = {
    "Fixed deposit": ("fixed deposit", "fd", "term deposit", "सावधि जमा", "एफडी", "sawadhi"),
    "Planet First Green Fixed Deposit": ("planet first",),
    "Non-callable fixed deposit": ("non-callable", "non callable", "noncallable"),
    "NRI fixed deposit": ("nri deposit", "nre deposit", "nro deposit", "nri term deposit"),
    "FCNR deposit": ("fcnr", "foreign currency deposit", "एफसीएनआर"),
    "Savings account": ("savings account", "savings", "saving account", "bachat", "बचत खाता"),
    "Minimum balance": ("minimum balance", "min balance", "amb", "average monthly balance",
                        "monthly balance", "balance maintain", "न्यूनतम"),
    "Home loan": ("home loan", "housing loan", "ghar", "होम लोन"),
    "Loan against property": ("loan against property", "property loan", "lap"),
    "Car loan": ("car loan", "car", "auto loan", "four-wheeler", "four wheeler"),
    "Two-wheeler loan": ("two-wheeler", "two wheeler", "bike loan", "scooter"),
    "Three-wheeler loan": ("three-wheeler", "three wheeler", "auto rickshaw"),
    "Tractor loan": ("tractor", "farm equipment"),
    "Commercial vehicle loan": ("commercial vehicle", "construction equipment"),
    "Personal loan": ("personal loan", "personal"),
    "Consumer durable loan": ("consumer durable", "consumer loan"),
    "Gold loan": ("gold loan", "sona", "gold jewellery loan"),
    "Education loan": ("education loan", "educational loan", "student loan"),
    "Business loan": ("business loan", "business", "msme"),
    "Micro business loan": ("micro business", "mbl"),
    "Commercial banking loan": ("commercial banking", "agri banking", "business banking",
                                "nbfc", "real estate"),
    "Loan processing fee": ("processing fee", "processing fees", "processing charge"),
    "Xpress Loan or SmartLoan on a credit card": ("xpress loan", "smartloan", "smart loan",
                                                  "loan on credit card", "credit card loan"),
    "Debit card annual fee": ("debit card annual fee", "debit card fee", "debit card charge",
                              "debit card"),
    "Debit card replacement": ("card replacement", "replacement card", "new card fee"),
    "Debit card cross-currency markup": ("cross-currency", "cross currency",
                                         "debit card markup", "debit card international"),
    "Credit card annual fee": ("credit card annual fee", "credit card fee", "annual fee",
                               "joining fee", "credit card"),
    "Credit card finance charge": ("finance charge", "credit card interest", "revolving"),
    "Credit card foreign currency markup": ("foreign currency", "forex", "markup",
                                            "international transaction fee"),
    "Credit card late payment fee": ("late payment", "late fee"),
    "Credit card cash advance charge": ("cash advance", "cash withdrawal",
                                       "credit card cash withdrawal"),
    "Credit card overlimit charge": ("overlimit", "over limit", "over-limit"),
    "Credit card payment return charge": ("payment return", "autopay failure", "nach return"),
    "Credit card EMI conversion": ("emi conversion", "convert to emi", "xpress emi",
                                   "instant emi"),
    "Credit card reward redemption fee": ("reward redemption", "redemption", "redeem", "redeeming"),
    "Credit card duplicate statement": ("duplicate statement", "statement copy"),
    "Credit card transfer charge": ("card transfer",),
    "Outstation cheque charge": (
        "outstation cheque", "outstation check", "outstation cheque processing",
    ),
    "NEFT transfer": ("neft",),
    "RTGS transfer": ("rtgs",),
    "IMPS transfer": ("imps",),
    "Cheque book": ("cheque book", "check book", "chequebook", "checkbook"),
    "Cheque return charge": ("cheque return", "cheque bounce", "bounced cheque", "check bounce",
                             "returned cheque", "dishonour", "dishonoured", "bounce"),
    "Duplicate no dues certificate": ("no dues certificate", "no dues", "noc"),
    "Demand draft cancellation": ("demand draft", "draft", "dd"),
    "Locker annual rent": ("locker rent", "locker", "safe deposit"),
}  # fmt: skip

CARD_FEE = "Credit card annual fee"
DEBIT_FEE = "Debit card annual fee"
NEW_DEBIT_CARD = "Debit card replacement"
LOAN_FEE = "Loan processing fee"
XPRESS = "Xpress Loan or SmartLoan on a credit card"
PAYMENT_RETURN = "Credit card payment return charge"
# Names of the card, not of a charge. A charge beats the card it is on, and a card beats the account
# or loan beside it. By length alone, "credit card overlimit fee" got the annual fee and "savings
# account cheque bounce charge" the savings interest (26 Dec 2026).
_ONLY_THE_CARD = {"credit card", "credit card fee", "debit card", "debit card fee",
                  "debit card charge"}  # fmt: skip
# Words that name a debit card's charge only when a debit card is spoken of.
_OF_A_DEBIT_CARD: dict[str, tuple[str, ...]] = {
    "Debit card cross-currency markup": ("foreign", "foreign currency", "forex", "markup",
                                         "international", "abroad", "overseas"),
    "Debit card replacement": ("replacement", "replace", "new", "duplicate", "reissue", "lost",
                               "stolen", "नया", "naya"),
}  # fmt: skip
_OVER_THE_LIMIT = re.compile(
    r"\b(?:exceed\w*|cross\w*|beyond|above|over|more than)\b[\w\s-]{0,24}\blimit\b"
    r"|\blimit\b[\w\s]{0,10}\b(?:exceed\w*|cross\w*)",
)
# What else the sheet says about one card, the most useful first. For a general question.
MORE_ON_A_CARD = {
    CARD_FEE: (
        "Credit card foreign currency markup",
        "Credit card finance charge",
        "Credit card late payment fee",
        "Credit card cash advance charge",
        "Credit card overlimit charge",
        "Credit card payment return charge",
        "Credit card reward redemption fee",
    ),
    DEBIT_FEE: ("Debit card cross-currency markup", "Debit card replacement"),
}

# Asked for by name, but not in the bank's rate sheet. Without this, "tax saver fd" matched
# "fd" and "home loan foreclosure" matched "home loan", so the caller got a real figure for the
# wrong thing. No match means the agent answers from the documents or says it does not know.
GREEN_FD = "Planet First Green Fixed Deposit"
_GREEN_FD = re.compile(
    r"planet[\s-]*(?:first|1st|fast)|\bgreen\b[^.?!।]{0,12}(?:\bfds?\b|deposit)"
    r"|(?:प्लैनेट|प्लेनेट|प्लानेट)\s*(?:फर्स्ट|फ़र्स्ट|फास्ट)|ग्रीन[^.?!।]{0,12}(?:\bfd|एफडी|deposit|डिपॉज)",
    re.IGNORECASE,
)


def names_the_green_fd(text: str | None) -> bool:
    return bool(_GREEN_FD.search(text or ""))


NOT_IN_SHEET = re.compile(
    r"covid|कोविड"  # the COVID Shield Deposit got the ordinary deposit's rates
    r"|tax[\s-]*sav|80\s*c\b|recurring|\brd\b|आवर्ती|foreclos|pre[\s-]?pay|pre[\s-]?clos|part[\s-]pay"
    r"|premature|break(ing)? (the |my )?(fd|deposit)|समय से पहले|तोड़"
    # Review, 26 Dec 2026: "car insurance" got the car loan rate.
    r"|insurance|bima\b|बीमा|इंश्योरेंस|इन्शुरन्स"
    # 26 Dec 2026: the loan against a car is not the car loan, an overdraft is not the business
    # loan, and the sheet's replacement fee is for debit cards.
    r"|loan against (?:a |an |my |the )?(?:car|vehicle|tractor|commercial|construction)|overdraft"
    r"|cash credit|working capital|lease rental|\bterm loan"
    # "TDS on FD interest" was asked for the tenure (l4, 26 Dec 2026).
    r"|\btds\b|टीडीएस|\btax (?:on|deduct)|interest tax|income[\s-]tax|taxable"
    r"|minimum (?:deposit|amount|instal+ment|investment)"
    # Which account gives a discount on the locker rent: the rents were read out (d01).
    r"|\bdiscounts?\b|\bconcession|डिस्काउंट|छूट"
    # Charges other banks list and AU Bank's papers do not. "Vetta" + "rent payment fee" got the
    # annual fee, "home loan legal charges" the interest rate (26 Dec 2026).
    r"|\bpin\b|hotlist|\b(?:atm|transaction|payment)s? declin|\bfuel\b|railway|\bwallet|utility"
    r"|\b(?:rent|education|tuition) (?:fee )?pay|add[\s-]?on card|supplementary|\bupgrad"
    r"|(?<!loan )balance transfer|limit (?:increase|enhance)|valuation|\blegal (?:fee|charge)"
    r"|stamp duty|loan (?:statement|cancel)|\bkeys? (?:loss|lost|replac|missing)|break[\s-]?open"
    r"|\b(?:lost|loss of|new|duplicate|replac\w*) (?:the |a |my )?(?:locker )?keys?\b|locker break",
    re.IGNORECASE,
)
# A loan paid late: the loans document has its overdue interest. The sheet's late fee and cheque
# bounce charge are other things.
_LATE = r"\b(?:late|overdue|penal\w*|bounc\w*|miss\w*|delay\w*|default\w*)\b"
_LATE_LOAN = re.compile(rf"\b(?:loans?|emi)\b.*{_LATE}|{_LATE}.*\b(?:loans?|emi)\b", re.IGNORECASE)
# Words of a question about such a term -> words of the line that gives it.
_IN_THE_DOCUMENTS = (
    (r"foreclos\w*|pre[\s-]?(?:pay|clos)\w*|part[\s-]pay\w*", r"foreclos|prepay"),
    (_LATE, r"overdue|penal"),
    (r"minimum (?:deposit|amount|instal+ment|investment)", r"minimum|\bfrom (?:₹|as low)"),
)
_AUTO_DEBIT = re.compile(r"auto[\s-]?debit", re.IGNORECASE)
_PAYMENT_FAILED = re.compile(
    r"bounc|dishonou?r|\breturn|\bfail|auto[\s-]?(?:pay|debit)|\bnach\b|\becs\b", re.IGNORECASE
)
# The processing fee rows are worded "Car loan (used)", which nobody says.
_FEE_ROW = {
    "Business loan": "Unsecured business loan",
    "Commercial banking loan": "Commercial banking",
}
_FEE_WORDS = re.compile(r"\bprocessing\b|\bfees?\b|\bcharges?\b", re.IGNORECASE)
_USED = re.compile(
    r"\bused\b|\bold\b|second[\s-]?hand|pre[\s-]?owned|puran[aie]|पुरान", re.IGNORECASE
)
_BRAND_NEW = re.compile(r"\bnew\b|\bnay[aie]\b|नई|नए|नया|नयी", re.IGNORECASE)
_NEW_CARD = re.compile(r"replac|re-?issue|duplicate(?! statement)", re.IGNORECASE)
_CASH_OUT = re.compile(r"\bcash\b|withdraw|कैश", re.IGNORECASE)
_FROM_AN_ACCOUNT = re.compile(
    r"\batm\b|एटीएम|other bank|\bbranch|\bdebit\b|\bsavings?\b", re.IGNORECASE
)
_BALANCE_IN_THE_DOCUMENTS = (
    "Current accounts",
    "AU Royale Savings Account for Company Secretaries",
)
# Said of a non-resident. The sheet has its own deposit rates for them; of the other figures, only
# these are theirs too. "NRI home loan" must not get the resident rate.
NRI = re.compile(r"\bnr[eoi]\b|\bfcnr\b|non[\s-]?resident|एनआर[ईओआ]|एफसीएनआर", re.IGNORECASE)
FOR_NRIS = {
    "NRI fixed deposit", "FCNR deposit", "Non-callable fixed deposit", "Savings account",
    "Minimum balance", "Outstation cheque charge", "Demand draft cancellation", "Cheque book",
    "Debit card annual fee", "Debit card cross-currency markup", "Debit card replacement",
}  # fmt: skip
# {"product": "home loan", "variant": "processing fee"}: the variant is what is being asked.
ASKED_AS_VARIANT = {LOAN_FEE, "Minimum balance"}
# "All other AU retail cards: 3.75%". These two are for companies, by their names.
NOT_RETAIL_CARDS = {"Corporate", "AU Purchase"}
SHEET_PRE_CLOSURE = re.compile(r"xpress loan|smart\s?loan", re.IGNORECASE)  # the one it does give

# Card names as speech recognition writes them -> the name in the passages. Found in the
# finale demo (22 Dec 2026): "Vita" and "Janith" found nothing.
MISHEARD = {
    "vita": "vetta", "veta": "vetta", "wetta": "vetta", "vettah": "vetta", "vetaa": "vetta",
    "वीटा": "vetta", "वेटा": "vetta", "वेट्टा": "vetta",
    "janith": "zenith", "jenith": "zenith", "zenit": "zenith", "xenith": "zenith",
    "जेनिथ": "zenith", "जनिथ": "zenith", "ज़ेनिथ": "zenith", "ज़ीनिथ": "zenith",
    "ultura": "altura", "altira": "altura", "अल्टुरा": "altura", "अलटुरा": "altura",
    "लिट": "lit", "इक्सिगो": "ixigo", "ixxigo": "ixigo", "magnify": "magnifi",
    "excite": "xcite", "exite": "xcite", "एक्साइट": "xcite", "cosmo": "kosmo", "कॉस्मो": "kosmo",
    "कोस्मो": "kosmo", "travers": "traverse", "instapay": "insta pay",
    "royal": "royale", "royel": "royale", "रॉयल": "royale", "iv": "ivy",
    # The two card names in the provided customer data.
    "lakshya": "laksya", "laksh": "laksya", "lakshay": "laksya", "लक्ष्य": "laksya",
    "anant": "ananta", "anantha": "ananta", "ananth": "ananta", "अनंत": "ananta",
    "अनंता": "ananta",
    # Non-resident accounts, and the currencies of an FCNR deposit.
    "एनआरई": "nre", "एनआरओ": "nro", "एनआरआई": "nri",
    "dollar": "usd", "dollars": "usd", "pound": "gbp", "pounds": "gbp", "sterling": "gbp",
    "euro": "eur", "euros": "eur", "canadian": "cad", "डॉलर": "usd", "पाउंड": "gbp",
    "यूरो": "eur",
}  # fmt: skip

_NAME_WORD = re.compile(r"[\wऀ-ॿ]+")


def plain_name(text: str) -> str:
    """'Zenith+' and 'zenith plus' are the same card, and 'Vita' is Vetta, however it was said or
    written."""
    text = _NAME_WORD.sub(lambda m: MISHEARD.get(m[0], m[0]), text.lower())
    text = text.replace("+", " plus ").replace("cad usd", "cad")  # "Canadian dollar"
    text = text.replace("abc next", "abc nxt")
    return re.sub(r"\s+", " ", text).strip()


SENIOR = re.compile(r"senior|वरिष्ठ|varishth|60\+|buzurg|बुज़ुर्ग|सीनियर", re.I)


_CASHBACK_CARD = re.compile(r"\bbusiness cash\s?back\b", re.IGNORECASE)  # not a business loan


# Accounts the rate sheet names and no document describes. Only their minimum balance is known.
ONLY_ON_THE_SHEET = ("Ivy", "Eternity", "Student", "AU Lite", "Royale World", "Government Banking")
WITH_AN_ACCOUNT = "with "  # how a debit card row starts whose fee goes by the account


def debit_rows_named(variants: Iterable[str], said: str) -> list[str]:
    """The debit card row a text means when it names no card: "Digital savings account debit card"
    is on the row for that account, "Royale savings account debit card" is the Royale card."""
    by_account = {
        v: re.split(r", | or ", re.sub(r"^with an? | savings account$", "", v))
        for v in variants
        if v.startswith(WITH_AN_ACCOUNT)
    }
    cards = [v for v in variants if is_named(v.removesuffix(" Debit Card"), said)]
    return cards or [v for v, names in by_account.items() if any(is_named(n, said) for n in names)]


def is_named(variant: str, said: str) -> bool:
    """Is this card or account type named in `said` (a `plain_name`)? As a whole word: "LIT" is
    not in "eligibility". "AU" may be left out ("Kosmo", "ixigo"), but not of an everyday word: "a
    foreign purchase" is not the AU Purchase card, nor "corporate salary" the Corporate card."""
    name = plain_name(variant)
    if name == "corporate":
        return bool(re.search(r"\bcorporate (?:credit )?card\b", said))
    short = re.sub(r"^au | au$", "", name)
    name = short if len(short) >= 4 and short != "purchase" else name
    return bool(re.search(rf"(?<!\w){re.escape(name)}(?:'?s)?(?!\w)", said))


STOPWORDS = {"the", "a", "an", "is", "are", "of", "for", "to", "in", "on", "and", "or",
             "what", "how", "do", "does", "i", "my", "me", "can", "with", "kya", "hai",
             "ka", "ki", "ke", "mein", "par"}  # fmt: skip


@dataclass(frozen=True)
class RateRow:
    id: str
    category: str
    product: str
    variant: str
    tenure_min_days: int | None
    tenure_max_days: int | None
    amount_min: int | None
    amount_max: int | None
    value_min: Decimal
    value_max: Decimal
    unit: str
    effective_date: str
    note: str

    @property
    def shown(self) -> tuple[str, str]:
        """The figure ready to be said, and what it is of: ("1%", "of the amount"). Given "1" and
        "% of the amount", the LLM said "₹1" (e12, 26 Dec 2026)."""
        if self.value_min == self.value_max == 0:
            return "no minimum balance" if self.product == "Minimum balance" else "no charge", ""
        ends = dict.fromkeys((self.value_min, self.value_max))
        if self.unit.startswith("%"):
            of = self.unit[1:].strip().replace("p.a.", "per year")
            return " to ".join(f"{v}%" for v in ends), of
        return " to ".join(map(format_inr, ends)), self.unit.removeprefix("INR").strip()


@dataclass(frozen=True)
class Passage:
    passage_id: str
    document: str
    section: str
    text: str
    summary_en: str


def _int(v: str) -> int | None:
    return int(v) if v.strip() else None


# Numbers people say in words with a tenure, English and Hindi (either script).
_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "eighteen": 18,
    "twenty four": 24, "twenty-four": 24, "thirty six": 36, "thirty-six": 36,
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "chhah": 6, "cheh": 6, "chhai": 6, "saat": 7, "sat": 7, "aath": 8, "nau": 9,
    "das": 10, "dus": 10, "gyarah": 11, "barah": 12, "baarah": 12, "pandrah": 15,
    "atharah": 18, "athara": 18, "chaubis": 24, "chhattis": 36,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "छे": 6,
    "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12, "पंद्रह": 15, "अठारह": 18,
    "चौबीस": 24, "छत्तीस": 36,
    "dedh": 1.5, "derh": 1.5, "ded": 1.5, "डेढ़": 1.5, "डेढ": 1.5, "dhai": 2.5, "dhaai": 2.5,
    "adhai": 2.5, "ढाई": 2.5, "ढाइ": 2.5, "sava": 1.25, "सवा": 1.25,
    "half": 0.5, "half a": 0.5, "aadha": 0.5, "adha": 0.5, "आधा": 0.5, "आधे": 0.5,
}  # fmt: skip
_TENURE_PART = re.compile(
    r"(?<![\w.\u0900-\u097f])(?:(?P<half>saadhe|sadhe|साढ़े|साढे)\s+)?"
    r"(?P<n>\d+(?:\.\d+)?|"
    + "|".join(re.escape(w) for w in sorted(_NUMBER_WORDS, key=len, reverse=True))
    + r")(?P<and_half>\s+and\s+a\s+half)?[\s-]*"
    r"(?:(?P<day>days?|din|दिन)|(?P<month>months?|mahin[ae]|maheen[ae]|maah|mah|महीन|माह)"
    r"|(?P<year>years?|yrs?|saal|sal|साल|varsh|वर्ष))(?P<half_after>\s+and\s+a\s+half)?"
)


def _months_to_days(months: float) -> int:
    """The bank's sheet is written in months ("6 Months 1 Day to 12 Months") and stored in days:
    a whole year is 365, every other month 30. So 6 months is 180 and 15 months is 455."""
    whole = int(months)
    return whole // 12 * 365 + round((whole % 12 + months - whole) * 30)


def parse_tenure_days(text: str) -> int | None:
    """'1 year' -> 365, '1 year 6 months' -> 545, '444 days', 'dhai saal' -> 910.

    Review of 26 Dec 2026: "1 year 6 months" gave the 1-year rate, and "6 months", counted as
    182 days, gave the rate for over 6 months."""
    t = ascii_digits(text).lower().replace(",", "")
    parts: dict[str, float] = {}
    for m in _TENURE_PART.finditer(t):
        unit = next(u for u in ("day", "month", "year") if m.group(u))
        if unit in parts:  # "1 year or 2 years": two tenures, not one; the first is used
            break
        word = m.group("n")
        n = _NUMBER_WORDS[word] if word in _NUMBER_WORDS else float(word)
        if unit == "year" and n > 20:  # "Papa 68 saal ke hain": an age
            continue
        half = m.group("half") or m.group("and_half") or m.group("half_after")
        parts[unit] = n + (0.5 if half else 0)
    if not parts:
        return None
    months = parts.get("year", 0) * 12 + parts.get("month", 0)
    return _months_to_days(months) + round(parts.get("day", 0))


def tenure_parts(text: str) -> int:
    """How many lengths of time are named: "1 year 6 months" is two."""
    return len(list(_TENURE_PART.finditer(ascii_digits(text).lower().replace(",", ""))))


def tenure_words() -> frozenset[str]:
    """The words a tenure is said in."""
    units = (
        "day days din month months mahina mahine maheena maheene maah mah year years yr yrs "
        "saal sal varsh दिन महीना महीने महीनों माह साल वर्ष"
    )
    return frozenset(units.split()) | {w for n in _NUMBER_WORDS for w in re.split(r"[ -]", n)}


_TIMES = {"lakh": 1e5, "lac": 1e5, "लाख": 1e5, "crore": 1e7, "cr": 1e7, "करोड": 1e7,
          "hazaar": 1e3, "hazar": 1e3, "thousand": 1e3, "k": 1e3, "हजार": 1e3}  # fmt: skip
_AMOUNT = re.compile(
    r"(\d+(?:\.\d+)?)\s*(lakh|lac|लाख|crore|cr|करोड|hazaar|hazar|thousand|k\b|हजार)?"
)


def _plain_amount(text: str) -> str:
    """Without commas, the rupee sign and the dot under a letter, which is not always written."""
    text = unicodedata.normalize("NFC", ascii_digits(text).lower())
    return re.sub("[,₹\u093c]", "", text)


def parse_amount(text: str) -> int | None:
    """'500000', '5 lakh', '2 crore', '50 hazaar', '₹1,50,000' -> rupees."""
    m = _AMOUNT.search(_plain_amount(text))
    return round(float(m[1]) * _TIMES.get(m[2] or "", 1)) if m else None


def amount_asked(passed: str, heard: str | None) -> int | None:
    """The amount the LLM passed on, with its zeros checked against the caller's own words: for
    "₹150 crore" it once looked up ₹15 crore (o3, 26 Dec 2026)."""
    amount = parse_amount(passed)
    said = {
        round(float(m[1]) * _TIMES.get(m[2] or "", 1))
        for m in _AMOUNT.finditer(_plain_amount(heard or ""))
        if m[2] or float(m[1]) >= 1000
    }
    if amount and len(said) == 1:
        (one,) = said
        if str(one).rstrip("0") == str(amount).rstrip("0"):
            return one
    return amount


def _months(days: int) -> int | None:
    """365 -> 12, 455 -> 15; None when the band edge is not a whole month."""
    years, rest = divmod(days, 365)
    return years * 12 + rest // 30 if days >= 90 and rest % 30 == 0 else None


def tenure_label(r: RateRow) -> str:
    """The band as the sheet words it: "over 12 months, up to 15 months"."""
    low, high = r.tenure_min_days, r.tenure_max_days
    if low is None or high is None:
        return ""
    top, over = _months(high), _months(low - 1)
    if low == high:
        return f"{top} months" if top else f"{low} days"
    if over and top:
        return f"over {over} months, up to {top} months"
    if over:  # "45 months 1 day to less than 60 months"
        return f"over {over} months, under {_months(high + 1)} months"
    start = f"{_months(low)} months" if _months(low) else f"{low} days"
    if under := _months(high + 1):  # "1 year & above but < 2 years"
        return f"{start} to under {under} months"
    return f"{start} to {top} months" if top else f"{start} to {high} days"


def tenure_ends(labels: list[str]) -> str:
    """The shortest and the longest of these bands: "from 7 days to 10 years"."""
    first, last = (re.split(r",? up to | to ", label) for label in (labels[0], labels[-1]))

    def in_years(m: re.Match[str]) -> str:
        months = int(m[1])
        return m[0] if months < 24 or months % 12 else f"{months // 12} years"

    return re.sub(r"(\d+) months", in_years, f"from {first[0]} to {last[-1]}")


def _subject(section: str) -> str:
    """What a passage is about: "AU Gold Loan fees, documents and how to apply" -> "gold loan"."""
    name = section.lower().removeprefix("au ")
    return re.sub(r"s?(?: (?:fees|documents|repayment|and how)\b.*)?$", "", name)


# For a price that only a document states: which passages, and the words that say nothing there.
_PRODUCT_DOCUMENTS = ("assets", "casa_td", "mf_insurance_3in1")
_NOT_A_NAME = {"au", "account", "accounts", "savings", "program", "opening", "card"}
_PRICE_WORDS = {"charge", "charges", "fee", "fees", "cost", "price", "rate", "rates", "interest",
                "amount", "annual", "minimum", "balance", "debit", "credit"}  # fmt: skip
_NO_TOPIC = (_NOT_A_NAME | _PRICE_WORDS) - {"opening"}
_STATES_A_PRICE = re.compile(r"\bfree\b|\bzero\b|\bnil\b|no charge|(?:charge|fee|cost)\D*\d", re.I)


def _words(text: str) -> set[str]:
    text = re.sub(r"\b(?:3|three)[ -]?in[ -]?(?:1|one)\b", "3in1", text.lower())
    return {w for w in re.findall(r"\w+", text) if w not in STOPWORDS}


class KnowledgeStore:
    def __init__(self, built_dir: Path = KB_BUILT) -> None:
        self.built_dir = built_dir
        self.rates: list[RateRow] = []
        self.things: set[str] = set()  # accounts, deposits and loans: what a charge is on
        self.passages: list[Passage] = []
        self.glossary: dict[str, str] = {}

    def load(self) -> "KnowledgeStore":
        with (self.built_dir / "rates.csv").open(encoding="utf-8", newline="") as f:
            self.rates = [
                RateRow(r["id"], r["category"], r["product"], r["variant"],
                        _int(r["tenure_min_days"]), _int(r["tenure_max_days"]),
                        _int(r["amount_min"]), _int(r["amount_max"]), Decimal(r["value_min"]),
                        Decimal(r["value_max"]), r["unit"], r["effective_date"], r["note"])
                for r in csv.DictReader(f)
            ]  # fmt: skip
        self.things = {r.product for r in self.rates if r.category.endswith("_interest")}
        with (self.built_dir / "passages.jsonl").open(encoding="utf-8") as f:
            self.passages = [Passage(**json.loads(line)) for line in f if line.strip()]
        with (self.built_dir / "glossary.csv").open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                self.glossary[r["hindi"].lower()] = r["english"].lower()
                self.glossary[r["roman"].lower()] = r["english"].lower()
        return self

    # --- rates -----------------------------------------------------------------
    def leaves_out(self, text: str) -> bool:
        """The sheet does not have it. The loans and accounts documents may."""
        if SHEET_PRE_CLOSURE.search(text):
            return False
        if _LATE_LOAN.search(text) and not self._of_a_credit_card(text):
            return True
        return bool(NOT_IN_SHEET.search(text))

    def lines_on(self, text: str) -> list[str]:
        """The lines of the bank's documents that give a term the sheet leaves out, for the
        product named: "Foreclosure charges (within 90 days): 1.5% of the loan amount."."""
        t = re.sub(r"\bfds?\b|एफडी", "fixed deposit", text.lower())
        t = re.sub(r"\brds?\b", "recurring deposit", t)
        for asked, words in _IN_THE_DOCUMENTS:
            if re.search(asked, t, re.IGNORECASE):
                return [
                    line.removeprefix("- ")
                    for p in self.passages
                    if _subject(p.section) in t
                    for line in p.text.splitlines()[1:]
                    if re.search(words, line, re.IGNORECASE)
                    and re.search(r"\d|\bnil\b|not allowed", line)
                ]
        return []

    def lines_naming(self, asked: str) -> list[str]:
        """The lines that describe a product by name: "COVID Shield Deposit: for emergencies". Its
        name is in capitals; "Interest rate: from 11%" is a detail of another product."""
        words = _words(asked)
        found = []
        for p in self.passages:
            for line in p.text.splitlines()[1:]:
                name, colon, _ = line.removeprefix("- ").partition(":")
                name = re.sub(r"\s*\(.*?\)", "", name)
                own = _words(name) - _NOT_A_NAME
                in_capitals = all(w[:1].isupper() for w in name.split())
                if colon and in_capitals and len(own) > 1 and own <= words:
                    found.append(line.removeprefix("- "))
        return found[:3]

    def prices_in_the_document(self, asked: str) -> list[str]:
        """What a product's own document says a thing costs, when the sheet is silent: "can be
        opened free of cost" for the 3-in-1 account. The line must be on what was asked."""
        words = _words(asked)
        found = []
        for p in self.passages:
            name = _words(_subject(p.section)) - _NOT_A_NAME
            on = {w[:4] for w in words - name - _NO_TOPIC}
            if p.document not in _PRODUCT_DOCUMENTS or not name or not name <= words or not on:
                continue
            found += [
                line.removeprefix("- ")
                for line in p.text.splitlines()[1:]
                if _STATES_A_PRICE.search(line) and on & {w[:4] for w in _words(line)}
            ]
        return found

    def business_balances(self) -> list[str]:
        """The minimum balances that only the documents give: the current accounts, and Royale for
        Company Secretaries."""
        return [
            f"{p.section}: {line.removeprefix('- ')}"
            for p in self.passages
            if p.section in _BALANCE_IN_THE_DOCUMENTS
            for line in p.text.splitlines()[1:]
            if re.search(r"\bbalance\b", line, re.IGNORECASE)
        ]

    def debit_card_of(self, text: str) -> list[str]:
        """What an account's own document says its debit card costs. The sheet leaves out Vikaas
        (₹200) and Aarambh (free)."""
        said = plain_name(text)
        return [
            line.removeprefix("- ")
            for p in self.passages
            if p.section.endswith("Savings Account")
            and is_named(_subject(p.section).removesuffix(" savings account"), said)
            for line in p.text.splitlines()[1:]
            if re.search(r"debit card", line, re.IGNORECASE)
            and re.search(r"₹|\bfree\b", line, re.I)
        ]

    def cash_from_an_account(self, text: str) -> bool:
        """Cash from an ATM, with no credit card in the question. The sheet has no such charge."""
        named = self._of_a_credit_card(text) or re.search(r"क्रेडिट", text)
        return bool(_CASH_OUT.search(text) and _FROM_AN_ACCOUNT.search(text) and not named)

    def _of_a_credit_card(self, text: str) -> bool:
        return "credit card" in text.lower() or self.names_a_credit_card(text)

    def match_product(self, text: str) -> str | None:
        t = _OVER_THE_LIMIT.sub(" overlimit ", _CASHBACK_CARD.sub(" ", f" {text.lower()} "))
        if SHEET_PRE_CLOSURE.search(t):
            return XPRESS
        if self.leaves_out(t):
            return None
        if names_the_green_fd(t):  # it got the ordinary deposit's rate by tenure (26 Dec 2026)
            return GREEN_FD
        debit = "debit" in _AUTO_DEBIT.sub(" ", t)
        credit = self._of_a_credit_card(text)
        if credit and not debit and _PAYMENT_FAILED.search(t):
            return PAYMENT_RETURN
        if self.new_credit_card(t):
            return None
        if self.cash_from_an_account(t):
            return None
        other = "Credit card" if debit and not credit else "Debit card" if credit else "none"
        found = []  # (start, end, what it names, product)
        for product, aliases in PRODUCT_ALIASES.items():
            if product.startswith(other) and not (debit and credit):
                continue
            more = _OF_A_DEBIT_CARD.get(product, ()) if debit else ()
            for alias in (product.lower(), *aliases, *more):
                names = 1 if alias in _ONLY_THE_CARD else 0 if product in self.things else 2
                # "credit cards", "lockers", "fixed deposits": the same thing (26 Dec 2026).
                for m in re.finditer(rf"(?<!\w){re.escape(alias)}(?:e?s)?(?!\w)", t):
                    found.append((m.start(), m.start() + len(alias), names, product))
        # "Foreign currency deposit" is not about the foreign currency charge inside it.
        found = [
            f
            for f in found
            if not any(o[0] <= f[0] and f[1] <= o[1] and o[1] - o[0] > f[1] - f[0] for o in found)
        ]
        best = max(found, key=lambda f: (f[2], f[1] - f[0]), default=None)
        return best[3] if best else None

    def new_credit_card(self, text: str) -> bool:
        """What it costs to have a credit card made again: the sheet has that for debit cards."""
        return bool(
            _NEW_CARD.search(text)
            and self._of_a_credit_card(text)
            and not re.search(r"\bdebit\b|statement", _AUTO_DEBIT.sub(" ", text), re.IGNORECASE)
        )

    def names_a_credit_card(self, text: str) -> bool:
        """ "Vetta", "the Zenith one": a card known by its own name, without the word "credit"."""
        said = plain_name(text)
        return any(is_named(r.variant, said) for r in self.rows_for(CARD_FEE))

    def card_named(self, text: str) -> str | None:
        """The card named in the text. "Zenith+" and "Xcite Ace" are not "Zenith" and "Xcite"."""
        said = plain_name(text)
        names = {r.variant for p in MORE_ON_A_CARD for r in self.rows_for(p)}
        return max((n for n in names if is_named(n, said)), key=len, default=None)

    def one_credit_card(self, text: str) -> str | None:
        """The credit card a text is about, when it names just one."""
        named = self.cards_named(text)
        return named.pop() if len(named) == 1 else None

    def cards_named(self, text: str) -> set[str]:
        """The credit cards named in a text."""
        said = plain_name(text)
        named = {r.variant for r in self.rows_for(CARD_FEE) if is_named(r.variant, said)}
        return {
            n for n in named if not any(n != o and plain_name(n) in plain_name(o) for o in named)
        }

    def more_on_a_card(self, product: str, variant: str) -> list[RateRow]:
        """The card's other charges: its own row, else the "other cards" row, else the one for
        all cards. A charge the sheet does not give for this card is left out."""
        return self.charges_of(variant, MORE_ON_A_CARD[product])

    def charges_of(self, variant: str, charges: Iterable[str]) -> list[RateRow]:
        out = []
        short = variant.removesuffix(" Debit Card")  # as the markup rows name it
        for charge in charges:
            rows = self.rows_for(charge)
            if variant in NOT_RETAIL_CARDS:
                rows = [r for r in rows if not r.variant.endswith("retail cards")]
            out += (
                [r for r in rows if r.variant in (variant, short)]
                or [r for r in rows if r.variant.startswith("Other ")]
                or [r for r in rows if r.variant == "all"]
            )[:1]
        return out

    def credit_card_charges_named(self, text: str) -> list[str]:
        """Every charge a text names: "late payment fee and cash withdrawal charge" is two."""
        t = text.lower()
        names = {CARD_FEE: ("annual fee", "joining fee")}
        names |= {p: PRODUCT_ALIASES[p] for p in MORE_ON_A_CARD[CARD_FEE]}
        return [p for p, aliases in names.items() if any(a in t for a in aliases)]

    def rows_for(self, product: str) -> list[RateRow]:
        return [r for r in self.rates if r.product == product]

    def processing_fees(self, text: str) -> list[RateRow] | None:
        """The processing fee of the loan named in a text; None when it names no loan. "Used car
        loan" was asked back as "do you mean Car loan (used)?" (o29, 26 Dec 2026)."""
        if (loan := self.match_product(_FEE_WORDS.sub(" ", text))) is None:
            return None
        name = _FEE_ROW.get(loan, loan).lower()
        rows = [r for r in self.rows_for(LOAN_FEE) if r.variant.lower().startswith(name)]
        for kind, said in (("(used)", _USED), ("(new)", _BRAND_NEW)):
            if said.search(text):
                rows = [r for r in rows if kind in r.variant] or rows
        return rows

    # --- passages --------------------------------------------------------------
    def _terms(self, text: str) -> set[str]:
        words = re.findall(r"[\wऀ-ॿ]+", text.lower())
        terms = {w for w in words if w not in STOPWORDS and len(w) > 1}
        terms |= {MISHEARD[w] for w in words if w in MISHEARD}
        return terms | {self.glossary[w] for w in words if w in self.glossary}

    def search(self, query: str, k: int = 3) -> list[Passage]:
        q = self._terms(query)
        if not q:
            return []
        scored = []
        for p in self.passages:
            section_terms = self._terms(p.section)
            body_terms = self._terms(p.text)
            score = 2 * len(q & section_terms) + len(q & body_terms)
            if score:
                scored.append((score, p))
        scored.sort(key=lambda sp: -sp[0])
        return [p for _, p in scored[:k]]
