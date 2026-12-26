"""Approved content, loaded from kb/built/ at startup.

- `lookup_rates` answers figure questions from the rates table (the only source of figures)
- `search` is a small keyword search over passages; the whole knowledge base also sits in the
  agent's cached prompt (decision 46), so this tool is a fallback and an audit aid
"""

import csv
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from aus_bank.config import REPO_ROOT
from aus_shared.formatting import ascii_digits

KB_BUILT = REPO_ROOT / "kb" / "built"

# Caller words -> rates-table product. The longest matching phrase wins, so
# "tax saver fd" is not read as "fd".
PRODUCT_ALIASES: dict[str, tuple[str, ...]] = {
    "Fixed deposit": ("fixed deposit", "fd", "term deposit", "सावधि जमा", "एफडी", "sawadhi"),
    "Non-callable fixed deposit": ("non-callable", "non callable", "non callable fd"),
    "NRI fixed deposit": ("nri deposit", "nre deposit", "nro deposit", "nri term deposit"),
    "FCNR deposit": ("fcnr", "foreign currency deposit", "एफसीएनआर"),
    "Savings account": ("savings account", "savings", "saving account", "bachat", "बचत खाता"),
    "Minimum balance": ("minimum balance", "min balance", "amb", "average monthly balance",
                        "monthly balance", "balance maintain", "न्यूनतम"),
    "Home loan": ("home loan", "housing loan", "ghar", "होम लोन"),
    "Loan against property": ("loan against property", "property loan", "lap"),
    "Car loan": ("car loan", "car"),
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
    "Xpress Loan or SmartLoan on a credit card": ("xpress loan", "smartloan", "smart loan"),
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
    "Credit card overlimit charge": ("overlimit", "over limit"),
    "Credit card payment return charge": ("payment return", "autopay failure", "nach return"),
    "Credit card EMI conversion": ("emi conversion", "convert to emi", "xpress emi",
                                   "instant emi"),
    "Credit card reward redemption fee": ("reward redemption", "redemption fee"),
    "Credit card duplicate statement": ("duplicate statement", "statement copy"),
    "Credit card transfer charge": ("card transfer",),
    "Outstation cheque charge": ("outstation cheque", "outstation check"),
    "NEFT transfer": ("neft",),
    "RTGS transfer": ("rtgs",),
    "IMPS transfer": ("imps",),
    "Cheque book": ("cheque book", "check book"),
    "Cheque return charge": ("cheque return", "cheque bounce", "bounced cheque"),
    "Duplicate no dues certificate": ("no dues certificate", "noc"),
    "Demand draft cancellation": ("demand draft", "draft"),
    "Locker annual rent": ("locker rent", "locker", "safe deposit"),
}  # fmt: skip

CARD_FEE = "Credit card annual fee"
DEBIT_FEE = "Debit card annual fee"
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
NOT_IN_SHEET = re.compile(
    r"tax[\s-]*sav|80\s*c\b|recurring|\brd\b|आवर्ती|foreclos|pre[\s-]?pay|pre[\s-]?clos|part[\s-]pay"
    r"|premature|break(ing)? (the |my )?(fd|deposit)"
    # Review, 26 Dec 2026: "car insurance" got the car loan rate.
    r"|insurance|bima\b|बीमा|इंश्योरेंस|इन्शुरन्स",
    re.IGNORECASE,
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
ASKED_AS_VARIANT = {"Loan processing fee", "Minimum balance"}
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
    "royal": "royale", "royel": "royale", "रॉयल": "royale",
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


def parse_amount(text: str) -> int | None:
    """'500000', '5 lakh', '2 crore', '50 hazaar', '₹1,50,000' -> rupees."""
    t = text.lower().replace(",", "").replace("₹", "")
    m = re.search(
        r"(\d+(?:\.\d+)?)\s*(lakh|lac|लाख|crore|cr|करोड़|hazaar|hazar|thousand|k\b|हज़ार)?", t
    )
    if not m:
        return None
    n = float(m.group(1))
    mult = {"lakh": 1e5, "lac": 1e5, "लाख": 1e5, "crore": 1e7, "cr": 1e7, "करोड़": 1e7,
            "hazaar": 1e3, "hazar": 1e3, "thousand": 1e3, "k": 1e3, "हज़ार": 1e3}  # fmt: skip
    return round(n * mult.get(m.group(2) or "", 1))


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


class KnowledgeStore:
    def __init__(self, built_dir: Path = KB_BUILT) -> None:
        self.built_dir = built_dir
        self.rates: list[RateRow] = []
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
        with (self.built_dir / "passages.jsonl").open(encoding="utf-8") as f:
            self.passages = [Passage(**json.loads(line)) for line in f if line.strip()]
        with (self.built_dir / "glossary.csv").open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                self.glossary[r["hindi"].lower()] = r["english"].lower()
                self.glossary[r["roman"].lower()] = r["english"].lower()
        return self

    # --- rates -----------------------------------------------------------------
    def match_product(self, text: str) -> str | None:
        t = _CASHBACK_CARD.sub(" ", f" {text.lower()} ")
        if NOT_IN_SHEET.search(t) and not SHEET_PRE_CLOSURE.search(t):
            return None
        best, best_len = None, 0
        for product, aliases in PRODUCT_ALIASES.items():
            for alias in (product.lower(), *aliases):
                pattern = rf"(?<![\w]){re.escape(alias)}(?![\w])"
                if len(alias) > best_len and re.search(pattern, t):
                    best, best_len = product, len(alias)
        return best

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
