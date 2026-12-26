"""Knowledge tools: figures from the rates table, facts from approved passages."""

import re
from datetime import date
from typing import Any

from aus_bank.control import rate_answers, rate_compare
from aus_bank.control.context import ToolContext
from aus_bank.control.rate_answers import CASH, INTEREST
from aus_bank.control.registry import tool
from aus_bank.core import repository as repo
from aus_bank.knowledge.store import (
    ASKED_AS_VARIANT,
    CARD_FEE,
    DEBIT_FEE,
    FOR_NRIS,
    GREEN_FD,
    LOAN_FEE,
    MORE_ON_A_CARD,
    NEW_DEBIT_CARD,
    NOT_IN_SHEET,
    NOT_RETAIL_CARDS,
    NRI,
    ONLY_ON_THE_SHEET,
    SENIOR,
    WITH_AN_ACCOUNT,
    XPRESS,
    RateRow,
    amount_asked,
    debit_rows_named,
    is_named,
    names_the_green_fd,
    parse_tenure_days,
    plain_name,
    tenure_ends,
    tenure_label,
)
from aus_shared.envelope import ReasonCode, ResultStatus, ToolResult
from aus_shared.formatting import format_inr, spoken_date
from aus_shared.tools import ToolName

# One fee asked for by name. "Charges" is not here: it asks for all of them.
_ONE_FEE = re.compile(
    r"annual|yearly|joining|renewal|\bfees?\b|\bprice|\bcost|फीस|फ़ीस|सालाना|वार्षिक|कीमत|क़ीमत|दाम",
    re.I,
)
OVERVIEW = (
    "This is all the sheet has on this card. If the caller asked about the card in general, say "
    "the first three in short, then ask if they want the rest, naming two of them. Do not mention "
    "rewards, benefits or a team unless they asked. If they asked for one thing, say only that."
)
MORE = (
    "The caller has heard the charges in already_told. These are the others, the most useful "
    "first: say the first two in short, then ask if they want the rest. If they asked for one "
    "thing, say only that. Do not mention rewards, benefits, eligibility or a team unless they "
    "asked."
)
ALL_TOLD = (
    "The caller has heard all of these. Say that these are the card's main charges, and ask if "
    "they want to hear one again. Do not read them out."
)
NEXT = (
    "The charges in not_said_yet are on the sheet too. When the caller wants more, call get_rate "
    "again with the card's name alone."
)
PROFILE_CAVEAT = "Final rate and terms depend on the customer's profile."
# A fee per NEFT or per locker is the same for everyone, and so is a card's.
_BY_PROFILE = {"savings_interest", "fd_interest", "loan_interest"}
# The gold loan's foreclosure charge is in the loans document. "Not found" here was read as "we do
# not have it" (i5, 26 Dec 2026).
FROM_THE_DOCUMENT = (
    "From the bank's document on this product, not from the rate sheet. Answer the question from "
    "these lines, in one sentence. If they do not answer it, say you do not have it."
)
IN_GENERAL = (
    "The caller asked in general, not for a rate. Give the overview from the approved content now, "
    "and offer the rates at its end. Do not ask which one first."
)
MORE_THAN_THE_OVERVIEW = (
    "The overview answers a general question. If the caller asked for something more, such as who "
    "can get one, rewards, insurance or papers, answer that from the approved content or say you "
    "do not have it. Do not read the overview out instead."
)
ONE_FACT_OF_SEVERAL = (
    "The caller asked about it in general: give the main facts, this rate as one of them, "
    "and end by asking what more they would like to know."
)
# AU-20261226-008659: "AU Planet First" was written down as the bank's name, four times.
_THE_BANK_ITSELF = re.compile(r"small finance bank|स्मॉल फाइनेंस", re.I)
NAME_MISHEARD = (
    "The bank as a whole has no single rate or fee. The product's name was probably misheard: do "
    "not say you lack information. Ask in one short sentence which product they mean, offering "
    "the AU Planet First Green FD and one other that fits the talk so far."
)
_NAMES_A_THING = re.compile(
    r"account|balance|saving|current|card|loan|deposit|\bfds?\b|\brd\b|locker|cheque|check\b"
    r"|transfer|neft|rtgs|imps|\bemi\b|fund|insurance|demat|draft|certificate"
    r"|खाता|खाते|बचत|कार्ड|लोन|एफडी|लॉकर|चेक|बीमा|बैलेंस",
    re.I,
)
END_WITH_AN_OFFER = (
    "The caller asked in general: give the main facts in two or three sentences, and end by asking "
    "what more they would like to know."
)
NOT_A_FEE = (
    "The sheet has only fees, and the caller asks for something else. The approved content lists "
    "lounge access, cashback, insurance and discounts by savings account, with the debit card that "
    "comes with it. Name every account that has it in this answer: do not ask first."
)
NOT_A_FEE_ON_CREDIT_CARDS = (
    "The sheet has only fees. You do not have lounge access, rewards, insurance or who can get one "
    "for credit cards: say that in one sentence, and name the savings accounts that have it."
)
THEIR_OWN_CARD = (
    "The caller means the card they hold. Call get_credit_card now, or get_debit_card_status for a "
    "debit card. Do not ask which card."
)
CHEQUE_RETURN = "Cheque return charge"
_PAID_IN = re.compile(
    r"जमा|डिपॉजिट|मुझे[^।.?!]{0,25}(?:दिया|मिला)|\bdeposit|\bpaid in\b|\breceived\b|\bgiven to me\b"
    r"|\bjama\b|\bmujhe\b[^.?!]{0,25}\b(?:diya|mila)\b",
    re.I,
)
_WRITTEN = re.compile(
    r"मेरा (?:दिया|काटा)|मेरे (?:दिए|काटे)|मैंने[^।.?!]{0,25}(?:दिया|काटा|issue)"
    r"|\bI (?:gave|wrote)\b|\bissued\b|\bmera (?:diya|kata)\b"
    r"|\bmaine\b[^.?!]{0,25}\b(?:diya|kata|issue)",
    re.I,
)
NOT_FOR_IT = "Say that this one is not offered for that long, and from what to what it is."
NOT_ON_THE_SHEET = (
    "If the approved content gives it for this product, such as the tax on NRE interest, answer "
    "from there, without a word about this look-up. Only if it does not, say you do not have it."
)
DESCRIBED_NOT_PRICED = (
    "The rate sheet has no price for this, but we do know the product: never say you have no "
    "information on it. Asked about it in general, tell the caller what these lines say. Asked for "
    "a figure these lines do not give, say only that figure is missing, and give what they do say."
)
# "One thing asked, one thing answered": nearly every FD answer added the senior rate unasked.
REGULAR_RATE = (
    "This is the regular rate. If the deposit is for a senior citizen, call get_rate again with "
    "the variant 'senior citizen'."
)
SAME_ON_EVERY_ACCOUNT = (
    "The rate goes by the balance, not by the account. If they ask which account pays the most, "
    "say it is the same on every savings account."
)
SOME_ACCOUNTS = "with a Digital, Value or Swadesh savings account, and some others"
BY_THE_ACCOUNT = "the fee goes by the account"  # in the note of a debit card's row
LOWER_WITH_AN_ACCOUNT = (
    "Say the card's fee first. Then the lower fee, naming at most two accounts that have it. Then "
    "the accounts with no fee. Never put accounts with different fees in one list."
)
_FIELDS = {"product", "variant", "tenure", "amount"}
_SINCE_WHEN = re.compile(
    r"effective (?:date|from|since)|in force|since when|from when|applicable (?:from|since)"
    r"|last updated|कब\s*से\s*(?:लागू|चल)|kab\s*se\s*(?:laa?gu|chal)",
    re.I,
)
_INTEREST_WORD = re.compile(r"interest|\brates?\b|by[a]+j|ब्याज", re.I)
# What a balance earns is no answer to what it costs to break a deposit or fall below a balance.
ON_A_BALANCE = ("Savings account", "Fixed deposit", GREEN_FD, "NRI fixed deposit", "FCNR deposit")
_CHARGE = re.compile(r"penalt|\bcharges?\b|\bfees?\b|\bfine\b|पेनल्टी|शुल्क|चार्ज|फीस|जुर्माना", re.I)
_STARTS_FROM = re.compile(r"rates start from about (\d+%)")
_OTHER_FIGURE = re.compile(r"loans knowledge base says up to (\d+) rupees")
_NON_CALLABLE = re.compile(r"non[\s-]?call?able|नॉन[\s-]?कॉलेबल", re.I)
# Their balances are in the documents, not among the sheet's savings accounts: Royale Business
# needs ₹5 lakh and Royale for Company Secretaries nothing, not the ₹1 lakh of Royale.
_OTHER_ROYALES = re.compile(
    r"business|current|\bpower\b|secretar|\bicsi\b|\bcs\b|chartered|\bca\b|doctor|pharma|\bagri",
    re.I,
)
_CURRENT = re.compile(r"\bcurrent\b|करंट|करेंट", re.I)
_LOAN = re.compile(r"\bloans?\b|लोन|ऋण", re.I)
_VEHICLE = re.compile(r"vehicle|gaadi|गाड़ी|व्हीकल", re.I)
_VEHICLE_LOANS = {
    "Car loan", "Two-wheeler loan", "Three-wheeler loan", "Tractor loan", "Commercial vehicle loan",
}  # fmt: skip
# "Not my card", "मेरे card की नहीं": the card they hold is not the one they ask about. The "no"
# must end the phrase: "मेरा card नहीं चल रहा" is a card that does not work.
_NOT_MINE = re.compile(
    r"\bnot (?:about )?my (?:own )?(?:credit |debit )?card"
    r"|(?:मेर[ेाी]|\bmer[eai])\s+(?:(?:credit|debit|own)\s+)?(?:card|कार्ड)\s*"
    r"(?:(?:की|का|के|को|ki|ka|ke|ko)\s+)?(?:नहीं|नही|nahi|nahin)\s*(?:[,.!।]|$)",
    re.I,
)


def _item(r: RateRow, one_of_several: bool = False) -> dict[str, Any]:
    value, unit = r.shown
    variant = r.variant.replace("_", " ")
    if one_of_several and variant.startswith(WITH_AN_ACCOUNT) and "Digital" in variant:
        variant = SOME_ACCOUNTS  # all eight were read out (g2, 26 Dec 2026)
    return {
        "id": r.id,
        "product": r.product,
        "variant": variant,
        "tenure": tenure_label(r) or None,
        "value": value,
        "unit": unit or None,
        "note": r.note or None,
        "effective_date": r.effective_date,
    }


def _facts(rows: list[RateRow]) -> list[str]:
    out: set[str] = set()
    for r in rows:
        out |= {str(r.value_min), str(r.value_max)} | ({r.effective_date} - {""})
        out |= {
            str(v)
            for v in (r.tenure_min_days, r.tenure_max_days, r.amount_min, r.amount_max)
            if v is not None
        }
        out |= set(re.findall(r"\d+", tenure_label(r)))  # "up to 15 months" may be said
        # "Minimum 10 rupees, maximum 1,300": without these the reply was stopped and written again
        # (v13, 26 Dec 2026).
        out |= {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", r.note)}
    return sorted(out)


def _answer(
    rows: list[RateRow], note: str = "", say: str | None = None, **extra: Any
) -> ToolResult:
    """`say`: the whole answer, when the bank can write it (rate_answers.py)."""
    data: dict[str, Any] = {"rates": [_item(r, len(rows) > 1) for r in rows]} | extra
    if any(r.category in _BY_PROFILE or r.product == "Loan processing fee" for r in rows):
        data["caveat"] = PROFILE_CAVEAT
    return ToolResult.ok(data | ({"note": note} if note else {}), facts=_facts(rows), say=say)


def _the_cheque_meant(rows: list[RateRow], heard: str | None) -> list[RateRow]:
    """ "मेरा दिया हुआ cheque bounce हो जाए तो?" is the one they wrote. Given both, the LLM once read
    out the charge for a cheque paid in: ₹200 for ₹500 (G8, 26 Dec 2026)."""
    paid_in, written = (bool(p.search(heard or "")) for p in (_PAID_IN, _WRITTEN))
    if paid_in == written:
        return rows
    word = "deposited" if paid_in else "issued"
    return [r for r in rows if word in r.variant] or rows


def _tenures(rows: list[RateRow]) -> str:
    """ "from 7 days to 10 years", by kind when they differ: an NRE deposit starts at 12 months, an
    NRO deposit at 7 days. Read off the mixed list, it was "7 days to 12 months"."""
    kinds: dict[str, list[str]] = {}
    for r in sorted(rows, key=lambda r: (r.tenure_min_days, r.tenure_max_days)):
        kinds.setdefault(r.variant, []).append(tenure_label(r))
    ends = {kind: tenure_ends(labels) for kind, labels in kinds.items()}
    if len(set(ends.values())) == 1:
        return next(iter(ends.values()))
    return "; ".join(f"{kind} {of}" for kind, of in ends.items())


def _deposit_in_general(product: str, rows: list[RateRow], kinds: list[str] | None = None):
    ends = _tenures(rows)
    data = {"product": product, "tenures": ends, "note": IN_GENERAL}
    return ToolResult.ok(data | ({"kinds": kinds} if kinds else {}), facts=re.findall(r"\d+", ends))


def _in_band(rows: list[RateRow], amount: int) -> list[RateRow]:
    """The rows whose amount band holds this amount; a row without a band holds any."""
    return [
        r
        for r in rows
        if (r.amount_min or 0) <= amount and (r.amount_max is None or amount <= r.amount_max)
    ]


async def _callers_card(ctx: ToolContext, product: str, variants: set[str]) -> dict[str, str]:
    """For a verified caller asking about "this card": the card they hold, so the LLM does not
    read out a list of cards they do not have (rehearsal, 24 Dec 2026)."""
    if not product.startswith("Credit card") or ctx.db is None:
        return {}
    if int(ctx.session.auth_level) < 2 or not ctx.session.cif_id:
        return {}
    async with ctx.db.acquire() as conn:
        held = [c["card_type"] for c in await repo.list_credit_cards(conn, ctx.session.cif_id)]
    if not held:
        return {"callers_card": "The caller holds no credit card."}
    names = " and ".join(h or "a card with no name on record" for h in held)
    if any(plain_name(h) in {plain_name(v) for v in variants} for h in held if h):
        return {"callers_card": f"The caller holds {names}. If they mean it, ask again with it."}
    return {
        "callers_card": f"The caller holds {names}. The rate sheet has no figure for it: if they "
        "mean their own card, say that and offer the cards team. Do not list other cards."
    }


async def _turned_down_card(ctx: ToolContext, asked: str) -> ToolResult | None:
    """The caller said "not my card" and the LLM looks up the card they hold all the same: 5 of 8
    runs, whatever the prompt said (r19, 26 Dec 2026). Sent back to the card talked about."""
    heard = ctx.evidence.last_user_transcript or ""
    if not _NOT_MINE.search(heard) or ctx.db is None:
        return None
    if int(ctx.session.auth_level) < 2 or not ctx.session.cif_id:
        return None
    async with ctx.db.acquire() as conn:
        held = [c["card_type"] for c in await repo.list_credit_cards(conn, ctx.session.cif_id)]
    said, own_words = plain_name(asked), plain_name(heard)
    if not any(h and is_named(h, said) and not is_named(h, own_words) for h in held):
        return None
    return ToolResult(
        status=ResultStatus.NEEDS_CLARIFICATION,
        reason=ReasonCode.AMBIGUOUS,
        options=["Altura", "Vetta", "Zenith"],
        data={
            "question": "which card",
            "note": "The caller said they do not mean the card they hold. If another AU card was "
            "talked about earlier in this call, call get_rate with its name now. If none was, "
            "ask which card, naming the options. Say nothing about the card they hold.",
        },
    )


def _more_about(ctx: ToolContext, card: str, asked: str) -> ToolResult | None:
    """The charges of a card this caller has not heard yet, when that is what they want. Live call
    AU-20261226-005960: "tell me more about it" got the same annual fee twice again, and "I have
    no information on rewards", which nobody had asked for."""
    store, heard = ctx.knowledge, ctx.evidence.last_user_transcript
    offered = rate_answers.yes_to_the_offer(store, heard, asked, card)
    told = {charge for name, charge in ctx.session.told if name == card}
    # The card's name alone. "और EMI conversion का charge?" has "और" in it and asks for one thing.
    general = store.match_product(asked) in (None, CARD_FEE)
    general = general and not store.credit_card_charges_named(asked)
    if not offered and not (told and general and rate_answers.wants_more(store, heard, card)):
        return None
    rows = store.charges_of(card, (CARD_FEE, *MORE_ON_A_CARD[CARD_FEE]))
    rest = [r for r in rows if r.product not in told]
    if offered:  # these two, whatever was said before
        rest = store.charges_of(card, rate_answers.OFFERED) + [
            r for r in rest if r.product not in rate_answers.OFFERED
        ]
    now, say = rate_answers.next_charges(store, heard, card, rest, ctx.hindi)
    _tell(ctx, card, now)
    if say and rest:
        return _said_now(rest, len(now), say)
    return _answer(rest or rows, MORE if rest else ALL_TOLD, say, already_told=sorted(told))


def _said_now(rows: list[RateRow], n: int, say: str) -> ToolResult:
    """The bank says the first `n`. The LLM is given only the names of the others: with the figures
    in hand it answered the caller's "yes" itself, and left out the limits (v15, 26 Dec 2026)."""
    left = [r.product for r in rows[n:]]
    return _answer(rows[:n], NEXT if left else "", say, **({"not_said_yet": left} if left else {}))


def _in_force(ctx: ToolContext) -> ToolResult:
    since = max(r.effective_date for r in ctx.knowledge.rates)
    day = spoken_date(date.fromisoformat(since))
    say = f"These rates and charges have been in force since {day}."
    if ctx.hindi:
        say = f"ये rates और charges {day} से लागू हैं।"
    return ToolResult.ok({"in_force_since": since}, facts=[since], say=say)


def _also_say(rows: list[RateRow]) -> str:
    """What makes one figure a complete answer: it is lower with an account, or it is only the top
    of a range. ₹1,399 for the Royale debit card is ₹499 with a Royale account (o44)."""
    row = rows[0]
    lower = len(rows) > 1 or re.search(r"\d rupees|No fee for", row.note)
    if row.product in (DEBIT_FEE, NEW_DEBIT_CARD) and lower:
        return LOWER_WITH_AN_ACCOUNT
    if len(rows) != 1:
        return ""
    if lowest := _STARTS_FROM.search(row.note):
        return f"Say both ends: from about {lowest[1]}, up to {row.value_max}% a year."
    if other := _OTHER_FIGURE.search(
        row.note
    ):  # one is a share, the other an amount: no pick (o30)
        sheet = f"up to {row.value_max}% of the loan amount on the rate sheet"
        return f"Say both: {sheet}, and up to ₹{other[1]} in the loans document."
    return ""


def _from_the_document(lines: list[str]) -> ToolResult:
    figures = {n for line in lines for n in re.findall(r"\d[\d,.]*", line)}
    return ToolResult.ok(
        {"from_the_document": lines, "note": FROM_THE_DOCUMENT}, facts=sorted(figures)
    )


def _lowest_first(rows: list[RateRow]) -> ToolResult:
    data = {"lowest_first": rate_compare.lowest_first(rows), "note": rate_compare.LOWEST}
    if any(r.category == "loan_interest" for r in rows):
        data["caveat"] = f"These are the highest rates the bank charges. {PROFILE_CAVEAT}"
    return ToolResult.ok(data, facts=_facts(rows))


def _some_loan(ctx: ToolContext, asked: str, heard: str | None) -> ToolResult | None:
    """A loan, but not which: "vehicle loan" was told we have no rate, and we have seven."""
    store = ctx.knowledge
    if not _LOAN.search(asked) or NRI.search(asked) or store.match_product(asked):
        return None
    rows = [r for r in store.rates if r.category == "loan_interest"]
    if _VEHICLE.search(asked):
        rows = [r for r in rows if r.product in _VEHICLE_LOANS]
    if rate_compare.compares(heard, asked):
        return _lowest_first(rows)
    if rate_answers.in_general(heard):  # "Vehicle loan की जानकारी दीजिए"
        kinds = list(dict.fromkeys(r.product for r in rows))
        return ToolResult.ok({"kinds": kinds, "note": IN_GENERAL})
    return ToolResult(
        status=ResultStatus.NEEDS_CLARIFICATION,
        reason=ReasonCode.AMBIGUOUS,
        options=list(dict.fromkeys(r.product for r in rows)),
        data={"product": "loan", "question": "which loan"},
    )


def _savings_note(ctx: ToolContext, row: RateRow) -> str:
    """The sheet's rate is for the part of the balance in the slab. "The rate on ₹7 lakh is 3.50%"
    leaves out that the first ₹5 lakh earns less (b03, 26 Dec 2026)."""
    slabs = ctx.knowledge.rows_for(row.product)
    if all(s.value_min == row.value_min for s in slabs if s.amount_min < row.amount_min):
        return f"The whole balance earns {row.value_min}% a year."
    return (
        f"Not the whole balance: only the part above {format_inr(row.amount_min)} earns "
        f"{row.value_min}% a year, and the part below it earns less. Say both, in one sentence."
    )


def _tell(ctx: ToolContext, card: str | None, rows: list[RateRow]) -> None:
    """Remember what the caller has now heard about this card."""
    if card:
        ctx.session.told |= {(card, r.product) for r in rows}


def _only_the_bank_named(heard: str | None) -> bool:
    """ "नहीं, मैं AU Small Finance Bank का पूछ रहा हूँ": the LLM looked up the savings rate."""
    rest, named = _THE_BANK_ITSELF.subn(" ", heard or "")
    return bool(named) and not _NAMES_A_THING.search(rest) and not names_the_green_fd(rest)


def _misheard() -> ToolResult:
    return ToolResult.refused(
        ResultStatus.NOT_FOUND, ReasonCode.NO_APPROVED_CONTENT, data={"note": NAME_MISHEARD}
    )


@tool(ToolName.GET_RATE)
async def get_rate(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    """args: product, variant?, tenure?, amount?. Exact rows from the rates table, or
    needs_clarification when the question matches several rows."""
    store = ctx.knowledge
    # The product words decide the product; the variant ("Visa Gold") only narrows it, so a
    # variant word can never pull in another product ("gold" -> gold loan).
    if not str(args.get("product") or "").strip():
        # The LLM once sent a lookup with nothing in it, and the caller was told we do not have
        # a fee we do have (k10, 25 Dec 2026). The caller's own words say what they want.
        heard_words = ctx.evidence.last_user_transcript or ""
        args = {"tenure": heard_words} | args | {"product": heard_words}
    # {"product": "gold loan", "charge": "foreclosure"}: a field we do not have, dropped until now.
    if more := [str(v) for k, v in args.items() if k not in _FIELDS and v]:
        args = args | {"variant": " ".join([str(args.get("variant") or ""), *more]).strip()}
    asked = " ".join(str(args.get(k) or "") for k in ("product", "variant"))
    if refused := await _turned_down_card(ctx, asked):
        return refused
    heard_words = ctx.evidence.last_user_transcript
    if _SINCE_WHEN.search(f"{asked} {heard_words or ''}"):
        return _in_force(ctx)
    if _only_the_bank_named(heard_words):
        return _misheard()
    product = store.match_product(str(args.get("product") or "")) or store.match_product(asked)
    if product in store.things:  # an account with the charge as the detail: the charge is asked
        product = store.match_product(asked)
    # The charge may come as the detail: {"product": "debit card", "variant": "replacement"}.
    card = {CARD_FEE: "credit card", DEBIT_FEE: "debit card"}.get(product or "", "")
    question = store.match_product(f"{card} {args.get('variant') or ''}") or ""
    if product != XPRESS and (
        question in ASKED_AS_VARIANT
        or question == XPRESS
        or (card and question.lower().startswith(card))
    ):
        product = question
    if product in ("Fixed deposit", "NRI fixed deposit") and (
        _NON_CALLABLE.search(f"{asked} {heard_words or ''}")
    ):
        product = "Non-callable fixed deposit"
    if product == "Fixed deposit" and names_the_green_fd(heard_words):
        product = GREEN_FD
    if product == "Minimum balance" and _OTHER_ROYALES.search(asked) and not NRI.search(asked):
        return _from_the_document(store.business_balances())
    if product == CASH and store.cash_from_an_account(f"{asked} {heard_words or ''}"):
        product = None
    if product in (DEBIT_FEE, NEW_DEBIT_CARD) and store.cash_from_an_account(asked):
        product = None  # not "which debit card?": no answer waits behind it (o54, 26 Dec 2026)
    if product and _CHARGE.search(asked) and not _INTEREST_WORD.search(asked):
        # Interest is no answer to a charge: "Royale savings account" + "non-maintenance charge".
        if product in ON_A_BALANCE:
            product = None
        elif store.rows_for(product)[0].category == "loan_interest":
            product = LOAN_FEE
    if store.new_credit_card(asked):
        product = None  # it was asked "which credit card?", and no answer waits behind it (O55)
    elif product is None and store.names_a_credit_card(asked):
        product = CARD_FEE
    nri = NRI.search(f"{asked} {ctx.evidence.last_user_transcript or ''}")
    if product == "Fixed deposit" and nri:  # the resident rates are not theirs
        product = "FCNR deposit" if "fcnr" in nri[0].lower() else "NRI fixed deposit"
        asked = f"{asked} {nri[0]}"
    elif product and NRI.search(asked) and product not in FOR_NRIS:
        product = product if product.startswith("Credit card") else None
    said = plain_name(asked)
    sheet_only = any(is_named(account, said) for account in ONLY_ON_THE_SHEET)
    if sheet_only and product in (None, "Savings account") and not _INTEREST_WORD.search(asked):
        product = "Minimum balance"
    if store.leaves_out(asked):
        if lines := store.lines_on(asked):
            return _from_the_document(lines)
        product = None  # "personal loan" + "foreclosure": the sheet has no such figure
    elif product is None and (which := _some_loan(ctx, asked, heard_words)):
        return which
    if product is None:
        if lines := store.prices_in_the_document(asked):
            return _from_the_document(lines)
        data: dict[str, Any] = {"note": NOT_ON_THE_SHEET}
        if lines := store.lines_naming(asked):
            data = {"note": DESCRIBED_NOT_PRICED, "from_the_document": lines}
        return ToolResult.refused(ResultStatus.NOT_FOUND, ReasonCode.NO_APPROVED_CONTENT, data=data)
    one_card = store.one_credit_card(asked) if product.startswith("Credit card") else None
    if one_card:
        if more := _more_about(ctx, one_card, asked):
            return more
        # Two charges in one lookup: only the first came back, and the caller was told we do not
        # have the second (3 of 5 runs of v13, 26 Dec 2026). The same when the charge came as the
        # variant: {"product": "Zenith+ credit card", "variant": "late payment fee"}.
        charges = store.credit_card_charges_named(asked)
        found = store.charges_of(one_card, charges)
        if charges and charges != [product] and len(found) == len(charges):
            _tell(ctx, one_card, found)
            say = rate_answers.one_charge(store, heard_words, one_card, found, ctx.hindi)
            return _answer(found, say=say)
    rows = store.rows_for(product)
    if product == XPRESS and NOT_IN_SHEET.search(asked):
        rows = [r for r in rows if r.variant == "Pre-closure"]
    if product == LOAN_FEE:
        fees = store.processing_fees(asked)
        if fees:
            return _answer(fees, _also_say(fees))
        if fees is not None:
            note = (
                "The sheet gives no figure for this loan's processing fee. Do not say it is free: "
                "say the loans team can confirm it."
            )
            return ToolResult.refused(
                ResultStatus.NOT_FOUND, ReasonCode.NO_APPROVED_CONTENT, data={"note": note}
            )
        if _VEHICLE.search(asked):
            rows = [r for r in rows if r.variant.split(" (")[0] in _VEHICLE_LOANS]

    # Variant: senior citizen, or a named card or account type.
    variant_text = str(args.get("variant") or "") + " " + asked
    variants = {r.variant for r in rows}
    if SENIOR.search(variant_text) and "senior_citizen" in variants:
        rows = [r for r in rows if r.variant == "senior_citizen"]
    else:
        said = plain_name(variant_text)
        named = [
            v
            for v in variants
            if v.lower()
            not in ("all", "regular", "individuals", "fixed", "floating", "senior_citizen")
            and is_named(v, said)
        ]
        # "Zenith+" contains "Zenith": the longer name is the one the caller said.
        named = [
            v for v in named if not any(v != o and plain_name(v) in plain_name(o) for o in named)
        ]
        # The LLM sometimes drops the "plus" and passes "Zenith". The caller's own words settle
        # it: the two cards have different fees (rehearsal, 24 Dec 2026).
        heard = plain_name(ctx.evidence.last_user_transcript or "")
        named = [
            next(
                (
                    o
                    for o in variants
                    if plain_name(o) == f"{plain_name(v)} plus" and plain_name(o) in heard
                ),
                v,
            )
            for v in named
        ]
        if "rupay" in said:  # "RuPay Platinum debit card" is not the Platinum Debit Card
            named = [v for v in named if v.startswith("RuPay")] or named
        if not named and product in (DEBIT_FEE, NEW_DEBIT_CARD):
            named = debit_rows_named(variants, said)
            if not named and product == DEBIT_FEE and (lines := store.debit_card_of(said)):
                return _from_the_document(lines)
        if not named and product == "Minimum balance" and NRI.search(asked):
            named = [r.variant for r in rows if NRI.search(f"{r.variant} {r.note}")]
        if product == "Minimum balance" and _CURRENT.search(heard):  # NRE has one of each
            named = [
                f"{v} current account" for v in named if f"{v} current account" in variants
            ] or named
        card = store.card_named(said) if product.startswith("Credit card") else None
        others = [r for r in rows if r.variant.startswith("Other ") or r.variant == "all"]
        if len(variants) == 1 or (card in NOT_RETAIL_CARDS and product == INTEREST):
            others = []
        by_card = variants & {r.variant for r in store.rows_for(CARD_FEE)}  # not an EMI's type
        if card and by_card and card not in variants and "all" not in variants and not others:
            # "Xcite Ace" must not get the markup of "Xcite".
            return ToolResult.refused(
                ResultStatus.NOT_FOUND,
                ReasonCode.NO_APPROVED_CONTENT,
                data={"product": product, "note": f"The sheet does not give this for {card}."},
            )
        if named:
            by_account = [r for r in rows if r.variant.startswith(WITH_AN_ACCOUNT)]
            rows = [r for r in rows if r.variant in named]
            if BY_THE_ACCOUNT in rows[0].note and len(rows) == 1:
                rows += by_account
            wanted = " ".join([*map(str, args.values()), ctx.evidence.last_user_transcript or ""])
            one_fee = _ONE_FEE.search(wanted) and not re.search(r"charges|चार्जेस|शुल्क", wanted, re.I)
            if product in MORE_ON_A_CARD and len(named) == 1 and not one_fee:
                rows += store.more_on_a_card(product, named[0])
                _tell(ctx, one_card, rows[:3])
                say = rate_answers.card_overview(store, heard_words, named[0], rows, ctx.hindi)
                return _said_now(rows, 3, say) if say else _answer(rows, OVERVIEW, say)
        elif others:
            # Vetta's interest is on the "other retail cards" row; asking which card would only
            # send the caller round again. With no card named, the few rows are the answer.
            rows = others if store.card_named(said) else rows
        elif len(variants) > 2 and not ({"regular", "senior_citizen"} >= variants):
            if rate_answers.a_feature_not_a_fee(product, heard_words):
                credit = re.search(r"credit|क्रेडिट", heard_words or "", re.I)
                return ToolResult.ok({"note": NOT_A_FEE_ON_CREDIT_CARDS if credit else NOT_A_FEE})
            known = int(ctx.session.auth_level) >= 2  # then `_callers_card` names their card
            if not known and rate_answers.about_their_own_card(product, heard_words):
                return ToolResult.ok({"note": THEIR_OWN_CARD})
            if rate_answers.to_use_abroad(product, heard_words):
                found = _lowest_first(store.rows_for(rate_answers.MARKUP))
                found.data["charge"] = "foreign currency markup, on what is spent abroad"
                return found
            if rate_compare.compares(heard_words, asked) and not rows[0].tenure_min_days:
                return _lowest_first(rows)
            if lines := store.prices_in_the_document(asked):  # "Platinum World forex markup"
                return _from_the_document(lines)
            if rate_answers.in_general(heard_words) and (
                say := rate_answers.family_overview(product, rows, ctx.hindi)
            ):
                if rate_answers.nothing_more(heard_words):
                    return ToolResult.ok({"overview_of": product}, facts=_facts(rows), say=say)
                return ToolResult.ok(
                    {"overview": say, "note": MORE_THAN_THE_OVERVIEW}, facts=_facts(rows)
                )
            if rate_answers.in_general(heard_words) and rows[0].tenure_min_days:  # FCNR
                return _deposit_in_general(product, rows, sorted(variants))
            return ToolResult(
                status=ResultStatus.NEEDS_CLARIFICATION,
                reason=ReasonCode.AMBIGUOUS,
                options=sorted(v for v in variants if not v.startswith(WITH_AN_ACCOUNT)),
                data={"product": product, "question": "which type"}
                | await _callers_card(ctx, product, variants),
            )

    # An amount with no rate at all: say so before asking for a tenure (c10, 26 Dec 2026).
    amount = amount_asked(str(args.get("amount") or ""), heard_words)
    if amount is not None and not _in_band(rows, amount):
        note = f"The sheet has no rate for this amount. It covers: {rows[-1].note}."
        return ToolResult.refused(
            ResultStatus.NOT_FOUND,
            ReasonCode.NO_APPROVED_CONTENT,
            data={"product": product, "note": note},
        )

    # Tenure: deposits are priced by tenure; ask rather than list every band.
    days = None
    ranges = {(r.tenure_min_days, r.tenure_max_days) for r in rows if r.tenure_min_days}
    if len(ranges) > 1:
        days = parse_tenure_days(str(args.get("tenure") or ""))
        regular = [r for r in rows if r.variant != "senior_citizen"] or rows
        offered = list(dict.fromkeys(tenure_label(r) for r in regular))
        if days is None and rate_compare.compares(heard_words, asked):
            best = rate_compare.highest_first(rows)
            return ToolResult.ok(
                {"highest_first": best, "note": rate_compare.HIGHEST, "caveat": PROFILE_CAVEAT},
                facts=_facts(rows),
            )
        if days is None and rate_answers.in_general(heard_words):
            # It asked "which tenure?" back, 1 time in 7 (v08, 26 Dec 2026).
            return _deposit_in_general(product, regular)
        if days is None:
            return ToolResult(
                status=ResultStatus.NEEDS_CLARIFICATION,
                reason=ReasonCode.AMBIGUOUS,
                options=offered,
                # It may name them: a reply that did was stopped, figure by figure (c08).
                facts=sorted(set(re.findall(r"\d+", " ".join(offered)))),
                data={"product": product, "question": "which tenure"},
            )
        rows = [r for r in rows if r.tenure_min_days <= days <= r.tenure_max_days]
        if not rows:
            # Both ends in words: it asked "which of the available ones?" and named none (D2).
            ends = _tenures(regular)
            return ToolResult.refused(
                ResultStatus.NOT_FOUND,
                ReasonCode.NO_APPROVED_CONTENT,
                options=offered,
                facts=re.findall(r"\d+", " ".join([ends, *offered])),
                data={"product": product, "tenure_days": days, "offered": ends, "note": NOT_FOR_IT},
            )

    if product == CHEQUE_RETURN:
        rows = _the_cheque_meant(rows, heard_words)

    # Amount: savings slabs and deposit bands.
    note = ""
    if amount is not None:
        rows = _in_band(rows, amount) or rows
        if product == "Savings account":
            note = _savings_note(ctx, rows[0])
    elif product == "Savings account":
        note = SAME_ON_EVERY_ACCOUNT
    if {r.variant for r in rows} == {"regular", "senior_citizen"} and not (
        SENIOR.search(f"{variant_text} {heard_words or ''}")
    ):
        rows, note = [r for r in rows if r.variant == "regular"], REGULAR_RATE
    note = note or _also_say(rows)
    of_several = rows[0].category == "loan_interest" or product == GREEN_FD
    if of_several and rate_answers.in_general(heard_words):
        note = f"{note} {ONE_FACT_OF_SEVERAL}".strip()
    say = None
    if one_card:
        _tell(ctx, one_card, rows)
        say = rate_answers.one_charge(store, heard_words, one_card, rows, ctx.hindi)
    elif amount is None:
        say = rate_answers.deposit_rate(heard_words, days, rows, ctx.hindi)
    return _answer(rows, note, say=say)


@tool(ToolName.SEARCH_KNOWLEDGE)
async def search_knowledge(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
    """args: query (English, written by the LLM). Approved passages with their IDs."""
    query = str(args.get("query") or "")
    if card := ctx.knowledge.one_credit_card(query):
        # The passages hold every card's fees in one page; the LLM read it and said "I have no
        # benefits" instead of the figures (v01, 26 Dec 2026). The card's own rows are shorter.
        return await get_rate(ctx, {"product": f"{card} credit card"})
    passages = ctx.knowledge.search(query, k=3)
    if not passages:
        return ToolResult.refused(ResultStatus.NOT_FOUND, ReasonCode.NO_APPROVED_CONTENT)
    facts = sorted({n for p in passages for n in re.findall(r"\d[\d,.]*", p.text)})
    data: dict[str, Any] = {
        "passages": [{"id": p.passage_id, "section": p.section, "text": p.text} for p in passages]
    }
    if rate_answers.in_general(ctx.evidence.last_user_transcript):
        data["note"] = END_WITH_AN_OFFER
    return ToolResult.ok(data, facts=facts)
