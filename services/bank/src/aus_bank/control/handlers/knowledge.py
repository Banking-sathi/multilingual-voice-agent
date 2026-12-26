"""Knowledge tools: figures from the rates table, facts from approved passages."""

import re
from typing import Any

from aus_bank.control import rate_answers
from aus_bank.control.context import ToolContext
from aus_bank.control.rate_answers import INTEREST
from aus_bank.control.registry import tool
from aus_bank.core import repository as repo
from aus_bank.knowledge.store import (
    ASKED_AS_VARIANT,
    CARD_FEE,
    FOR_NRIS,
    MORE_ON_A_CARD,
    NOT_IN_SHEET,
    NOT_RETAIL_CARDS,
    NRI,
    SENIOR,
    SHEET_PRE_CLOSURE,
    RateRow,
    is_named,
    parse_amount,
    parse_tenure_days,
    plain_name,
    tenure_label,
)
from aus_shared.envelope import ReasonCode, ResultStatus, ToolResult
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
# "Not my card", "मेरे card की नहीं": the card they hold is not the one they ask about. The "no"
# must end the phrase: "मेरा card नहीं चल रहा" is a card that does not work.
_NOT_MINE = re.compile(
    r"\bnot (?:about )?my (?:own )?(?:credit |debit )?card"
    r"|(?:मेर[ेाी]|\bmer[eai])\s+(?:(?:credit|debit|own)\s+)?(?:card|कार्ड)\s*"
    r"(?:(?:की|का|के|को|ki|ka|ke|ko)\s+)?(?:नहीं|नही|nahi|nahin)\s*(?:[,.!।]|$)",
    re.I,
)


def _item(r: RateRow) -> dict[str, Any]:
    value = str(r.value_min) if r.value_min == r.value_max else f"{r.value_min} to {r.value_max}"
    return {
        "id": r.id,
        "product": r.product,
        "variant": r.variant.replace("_", " "),
        "tenure": tenure_label(r) or None,
        "value": value,
        "unit": r.unit,
        "note": r.note or None,
        "effective_date": r.effective_date,
    }


def _facts(rows: list[RateRow]) -> list[str]:
    out: set[str] = set()
    for r in rows:
        out |= {str(r.value_min), str(r.value_max), r.effective_date}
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
    data: dict[str, Any] = {"rates": [_item(r) for r in rows]} | extra
    if any(r.category != "card_fee" for r in rows):  # a card's fee is the same for everyone
        data["caveat"] = PROFILE_CAVEAT
    return ToolResult.ok(data | ({"note": note} if note else {}), facts=_facts(rows), say=say)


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


def _tell(ctx: ToolContext, card: str | None, rows: list[RateRow]) -> None:
    """Remember what the caller has now heard about this card."""
    if card:
        ctx.session.told |= {(card, r.product) for r in rows}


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
    asked = " ".join(str(args.get(k) or "") for k in ("product", "variant"))
    if refused := await _turned_down_card(ctx, asked):
        return refused
    product = store.match_product(str(args.get("product") or "")) or store.match_product(asked)
    question = store.match_product(str(args.get("variant") or "")) or ""
    if question in ASKED_AS_VARIANT or (product == CARD_FEE and question.startswith("Credit card")):
        product = question
    if product is None and store.names_a_credit_card(asked):
        product = CARD_FEE
    nri = NRI.search(f"{asked} {ctx.evidence.last_user_transcript or ''}")
    if product == "Fixed deposit" and nri:  # the resident rates are not theirs
        product = "FCNR deposit" if "fcnr" in nri[0].lower() else "NRI fixed deposit"
        asked = f"{asked} {nri[0]}"
    elif product and NRI.search(asked) and product not in FOR_NRIS:
        product = product if product.startswith("Credit card") else None
    if NOT_IN_SHEET.search(asked) and not SHEET_PRE_CLOSURE.search(asked):
        product = None  # "personal loan" + "foreclosure": the sheet has no such figure
    if product is None:
        return ToolResult.refused(ResultStatus.NOT_FOUND, ReasonCode.NO_APPROVED_CONTENT)
    heard_words = ctx.evidence.last_user_transcript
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
        if not named and product == "Minimum balance" and NRI.search(asked):
            named = [r.variant for r in rows if NRI.search(f"{r.variant} {r.note}")]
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
            rows = [r for r in rows if r.variant in named]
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
            return ToolResult(
                status=ResultStatus.NEEDS_CLARIFICATION,
                reason=ReasonCode.AMBIGUOUS,
                options=sorted(v for v in variants),
                data={"product": product, "question": "which type"}
                | await _callers_card(ctx, product, variants),
            )

    # Tenure: deposits are priced by tenure; ask rather than list every band.
    days = None
    ranges = {(r.tenure_min_days, r.tenure_max_days) for r in rows if r.tenure_min_days}
    if len(ranges) > 1:
        days = parse_tenure_days(str(args.get("tenure") or ""))
        regular = [r for r in rows if r.variant != "senior_citizen"] or rows
        offered = list(dict.fromkeys(tenure_label(r) for r in regular))
        if days is None:
            return ToolResult(
                status=ResultStatus.NEEDS_CLARIFICATION,
                reason=ReasonCode.AMBIGUOUS,
                options=offered,
                data={"product": product, "question": "which tenure"},
            )
        rows = [r for r in rows if r.tenure_min_days <= days <= r.tenure_max_days]
        if not rows:
            return ToolResult.refused(
                ResultStatus.NOT_FOUND,
                ReasonCode.NO_APPROVED_CONTENT,
                options=offered,
                data={"product": product, "tenure_days": days, "offered": "see options"},
            )

    # Amount: savings slabs and deposit bands.
    amount = parse_amount(str(args.get("amount") or ""))
    if amount is not None and any(r.amount_min is not None for r in rows):
        in_band = [
            r
            for r in rows
            if (r.amount_min or 0) <= amount and (r.amount_max is None or amount <= r.amount_max)
        ]
        if not in_band:  # a 5 crore FD got the rate for below 3 crore (review, 26 Dec 2026)
            return ToolResult.refused(
                ResultStatus.NOT_FOUND,
                ReasonCode.NO_APPROVED_CONTENT,
                data={
                    "product": product,
                    "note": f"The sheet has no rate for this amount. It covers: {rows[0].note}.",
                },
            )
        rows = in_band
    say = None
    if one_card:
        _tell(ctx, one_card, rows)
        say = rate_answers.one_charge(store, heard_words, one_card, rows, ctx.hindi)
    elif amount is None:
        say = rate_answers.deposit_rate(heard_words, days, rows, ctx.hindi)
    return _answer(rows, say=say)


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
    return ToolResult.ok(
        {
            "passages": [
                {"id": p.passage_id, "section": p.section, "text": p.text} for p in passages
            ]
        },
        facts=facts,
    )
