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
    DEBIT_FEE,
    NOT_RETAIL_CARDS,
    SENIOR,
    WITH_AN_ACCOUNT,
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
OVER, RETURN = "Credit card overlimit charge", "Credit card payment return charge"
REDEEM = "Credit card reward redemption fee"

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
_FAMILY = (  # credit cards, debit cards or lockers as a whole
    _IN_GENERAL[0]
    | words(
        "have offer offers available type types kind kinds want lena leni lene dete milte "
        "लेना लेनी लेने देते मिलते मिलेंगे प्रकार तरह"
    ),
    words(
        "credit debit card cards locker lockers your know interested some different all one new "
        "open au bank ek koi kuch kaunse naya kholna क्रेडिट डेबिट कार्ड कार्ड्स लॉकर लॉकर्स एक कोई "
        "कुछ कौनसे बैंक नया नए खोलना"
    ),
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
LOCKER = "Locker annual rent"
_YES = (
    words("yes yeah yep sure haan han ji ok okay both dono हाँ हां हा जी दोनों ओके"),
    words("more late payment cash withdrawal zaroor jarur ज़रूर जरूर बिल्कुल bilkul लेट पेमेंट कैश"),
)
# "और बताइए", "what else?": about the card being talked about, and nothing else.
_MORE = (
    words("more else other others rest further additional aur baki baaki alawa और बाकी बाक़ी अलावा"),
    _IN_GENERAL[0]
    | _IN_GENERAL[1]
    | words(
        "any anything something everything there fee fees kuch kuchh koi bhi thoda go on "
        "कुछ कोई भी थोड़ा थोड़ी सब फीस फ़ीस"
    ),
)
_NOTE_RANGE = re.compile(r"^Minimum ([\d,]+) rupees, maximum ([\d,]+) rupees$")
_NOTE_MIN = re.compile(r"^Or ([\d,]+) rupees, whichever is higher")
_NOTE_LEAST = re.compile(r"^Minimum ([\d,]+) rupees$")
PLAIN_NOTE = re.compile(
    r"^(Plus applicable taxes|No annual fee|Written Altura\+ in the sheet"
    r"|Lifetime free(\. Listed as [\w ]+)?)?$"
)
ALL_SAID_HI = "इस card के मुख्य charges मैं बता चुकी हूँ। किसी एक के बारे में फिर से सुनना चाहेंगे?"
ALL_SAID_EN = "Those are the main charges on this card. Would you like to hear any of them again?"


def _names(variant: str) -> frozenset[str]:
    """The words of this card's own name. Not every card's: "cashback" is one of those."""
    return _CARD | frozenset(plain_name(variant).split())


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


# In the sentences below `card` is None once the card has been named: "इस पर", "this card".
_THIS = {"की": "इसकी", "पर": "इस पर", "से": "इससे"}


def _hi(card: str | None, post: str) -> str:
    return f"{card} {post}" if card else _THIS[post]


def _en(card: str | None) -> str:
    return f"the {card}" if card else "this card"


def _start(sentence: str) -> str:
    return sentence[0].upper() + sentence[1:]


def _rupees(note: re.Match) -> list[str]:
    return [format_inr(int(n.replace(",", ""))) for n in note.groups()]


def _annual(row: RateRow, card: str | None, hindi: bool) -> str | None:
    if not PLAIN_NOTE.match(row.note):
        return None  # a joining or monthly fee, a free card with paid features: the LLM explains
    if not row.value_min:
        free = row.note.startswith("Lifetime free")
        if hindi:
            if free and card:
                return f"{card} lifetime free है, इसकी कोई annual fee नहीं है।"
            return f"{_hi(card, 'की')} कोई annual fee नहीं है।"
        return _start(f"{_en(card)} {'is lifetime free, with' if free else 'has'} no annual fee.")
    fee, taxed = format_inr(row.value_min), row.note.startswith("Plus")
    if hindi:
        return f"{_hi(card, 'की')} annual fee {fee} है{', और taxes अलग से' if taxed else ''}।"
    return _start(f"{_en(card)} has an annual fee of {fee}{', plus taxes' if taxed else ''}.")


def _markup(row: RateRow, card: str | None, hindi: bool) -> str | None:
    if not row.value_min:
        if hindi:
            return f"{_hi(card, 'पर')} कोई foreign currency markup नहीं लगता।"
        return _start(f"{_en(card)} has no foreign currency markup.")
    if hindi:
        return f"{_hi(card, 'पर')} foreign currency markup {_pct(row)} है।"
    return f"The foreign currency markup on {_en(card)} is {_pct(row)}."


def _interest(row: RateRow, card: str | None, hindi: bool) -> str | None:
    if hindi:
        return f"{_hi(card, 'पर')} बकाया रकम का interest {_pct(row)} प्रति माह है।"
    return f"Interest on unpaid dues on {_en(card)} is {_pct(row)} per month."


def _cash(row: RateRow, card: str | None, hindi: bool) -> str | None:
    if not row.value_min:
        if hindi:
            return f"{_hi(card, 'से')} cash निकालने पर कोई fee नहीं लगती।"
        return _start(f"{_en(card)} has no cash withdrawal fee.")
    if (least := _NOTE_MIN.match(row.note)) is None:
        return None
    (low,) = _rupees(least)
    if hindi:
        return (
            f"{_hi(card, 'से')} cash निकालने पर {_pct(row)} या {low} charge लगता है, जो भी ज़्यादा हो।"
        )
    return f"Withdrawing cash on {_en(card)} costs {_pct(row)} or {low}, whichever is higher."


def _late(row: RateRow, card: str | None, hindi: bool) -> str | None:
    if (limits := _NOTE_RANGE.match(row.note)) is None:
        return None
    low, high = _rupees(limits)
    if hindi:
        return (
            f"{_hi(card, 'पर')} late payment fee कुल due amount का {_pct(row)} है, कम से कम {low} "
            f"और ज़्यादा से ज़्यादा {high}।"
        )
    return (
        f"The late payment fee on {_en(card)} is {_pct(row)} of the total due, from {low} up to "
        f"{high}."
    )


def _over(row: RateRow, card: str | None, hindi: bool) -> str | None:
    if (least := _NOTE_LEAST.match(row.note)) is None:
        return None
    pct, (low,) = _pct(row), _rupees(least)
    if hindi:
        on = _hi(card, "पर")
        return f"{on} limit से ज़्यादा खर्च होने पर, ऊपर की रकम का {pct} charge लगता है, कम से कम {low}।"
    return f"Going over the limit on {_en(card)} costs {pct} of the extra amount, at least {low}."


def _return(row: RateRow, card: str | None, hindi: bool) -> str | None:
    if (least := _NOTE_MIN.match(row.note)) is None:
        return None
    (low,) = _rupees(least)
    if hindi:
        on = f"{card} पर cheque" if card else "Cheque"
        return (
            f"{on} या autopay fail होने पर कुल due amount का {_pct(row)} या {low} लगता है, जो भी "
            "ज़्यादा हो।"
        )
    return (
        f"If a cheque or autopay payment{f' on {_en(card)}' if card else ''} fails, the charge is "
        f"{_pct(row)} of the total due or {low}, whichever is higher."
    )


def _redeem(row: RateRow, card: str | None, hindi: bool) -> str | None:
    if row.note != "Plus GST":
        return None
    fee = format_inr(row.value_min)
    if hindi:
        on = f"{card} के reward" if card else "Reward"
        return f"{on} points redeem करने पर हर बार {fee} लगते हैं, और GST अलग से।"
    on = f" on {_en(card)}" if card else ""
    return f"Redeeming reward points{on} costs {fee} plus GST each time."


_SENTENCE: dict[str, Callable[[RateRow, str | None, bool], str | None]] = {
    CARD_FEE: _annual, MARKUP: _markup, INTEREST: _interest, LATE: _late, CASH: _cash,
    OVER: _over, RETURN: _return, REDEEM: _redeem,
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
    if not _asks(_said(heard), _ONE_CHARGE[row.product], _names(variant)):
        return None
    return _SENTENCE[row.product](row, _card(variant), hindi)


def _offer(left: list[RateRow], hindi: bool) -> str:
    if not left:
        return ""
    if [r.product for r in left[:2]] == list(OFFERED):
        if hindi:
            return " क्या आप late payment या cash withdrawal का charge भी जानना चाहेंगे?"
        return " Would you like to know the late payment or the cash withdrawal charge too?"
    if hindi:
        return " क्या मैं बाकी charges भी बताऊँ?"
    return " Shall I go on with its other charges?"


def card_overview(
    store: KnowledgeStore, heard: str | None, variant: str, rows: list[RateRow], hindi: bool
) -> str | None:
    """What a card costs, in three facts and an offer of two more."""
    if _names_another(store, heard or "", variant):
        return None
    if not _asks(_said(heard), _IN_GENERAL, _names(variant)):
        return None
    if [r.product for r in rows[:3]] != [CARD_FEE, MARKUP, INTEREST]:
        return None
    fee, markup, interest = rows[:3]
    if (first := _annual(fee, _card(variant), hindi)) is None:
        return None
    dues = _pct(interest)
    if hindi:
        abroad = f"{_pct(markup)} है" if markup.value_min else "नहीं लगता"
        said = (
            f"{first} Foreign currency markup {abroad}, और बकाया रकम पर interest {dues} प्रति माह है।"
        )
    else:
        abroad = f"The foreign currency markup is {_pct(markup)}"
        abroad = abroad if markup.value_min else "There is no foreign currency markup"
        said = f"{first} {abroad}, and interest on unpaid dues is {dues} per month."
    return said + _offer(rows[3:], hindi)


_GENERAL = re.compile(
    r"\babout\b|\bdetails?\b|\binfo(?:rmation)?\b|\boverview\b|\byou (?:have|offer)\b|\bwant\b"
    r"|\bba+re\b|\bja+nka+ri\b|\bchahiye\b|बारे में|जानकारी|डिटेल|चाहिए|लेना है",
    re.IGNORECASE,
)
# "₹20,00,000 की FD कम से कम कितने समय की होनी चाहिए?" asks for one figure.
_ONE_FIGURE = re.compile(
    r"\brates?\b|interest|\bbyaj\b|ब्याज|रेट|इंटरेस्ट|\bhow (?:much|many|long)\b|\bminimum\b"
    r"|\bkitn|कितन|कम से कम",
    re.IGNORECASE,
)


def in_general(heard: str | None) -> bool:
    """ "Fixed deposit की जानकारी दीजिए", "tell me about your credit cards": nobody asked for one
    rate, or about their own."""
    said = heard or ""
    if not _GENERAL.search(said) or _ONE_FIGURE.search(said):
        return False
    return not _their_own(said)


_FOR_ME = re.compile(r"(?:मेरे|अपने|\bmere|\bapne) (?:लिए|लिये|liye\b)|\bfor (?:my\w*|me)\b", re.I)
_TELL_ME = re.compile(
    r"\babout\b|\bdetails?\b|\binfo|\bba+re\b|\bja+nka+ri\b|बारे में|जानकारी|डिटेल", re.I
)


def _their_own(heard: str) -> bool:
    """ "मेरे credit card", and not "मेरे लिए credit card"."""
    return bool(set(_said(_FOR_ME.sub(" ", heard))) & _OWN)


def about_their_own_card(product: str, heard: str | None) -> bool:
    """ "मेरे credit card के बारे में बताइए" was asked back "which one: Altura, Vetta or Zenith?"."""
    said = heard or ""
    family = product in (CARD_FEE, DEBIT_FEE)
    return family and bool(_TELL_ME.search(said)) and _their_own(said) and not _A_FEE.search(said)


def to_use_abroad(product: str, heard: str | None) -> bool:
    """ "I want a credit card for travelling abroad": what counts there is the markup. The answer
    named three cards for having no annual fee (26 Dec 2026)."""
    return product == CARD_FEE and bool(_ABROAD.search(heard or ""))


_ABROAD = re.compile(
    r"\babroad\b|\bforeign\b|\boverseas\b|\binternational|\bvidesh|विदेश|फॉरेन|इंटरनेशनल",
    re.IGNORECASE,
)


_A_FEATURE = re.compile(
    r"lounge|reward|cashback|insur|eligib|document|discount|लाउंज|लाउन्ज|रिवॉर्ड|रिवार्ड|कैशबैक|बीमा"
    r"|इंश्योरेंस|पात्रता|दस्तावेज|दस्तावेज़|डिस्काउंट|छूट",
    re.IGNORECASE,
)
_LOUNGE = re.compile(r"lounge|लाउंज|लाउन्ज", re.IGNORECASE)
_A_FEE = re.compile(r"\bfees?\b|charge|\brent\b|cost|फीस|फ़ीस|चार्ज|शुल्क|किराय", re.IGNORECASE)


def a_feature_not_a_fee(product: str, heard: str | None) -> bool:
    """ "Which of your cards give airport lounge access?" looked up what credit cards cost, and the
    answer was "I don't have that" (k02, 26 Dec 2026)."""
    said = heard or ""
    family = product in (CARD_FEE, DEBIT_FEE, LOCKER)
    # "Lounge access without high charges": still the lounge.
    asked = _LOUNGE.search(said) or (_A_FEATURE.search(said) and not _A_FEE.search(said))
    return family and bool(asked)


def nothing_more(heard: str | None) -> bool:
    """ "Credit card के बारे में बताइए", and not "credit card की eligibility के बारे में बताइए"."""
    return _asks(_said(heard), _FAMILY, frozenset())


def family_overview(product: str, rows: list[RateRow], hindi: bool) -> str | None:
    """Credit cards, debit cards or lockers as a whole: from what to what, and what is free. The
    LLM only asked back "which one: Altura, Vetta or Zenith?" (26 Dec 2026)."""
    if product not in (CARD_FEE, DEBIT_FEE, LOCKER):
        return None
    rows = [r for r in rows if r.variant not in NOT_RETAIL_CARDS]
    rows = [r for r in rows if not r.variant.startswith(WITH_AN_ACCOUNT)]
    paid = [r for r in rows if r.value_max and r.unit == "INR per year"]
    free = [r.variant for r in rows if not r.value_max and ";" not in r.note]
    low, high = min(paid, key=lambda r: r.value_min), max(paid, key=lambda r: r.value_max)
    least, most = format_inr(low.value_min), format_inr(high.value_max)
    if product == CARD_FEE:
        if hindi:
            return (
                f"AU Bank के {free[0]}, {free[1]} और {free[2]} जैसे credit cards की कोई annual "
                f"fee नहीं है। दूसरे cards की fee {low.variant} के {least} से {high.variant} के {most} "
                "प्रति वर्ष तक है। क्या आप किसी एक card के बारे में जानना चाहेंगे, या वह जिस पर विदेश "
                "में सबसे कम charge लगता है?"
            )
        return (
            f"AU Bank's credit cards such as {free[0]}, {free[1]} and {free[2]} have no annual "
            f"fee. Others cost from {least} a year for {low.variant} up to {most} a year for "
            f"{high.variant}. Would you like to know about one of them, or which one costs the "
            "least abroad?"
        )
    if product == DEBIT_FEE:
        gst = re.match(r"Plus (\d+% GST)", low.note)
        if not gst or len(free) < 2:
            return None
        if hindi:
            return (
                f"AU Bank के debit cards की annual fee {least} से {most} तक है, साथ में {gst[1]}। "
                f"{free[0]} और {free[1]} की कोई fee नहीं है, और कुछ savings accounts के साथ fee कम "
                "होती है या नहीं लगती। आप किस debit card या account के बारे में जानना चाहेंगे?"
            )
        return (
            f"AU Bank's debit cards cost from {least} to {most} a year, plus {gst[1]}. The "
            f"{free[0]} and the {free[1]} are free, and with some savings accounts the fee is "
            "lower or nil. Which debit card or account would you like to know about?"
        )
    sizes = [r.variant.lower() for r in rows]
    if hindi:
        return (
            f"AU Bank में {', '.join(sizes[:-1])} और {sizes[-1]} lockers मिलते हैं। सालाना किराया "
            f"गाँव की branch में {low.variant.lower()} locker के {least} से metro में "
            f"{high.variant.lower()} के {most} तक है, और कुछ savings accounts पर discount मिलता है। "
            "आपको कौन सा size चाहिए, और branch कहाँ की है?"
        )
    return (
        f"AU Bank has {', '.join(sizes[:-1])} and {sizes[-1]} lockers. The yearly rent runs from "
        f"{least} for a {low.variant.lower()} one in a rural branch to {most} for an "
        f"{high.variant.lower()} one in a metro, and some savings accounts get a discount. Which "
        "size would you like, and where is the branch?"
    )


def _is_yes(heard: str | None, variant: str) -> bool:
    """A plain yes to an offer. "Yes, the late payment one" asks for one thing."""
    said = _said(heard)
    return _asks(said, _YES, _names(variant)) and ("late" in said) == ("cash" in said)


def yes_to_the_offer(store: KnowledgeStore, heard: str | None, asked: str, variant: str) -> bool:
    """The LLM looked up one or both of the two charges offered, after a plain yes."""
    offered = set(store.credit_card_charges_named(asked)) & set(OFFERED)
    return bool(offered) and _is_yes(heard, variant)


def wants_more(store: KnowledgeStore, heard: str | None, variant: str) -> bool:
    """More about the card being talked about: "और बताइए", "what else?", or a yes to an offer. Not
    when the caller names the charge they want."""
    if set(WORD.findall(plain_name(heard or ""))) & _MORE[0]:
        return not store.credit_card_charges_named(heard or "")
    return _is_yes(heard, variant)


def next_charges(
    store: KnowledgeStore, heard: str | None, variant: str, rest: list[RateRow], hindi: bool
) -> tuple[list[RateRow], str | None]:
    """The next two charges the caller has not heard (or the last three), and the bank's sentence
    for them when the question is as plain as "tell me more"."""
    now = rest if len(rest) <= 3 else rest[:2]
    said = WORD.findall(plain_name(heard or ""))
    plain = _asks(said, _MORE, _names(variant)) or _is_yes(heard, variant)
    if not plain or _names_another(store, heard or "", variant):
        return now, None
    if not rest:
        if hindi:
            return now, ALL_SAID_HI
        return now, ALL_SAID_EN
    names = [_card(variant), *[None] * (len(now) - 1)]
    lines = [_SENTENCE[r.product](r, c, hindi) for r, c in zip(now, names, strict=True)]
    if not all(lines):
        return now, None
    return now, " ".join(lines) + _offer(rest[len(now) :], hindi)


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
