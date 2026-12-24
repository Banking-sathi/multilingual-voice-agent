"""Approved content, loaded from kb/built/ at startup.

- `lookup_rates` answers figure questions from the rates table (the only source of figures)
- `search` is a small keyword search over passages; the whole knowledge base also sits in the
  agent's cached prompt (decision 46), so this tool is a fallback and an audit aid
"""

import csv
import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from aus_bank.config import REPO_ROOT

KB_BUILT = REPO_ROOT / "kb" / "built"

# Caller words -> rates-table product. The longest matching phrase wins, so
# "tax saver fd" is not read as "fd".
PRODUCT_ALIASES: dict[str, tuple[str, ...]] = {
    "Fixed deposit": ("fixed deposit", "fd", "term deposit", "सावधि जमा", "एफडी", "sawadhi"),
    "Non-callable fixed deposit": ("non-callable", "non callable", "non callable fd"),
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
    "Credit card cash advance charge": ("cash advance", "credit card cash withdrawal"),
    "Credit card overlimit charge": ("overlimit", "over limit"),
    "Credit card payment return charge": ("payment return", "autopay failure", "nach return"),
    "Credit card EMI conversion": ("emi conversion", "convert to emi", "xpress emi",
                                   "instant emi"),
    "Credit card reward redemption fee": ("reward redemption", "redemption fee"),
    "Credit card duplicate statement": ("duplicate statement", "statement copy"),
    "NEFT transfer": ("neft",),
    "RTGS transfer": ("rtgs",),
    "IMPS transfer": ("imps",),
    "Cheque book": ("cheque book", "check book"),
    "Cheque return charge": ("cheque return", "cheque bounce", "bounced cheque"),
    "Duplicate no dues certificate": ("no dues certificate", "noc"),
    "Demand draft cancellation": ("demand draft", "draft"),
    "Locker annual rent": ("locker rent", "locker", "safe deposit"),
}  # fmt: skip

# Asked for by name, but not in the bank's rate sheet. Without this, "tax saver fd" matched
# "fd" and "home loan foreclosure" matched "home loan", so the caller got a real figure for the
# wrong thing. No match means the agent answers from the documents or says it does not know.
NOT_IN_SHEET = re.compile(
    r"tax[\s-]*sav|80\s*c\b|recurring|\brd\b|आवर्ती|foreclos|pre[\s-]?pay|pre[\s-]?clos|part[\s-]pay"
    r"|premature|break(ing)? (the |my )?(fd|deposit)",
    re.IGNORECASE,
)
SHEET_PRE_CLOSURE = re.compile(r"xpress loan|smart\s?loan", re.IGNORECASE)  # the one it does give

# Card names as speech recognition writes them -> the name in the passages. Found in the
# finale demo (22 Dec 2026): "Vita" and "Janith" found nothing.
MISHEARD = {
    "vita": "vetta", "veta": "vetta", "wetta": "vetta", "vettah": "vetta", "vetaa": "vetta",
    "वीटा": "vetta", "वेटा": "vetta", "वेट्टा": "vetta",
    "janith": "zenith", "jenith": "zenith", "zenit": "zenith", "xenith": "zenith",
    "जेनिथ": "zenith", "जनिथ": "zenith", "ज़ेनिथ": "zenith", "ज़ीनिथ": "zenith",
    "ultura": "altura", "altira": "altura", "अल्टुरा": "altura", "अलटुरा": "altura",
    "लिट": "lit", "इक्सिगो": "ixigo", "ixxigo": "ixigo",
    "royal": "royale", "royel": "royale", "रॉयल": "royale",
    # The two card names in the provided customer data.
    "lakshya": "laksya", "laksh": "laksya", "lakshay": "laksya", "लक्ष्य": "laksya",
    "anant": "ananta", "anantha": "ananta", "ananth": "ananta", "अनंत": "ananta",
    "अनंता": "ananta",
}  # fmt: skip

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


def parse_tenure_days(text: str) -> int | None:
    """'1 year' -> 365, '18 months' -> 547, '444 days', '2 saal' -> 730."""
    m = re.search(
        r"(\d+(?:\.\d+)?)\s*(day|din|दिन|month|mahine|mahina|महीन|year|yr|saal|sal|साल|varsh|वर्ष)",
        text.lower(),
    )
    if not m:
        return None
    n, unit = float(m.group(1)), m.group(2)
    if unit in ("day", "din", "दिन"):
        return round(n)
    if unit in ("month", "mahine", "mahina", "महीन"):
        return round(n * 365 / 12)
    return round(n * 365)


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


def tenure_label(r: RateRow) -> str:
    def one(d: int) -> str:
        return f"{d // 365} year{'s' if d >= 730 else ''}" if d % 365 == 0 else f"{d} days"

    if r.tenure_min_days is None:
        return ""
    if r.tenure_min_days == r.tenure_max_days:
        return one(r.tenure_min_days)
    return f"{one(r.tenure_min_days)} to {one(r.tenure_max_days)}"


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
        t = f" {text.lower()} "
        if NOT_IN_SHEET.search(t) and not SHEET_PRE_CLOSURE.search(t):
            return None
        best, best_len = None, 0
        for product, aliases in PRODUCT_ALIASES.items():
            for alias in (product.lower(), *aliases):
                pattern = rf"(?<![\w]){re.escape(alias)}(?![\w])"
                if len(alias) > best_len and re.search(pattern, t):
                    best, best_len = product, len(alias)
        return best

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
