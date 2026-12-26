"""Rate and fee answers the bank writes itself, so no second LLM call is needed (decision 141).

Live call AU-20261226-005728: "what is its annual fee?" was answered from the sheet in 10 ms, and
the caller then waited another 0.7 to 1.2 s for the LLM to word it. For one charge of one credit
card, one card in general, and one fixed deposit rate, the sentence is always the same.

As in answers.py, the caller's own words decide, by an allow list: a word it does not know, a
second card or a second tenure, and the LLM answers as before.
"""

import re
from collections.abc import Callable

from aus_bank.control.answers import COMMON, MAX_WORDS, WORD, words
from aus_bank.knowledge.store import (
    CARD_FEE,
    SENIOR,
    KnowledgeStore,
    RateRow,
    parse_tenure_days,
    plain_name,
    tenure_parts,
    tenure_words,
)
from aus_shared.formatting import format_inr

MARKUP, INTEREST = "Credit card foreign currency markup", "Credit card finance charge"
LATE, CASH = "Credit card late payment fee", "Credit card cash advance charge"

_CARD = words(
    "credit card cards charge charges lagta lagti lagega lagegi laga rate its this that these "
    "uska uski uske iska iski iske does kaun kaunsa percent per about baare bare बारे "
    "क्रेडिट कार्ड चार्ज चार्जेस शुल्क लगता लगती लगेगा लगेगी रेट इसका इसकी इसके उसका उसकी उसके "
    "इस उस ये यह वो वह वाले"
)
# product: (words of which at least one must be said, other words allowed)
_ONE_CHARGE = {
    CARD_FEE: (
        words("annual yearly fee fees price cost सालाना वार्षिक फीस फ़ीस एनुअल कीमत क़ीमत"),
        words("saal sal साल year ek एक"),
    ),
    MARKUP: (
        words("foreign forex markup international फॉरेन फ़ॉरेन विदेशी इंटरनेशनल मार्कअप"),
        words("currency transaction transactions करेंसी ट्रांजैक्शन fee fees use pe पे"),
    ),
    INTEREST: (words("interest finance byaj ब्याज इंटरेस्ट फाइनेंस"), frozenset()),
    LATE: (words("late लेट"), words("payment fee fees पेमेंट फीस फ़ीस")),
    CASH: (
        words("cash कैश"),
        words(
            "withdraw withdrawal withdrawing withdrawals advance nikalne nikalna nikaalne nikalu "
            "atm from if se fee fees निकालने निकालना निकालूँ निकालूं विड्रॉल एडवांस से"
        ),
    ),
}
_IN_GENERAL = (
    words(
        "about baare bare details detail information info jaankari jankari charges chahiye "
        "बारे जानकारी डिटेल डिटेल्स चार्जेस चाहिए"
    ),
    words("all wanted some थी"),
)
_DEPOSIT = (
    words("rate rates interest byaj ब्याज रेट इंटरेस्ट"),
    words(
        "fixed deposit fd fds term liye pe per get if milega milta "
        "फिक्स्ड डिपॉजिट डिपॉज़िट एफडी लिए पे पर मिलेगा मिलता"
    ),
)
_SENIOR_WORDS = words(
    "senior citizen citizens seniors old वरिष्ठ नागरिक नागरिकों सीनियर सिटीजन सिटिज़न"
)
_OWN = words("my mera meri mere apni apna मेरा मेरी मेरे अपना अपनी अपने")
_LEAD = words("aur and और")  # "और Vetta की annual fee?": carries on, asks for one thing
OFFERED = (LATE, CASH)  # what the overview offers to add
_YES = (
    words("yes yeah yep sure haan han ji ok okay both dono हाँ हां हा जी दोनों ओके"),
    words("more late payment cash withdrawal zaroor jarur ज़रूर जरूर बिल्कुल bilkul लेट पेमेंट कैश"),
)
_NOTE_RANGE = re.compile(r"^Minimum ([\d,]+) rupees, maximum ([\d,]+) rupees$")
_NOTE_MIN = re.compile(r"^Or ([\d,]+) rupees, whichever is higher")
PLAIN_NOTES = ("", "Plus applicable taxes", "Lifetime free", "Written Altura+ in the sheet")


def _said(heard: str | None) -> list[str]:
    said = WORD.findall(plain_name(heard or ""))
    return said[1:] if said and said[0] in _LEAD else said


def _asks(said: list[str], topic: tuple[frozenset[str], frozenset[str]], also: frozenset) -> bool:
    needed, allowed = topic
    asked = set(said)
    return (
        0 < len(asked) <= MAX_WORDS
        and bool(asked & needed)
        and asked <= needed | allowed | also | COMMON
    )


def _pct(row: RateRow) -> str:
    return f"{row.value_min}%"  # as the sheet writes it: 7.60%


def _card(variant: str) -> str:
    return f"{variant.replace('+', ' Plus')} credit card"


def _annual(row: RateRow, card: str, hindi: bool) -> str | None:
    if row.note not in PLAIN_NOTES:
        return None  # a joining fee, a free card with paid features: the LLM explains
    if not row.value_min:
        if hindi:
            return f"{card} lifetime free है, इसकी कोई annual fee नहीं है।"
        return f"The {card} is lifetime free, with no annual fee."
    fee, taxed = format_inr(row.value_min), row.note.startswith("Plus")
    if hindi:
        return f"{card} की annual fee {fee} है{', और taxes अलग से' if taxed else ''}।"
    return f"The {card} has an annual fee of {fee}{', plus taxes' if taxed else ''}."


def _markup(row: RateRow, card: str, hindi: bool) -> str | None:
    if not row.value_min:
        if hindi:
            return f"{card} पर कोई foreign currency markup नहीं लगता।"
        return f"The {card} has no foreign currency markup."
    if hindi:
        return f"{card} पर foreign currency markup {_pct(row)} है।"
    return f"The foreign currency markup on the {card} is {_pct(row)}."


def _interest(row: RateRow, card: str, hindi: bool) -> str | None:
    if hindi:
        return f"{card} पर बकाया रकम का interest {_pct(row)} प्रति माह है।"
    return f"Interest on unpaid dues on the {card} is {_pct(row)} per month."


def _cash(row: RateRow, card: str, hindi: bool) -> str | None:
    if not row.value_min:
        if hindi:
            return f"{card} से cash निकालने पर कोई fee नहीं लगती।"
        return f"The {card} has no cash withdrawal fee."
    if (least := _NOTE_MIN.match(row.note)) is None:
        return None
    low = format_inr(int(least[1].replace(",", "")))
    if hindi:
        return f"{card} से cash निकालने पर {_pct(row)} या {low} charge लगता है, जो भी ज़्यादा हो।"
    return f"Withdrawing cash on the {card} costs {_pct(row)} or {low}, whichever is higher."


def _late(row: RateRow, card: str, hindi: bool) -> str | None:
    if (limits := _NOTE_RANGE.match(row.note)) is None:
        return None
    low, high = (format_inr(int(n.replace(",", ""))) for n in limits.groups())
    if hindi:
        return (
            f"{card} पर late payment fee कुल due amount का {_pct(row)} है, कम से कम {low} और ज़्यादा से "
            f"ज़्यादा {high}।"
        )
    return (
        f"The late payment fee on the {card} is {_pct(row)} of the total due, from {low} up to "
        f"{high}."
    )


_SENTENCE: dict[str, Callable[[RateRow, str, bool], str | None]] = {
    CARD_FEE: _annual, MARKUP: _markup, INTEREST: _interest, LATE: _late,
    CASH: _cash,
}  # fmt: skip


def _names_another(store: KnowledgeStore, heard: str, variant: str) -> bool:
    """The caller named a card, and it is not (only) this one. No name at all ("उसकी annual fee?")
    leaves it to the LLM, which knows the card being talked about."""
    named = store.cards_named(heard)
    return bool(named) and named != {variant}


def one_charge(
    store: KnowledgeStore, heard: str | None, variant: str, rows: list[RateRow], hindi: bool
) -> str | None:
    """`variant`: the card, which for some charges is not the row's own name."""
    if len(rows) != 1 or rows[0].product not in _ONE_CHARGE:
        return None
    if _names_another(store, heard or "", variant):
        return None
    row = rows[0]
    if not _asks(_said(heard), _ONE_CHARGE[row.product], _CARD | store.card_words):
        return None
    return _SENTENCE[row.product](row, _card(variant), hindi)


def card_overview(
    store: KnowledgeStore, heard: str | None, variant: str, rows: list[RateRow], hindi: bool
) -> str | None:
    """What a card costs, in three facts and an offer of two more."""
    if _names_another(store, heard or "", variant):
        return None
    if not _asks(_said(heard), _IN_GENERAL, _CARD | store.card_words):
        return None
    by = {r.product: r for r in rows}
    if not {CARD_FEE, MARKUP, INTEREST, LATE, CASH} <= by.keys():
        return None
    fee, markup = by[CARD_FEE], by[MARKUP]
    if not fee.value_min or not markup.value_min or fee.note not in PLAIN_NOTES:
        return None
    first = _annual(fee, _card(variant), hindi)
    if hindi:
        return (
            f"{first} Foreign currency markup {_pct(markup)} है, और बकाया रकम पर interest "
            f"{_pct(by[INTEREST])} प्रति माह है। क्या आप late payment या cash withdrawal का "
            "charge भी जानना चाहेंगे?"
        )
    return (
        f"{first} The foreign currency markup is {_pct(markup)}, and interest on unpaid dues is "
        f"{_pct(by[INTEREST])} per month. Would you like to know the late payment or the cash "
        "withdrawal charge too?"
    )


def the_offered_two(
    store: KnowledgeStore, heard: str | None, asked: str, variant: str, hindi: bool
) -> str | None:
    """A plain "yes" to the overview's offer: both charges, whichever the LLM looked up."""
    if not set(store.credit_card_charges_named(asked)) & set(OFFERED):
        return None
    said = _said(heard)
    if _names_another(store, heard or "", variant) or not _asks(said, _YES, _CARD):
        return None
    if ("late" in said) != ("cash" in said):
        return None  # "yes, the late payment one"
    rows = store.charges_of(variant, OFFERED)
    both = [_SENTENCE[r.product](r, _card(variant), hindi) for r in rows]
    return " ".join(both) if len(both) == len(OFFERED) and all(both) else None


def _tenure(days: int, hindi: bool) -> str:
    years, rest = divmod(days, 365)
    if years and not rest:
        return f"{years} साल" if hindi else f"{years} year{'s' if years > 1 else ''}"
    if days >= 90 and rest % 30 == 0:
        months = years * 12 + rest // 30
        return f"{months} महीने" if hindi else f"{months} months"
    return f"{days} दिन" if hindi else f"{days} days"


def deposit_rate(
    heard: str | None, days: int | None, rows: list[RateRow], hindi: bool
) -> str | None:
    """One tenure's rate. The regular rate, unless the caller spoke of a senior citizen."""
    text = heard or ""
    if days is None or tenure_parts(text) != 1 or parse_tenure_days(text) != days:
        return None
    senior = bool(SENIOR.search(text))
    rows = [r for r in rows if (r.variant == "senior_citizen") is senior]
    if len(rows) != 1 or rows[0].product != "Fixed deposit":
        return None
    said = [w for w in _said(text) if not w.isdigit()]
    if _OWN & set(said):
        return None  # the rate on their own deposit is in their record, not on the sheet
    if not _asks(said, _DEPOSIT, tenure_words() | (_SENIOR_WORDS if senior else frozenset())):
        return None
    tenure, rate = _tenure(days, hindi), _pct(rows[0])
    if hindi:
        who = "senior citizens के लिए " if senior else ""
        return (
            f"{tenure} की FD पर {who}interest rate {rate} सालाना है। Final rate आपके profile पर "
            "निर्भर करता है।"
        )
    who = " for senior citizens" if senior else ""
    return (
        f"The rate on an FD for {tenure}{who} is {rate} a year. The final rate depends on your "
        "profile."
    )
