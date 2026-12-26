"""Rate lookups and passage search against the built knowledge base (kb/built)."""

import re
from contextlib import asynccontextmanager

import pytest

from aus_bank.audit.writer import InMemoryAuditWriter
from aus_bank.control.context import Session, ToolContext
from aus_bank.control.handlers import knowledge
from aus_bank.control.handlers.knowledge import get_rate, search_knowledge
from aus_bank.control.policy import load_policy
from aus_bank.control.registry import get_handler
from aus_bank.knowledge.store import (
    KnowledgeStore,
    amount_asked,
    parse_amount,
    parse_tenure_days,
)
from aus_shared.api import TurnEvidence
from aus_shared.envelope import ReasonCode, ResultStatus
from aus_shared.tools import ToolName

STORE = KnowledgeStore().load()


def ctx(settings) -> ToolContext:
    return ToolContext(
        session=Session("c", "AU-T", "eval_text"), evidence=TurnEvidence(),
        policy=load_policy(), settings=settings, audit=InMemoryAuditWriter(), knowledge=STORE,
    )  # fmt: skip


def bare(value: str) -> str:
    """ "₹1,399" and "7.60%" as plain figures."""
    return "0" if value.startswith("no ") else re.sub(r"[₹%,]", "", value)


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("1 year", 365), ("444 days", 444), ("18 months", 545), ("2 saal", 730), ("400 din", 400),
        ("1 year 6 months", 545), ("1 साल 6 महीने", 545), ("ek saal", 365), ("डेढ़ साल", 545),
        ("dhai saal", 910), ("saadhe teen saal", 1275), ("six months", 180), ("12 माह", 365),
        ("two and a half years", 910), ("1 year and a half", 545), ("१ साल", 365),
        ("1 month 15 days", 45), ("Papa 68 saal ke hain, 15 months ki FD", 455),
        ("5 lakh", None), ("ek FD chahiye", None),
    ],
)  # fmt: skip
def test_tenure_parsing(text, days):
    assert parse_tenure_days(text) == days


@pytest.mark.parametrize(
    ("tenure", "rate"),
    [
        ("45 days", "3.50"), ("3 months", "4.75"), ("6 months", "5.25"), ("7 months", "6.35"),
        ("12 months", "6.35"), ("15 months", "7.10"), ("18 months", "7.00"),
        ("1 year 6 months", "7.00"), ("24 months", "7.00"), ("30 months", "7.10"),
        ("36 months", "7.25"), ("45 months", "7.00"), ("4 years", "6.75"), ("5 years", "6.75"),
    ],
)  # fmt: skip
async def test_every_band_edge_matches_the_sheet(settings, tenure, rate):
    """Review, 26 Dec 2026: 6 months is in "up to 6 months" (5.25), not the band above it."""
    r = await get_rate(ctx(settings), {"product": "FD", "tenure": tenure})
    assert {i["variant"]: bare(i["value"]) for i in r.data["rates"]}["regular"] == rate


async def test_tenure_bands_are_named_in_months(settings):
    r = await get_rate(ctx(settings), {"product": "FD"})
    assert "over 12 months, up to 15 months" in r.options
    r = await get_rate(ctx(settings), {"product": "FD", "tenure": "15 months"})
    assert {"12", "15"} <= set(r.facts)


@pytest.mark.parametrize(
    "args",
    [
        {"product": "car insurance"},
        {"product": "NRI home loan"},
        {"product": "NRE fixed deposit", "tenure": "6 months"},  # they start at 12 months
        {"product": "FD", "tenure": "1 year", "amount": "5 crore"},
    ],
)
async def test_what_the_sheet_does_not_price_gets_no_figure(settings, args):
    r = await get_rate(ctx(settings), args)
    assert r.status is ResultStatus.NOT_FOUND
    assert "rates" not in r.data


@pytest.mark.parametrize(
    "args",
    [
        {"product": "credit card", "variant": "replacement card charge"},
        {"product": "Vetta credit card", "charge": "replacement charge"},
        {"product": "Vetta credit card", "variant": "rent payment fee"},
        {"product": "Zenith credit card", "variant": "add-on card fee"},
        {"product": "credit card balance transfer fee"},
        {"product": "debit card", "variant": "PIN regeneration charge"},
        {"product": "FD", "variant": "समय से पहले तोड़ने पर penalty"},
        {"product": "FCNR deposit", "variant": "breaking charge"},
        {"product": "savings account", "variant": "SMS charges"},
        {"product": "home loan legal charges"},
        {"product": "gold loan", "variant": "valuation charge"},
        {"product": "locker", "variant": "key loss charge"},
        {"product": "cash withdrawal at branch charge"},
        {"product": "locker rent discount", "variant": "savings account"},
        {"product": "locker rent", "variant": "discount by account"},
    ],
)
async def test_a_charge_we_do_not_have_never_gets_a_neighbours_figure(settings, args):
    """26 Dec 2026: these got the annual fee, the interest rate, or "which card is it?"."""
    r = await get_rate(ctx(settings), args)
    assert r.status is ResultStatus.NOT_FOUND
    assert not r.facts and not r.options


@pytest.mark.parametrize(
    ("args", "product"),
    [
        ({"product": "Vetta credit card", "variant": "key charges"}, "Credit card annual fee"),
        ({"product": "home loan balance transfer", "variant": "interest rate"}, "Home loan"),
        ({"product": "home loan balance transfer charges"}, "Loan processing fee"),
    ],
)
async def test_and_what_we_have_is_still_found(settings, args, product):
    r = await get_rate(ctx(settings), args)
    assert r.data["rates"][0]["product"] == product


@pytest.mark.parametrize(
    ("product", "heard", "parts"),
    [
        ("credit card", "Credit card के बारे में बताइए।", ("ixigo AU", "₹199", "₹7,999", "?")),
        (
            "credit cards",
            "Tell me about your credit cards",
            ("no annual fee", "₹7,999 a year", "?"),
        ),
        ("debit card", "मुझे debit card की जानकारी चाहिए", ("₹349", "₹1,399", "18% GST", "Ivy")),
        ("debit cards", "What debit cards do you have? Give me some details", ("₹349", "Eternity")),
        ("locker", "Locker के बारे में बताइए", ("extra large", "₹800", "₹10,000", "गाँव")),
        ("lockers", "Tell me about your lockers.", ("a small one", "₹10,000", "metro")),
    ],
)
async def test_a_whole_family_gets_an_overview_not_a_question_back(settings, product, heard, parts):
    """ "Which one: Altura, Vetta or Zenith?" was all a caller heard (26 Dec 2026)."""
    c = ctx(settings)
    spoken = "hi-IN" if re.search(r"[\u0900-\u097f]", heard) else "en-IN"
    c.evidence = TurnEvidence(last_user_transcript=heard, detected_language=spoken)
    r = await get_rate(c, {"product": product})
    assert r.status is ResultStatus.OK and all(p in r.say for p in parts), r.say
    figures = {n.replace(",", "") for n in re.findall(r"\d[\d,]*", r.say)}
    assert figures <= set(r.facts)


@pytest.mark.parametrize(
    ("product", "heard", "note"),
    [
        ("credit card", "Which of your cards give airport lounge access?", "only fees"),  # k02
        ("credit card", "Credit card की eligibility के बारे में बताइए", "only fees"),
        ("credit card", "मुझे credit card के reward points की जानकारी चाहिए", "only fees"),
        ("debit card", "Debit card की insurance के बारे में बताइए", "only fees"),
        ("locker", "Tell me about the locker discount", "only fees"),
        ("credit card", "I want a credit card for my office team", "asked for something more"),
    ],
)
async def test_the_overview_does_not_replace_a_narrower_answer(settings, product, heard, note):
    r = await look_up(settings, {"product": product}, heard)
    assert r.status is ResultStatus.OK and r.say is None and not r.data.get("rates")
    assert note in r.data["note"]
    if "lounge" not in heard:
        r = await look_up(settings, {"product": product}, f"{heard} और fee कितनी है?")
        assert "only fees" not in r.data.get("note", "")


async def test_lounge_access_at_a_low_charge_is_about_the_lounge(settings):
    heard = "I fly five times a year. Which card has lounge access without high charges?"
    r = await look_up(settings, {"product": "credit card annual fee"}, heard)
    assert "Name every account that has it" in r.data["note"]


@pytest.mark.parametrize(
    ("args", "heard"),
    [
        ({"product": "credit card"}, "Credit card."),
        ({"product": "fixed deposit"}, "FD के interest rate के बारे में बताइए"),
        ({"product": "fixed deposit"}, "₹20,00,000 की FD कम से कम कितने समय की होनी चाहिए?"),
        ({"product": "locker"}, "मुझे locker चाहिए, किराया कितना है?"),
    ],
)
async def test_no_overview_when_it_was_not_asked_for(settings, args, heard):
    r = await look_up(settings, args, heard)
    assert r.status is ResultStatus.NEEDS_CLARIFICATION


@pytest.mark.parametrize(
    ("product", "heard"),
    [
        ("fixed deposit", "Fixed deposit की जानकारी दीजिए।"),
        ("fixed deposits", "Tell me about fixed deposits"),
        ("vehicle loan", "Vehicle loan के बारे में बताइए"),
    ],
)
async def test_a_general_question_is_not_answered_with_which_tenure(settings, product, heard):
    """v08, 26 Dec 2026: 1 time in 7 the caller was only asked "which tenure?"."""
    r = await look_up(settings, {"product": product}, heard)
    assert r.status is ResultStatus.OK and "asked in general" in r.data["note"]


@pytest.mark.parametrize(
    ("product", "heard", "own"),
    [
        ("credit card", "मेरे credit card के बारे में बताइए", True),
        ("debit card", "Give me details of my debit card", True),
        ("credit card", "मुझे अपने लिए credit card की जानकारी चाहिए", False),
        ("credit card", "मेरे credit card की annual fee के बारे में बताइए", False),
    ],
)
async def test_my_card_is_looked_up_and_not_asked_back(settings, product, heard, own):
    r = await look_up(settings, {"product": product}, heard)
    assert ("the card they hold" in r.data.get("note", "")) is own


@pytest.mark.parametrize(
    "heard",
    ["I want a credit card for travelling abroad.", "विदेश घूमने के लिए कौन सा credit card अच्छा है?"],
)
async def test_a_card_to_use_abroad_goes_by_the_markup(settings, heard):
    r = await look_up(settings, {"product": "credit card"}, heard)
    first = r.data["lowest_first"][0]
    assert first["names"] == ["ixigo AU"] and first["value"] in ("0%", "no charge")


@pytest.mark.parametrize(
    ("heard", "ids"),
    [
        ("मेरा दिया हुआ cheque bounce हो जाए तो कितना charge लगेगा?", ["M-09"]),
        ("मैंने किसी को cheque दिया था, वो bounce हो गया", ["M-09"]),
        ("A cheque I gave to someone bounced. What is the charge?", ["M-09"]),
        ("मैंने जो cheque जमा किया था वो bounce हो गया।", ["M-08"]),
        ("मुझे किसी ने cheque दिया था, वो bounce हो गया", ["M-08"]),
        ("The cheque I deposited came back unpaid", ["M-08"]),
        ("Cheque bounce का charge?", ["M-08", "M-09"]),
    ],
)
async def test_the_bounced_cheque_they_mean(settings, heard, ids):
    """The LLM asked for the "outward cheque" and said ₹200 for a cheque the caller had written."""
    args = {"product": "cheque bounce", "variant": "outward cheque"}
    r = await look_up(settings, args, heard)
    assert [x["id"] for x in r.data["rates"]] == ids


@pytest.mark.parametrize("product", ["gold loan", "home loan", "personal loan"])
async def test_a_loan_in_general_ends_with_an_offer_of_more(settings, product):
    r = await look_up(settings, {"product": product}, f"{product} के बारे में बताइए")
    assert "what more they would like to know" in r.data["note"]
    r = await look_up(settings, {"product": product}, f"{product} का interest rate?")
    assert "what more" not in r.data.get("note", "")


@pytest.mark.parametrize(
    ("product", "tenures"),
    [
        ("fixed deposit", "from 7 days to 10 years"),
        ("NRE fixed deposit", "from 12 months to 10 years"),
        # It was "from 7 days to 12 months", which is true of neither.
        ("NRI fixed deposit", "NRO from 7 days to 10 years; NRE from 12 months to 10 years"),
        ("FCNR deposit", "from 12 months to 5 years"),
    ],
)
async def test_the_tenures_of_a_deposit_in_general(settings, product, tenures):
    r = await look_up(settings, {"product": product}, f"{product} के बारे में बताइए")
    assert r.status is ResultStatus.OK and r.data["tenures"] == tenures
    r = await look_up(settings, {"product": "NRI fixed deposit", "tenure": "3 days"}, "3 days")
    assert r.data["offered"] == "NRO from 7 days to 10 years; NRE from 12 months to 10 years"


@pytest.mark.parametrize(
    ("product", "found"),
    [
        ("cheque books", "Cheque book"),
        ("home loans", "Home loan"),
        ("fixed deposits", "Fixed deposit"),
        ("credit cards", "Credit card annual fee"),
        ("lockers", "Locker annual rent"),
    ],
)
def test_more_than_one_is_the_same_product(product, found):
    assert KnowledgeStore().load().match_product(product) == found


async def test_the_gold_loan_fee_is_given_from_both_papers(settings):
    """4 of 5 answers gave only ₹750 and never looked at the sheet's 1% (o30, 26 Dec 2026)."""
    r = await get_rate(ctx(settings), {"product": "gold loan processing fee"})
    assert r.data["rates"][0]["value"] == "1%" and "₹750" in r.data["note"]
    assert "750" in r.facts
    r = await get_rate(ctx(settings), {"product": "home loan processing fee"})
    assert "note" not in r.data


async def test_falling_below_the_balance_is_answered_from_the_document(settings):
    """ "Royale savings account" + "non-maintenance charge" got the savings interest rates (A3)."""
    ask = {"product": "Royale savings account", "charge": "non-maintenance charge"}
    r = await get_rate(ctx(settings), ask)
    assert "maximum ₹600 a month" in r.data["from_the_document"][0]


@pytest.mark.parametrize(("loan", "most"), [("home loan", "2%"), ("personal loan", "4%")])
async def test_the_charges_of_a_loan_are_not_its_interest(settings, loan, most):
    r = await get_rate(ctx(settings), {"product": loan, "variant": "charges"})
    assert [(i["product"], i["value"]) for i in r.data["rates"]] == [("Loan processing fee", most)]


@pytest.mark.parametrize(
    ("args", "values"),
    [
        ({"product": "NRE FD", "tenure": "1 year"}, {"NRE": "6.35"}),
        ({"product": "fixed deposit", "variant": "NRO", "tenure": "6 months"}, {"NRO": "5.25"}),
        ({"product": "NRI FD", "tenure": "3 years"}, {"NRO": "7.25", "NRE": "7.25"}),
        # Senior citizens get no more on these. The resident senior rate was one slip away.
        ({"product": "NRO FD", "variant": "senior citizen", "tenure": "1 year"}, {"NRO": "6.35"}),
        ({"product": "FCNR deposit", "variant": "USD", "tenure": "2 years"}, {"USD": "4.65"}),
        ({"product": "FCNR", "variant": "British pound", "tenure": "18 months"}, {"GBP": "5.00"}),
        ({"product": "NRE account minimum balance"}, {"NRE": "10000"}),
        ({"product": "NRE savings account", "variant": "minimum balance"}, {"NRE": "10000"}),
        ({"product": "NRO current account minimum balance"}, {"NRO current account": "5000"}),
        ({"product": "Royale World minimum balance"}, {"Royale World": "500000"}),
        ({"product": "Royale account minimum balance"}, {"Royale": "100000"}),
    ],
)
async def test_what_the_sheet_gives_for_nris(settings, args, values):
    """Left out of our table until 26 Dec 2026, though the sheet has a page of it."""
    r = await get_rate(ctx(settings), args)
    assert {i["variant"]: bare(i["value"]) for i in r.data["rates"]} == values


async def test_an_nri_who_only_said_fd_is_not_given_the_resident_rates(settings):
    c = ctx(settings)
    c.evidence = TurnEvidence(last_user_transcript="मेरी NRE FD पर 1 साल का rate क्या है?")
    r = await get_rate(c, {"product": "FD", "tenure": "1 year"})
    assert [i["variant"] for i in r.data["rates"]] == ["NRE"]


async def test_a_large_fcnr_deposit_has_its_own_rate(settings):
    ask = {"product": "FCNR deposit", "variant": "USD", "tenure": "1 year"}
    for amount, rate in (("50,000", "5.30"), ("6 lakh", "5.35")):
        r = await get_rate(ctx(settings), ask | {"amount": amount})
        assert [bare(i["value"]) for i in r.data["rates"]] == [rate]


async def test_a_tenure_not_offered_says_what_is(settings):
    r = await get_rate(ctx(settings), {"product": "NRE FD", "tenure": "6 months"})
    assert r.options[0] == "12 months"
    assert r.data["offered"] == "from 12 months to 10 years"


@pytest.mark.parametrize(
    ("product", "tenure", "offered"),
    [
        ("fixed deposit", "5 days", "from 7 days to 10 years"),
        ("fixed deposit", "12 years", "from 7 days to 10 years"),
        ("FCNR deposit USD", "6 months", "from 12 months to 5 years"),
        ("non-callable fixed deposit", "6 months", "from over 12 months to 3 years"),
    ],
)
async def test_the_shortest_and_the_longest_are_named(settings, product, tenure, offered):
    """ "6 months is not available. Which of the available ones?" named none (D2, 26 Dec 2026)."""
    r = await get_rate(ctx(settings), {"product": product, "tenure": tenure})
    assert r.status == "not_found" and r.data["offered"] == offered
    assert set(re.findall(r"\d+", offered)) <= set(r.facts)


async def test_ivy_misheard_as_iv(settings):
    r = await get_rate(ctx(settings), {"product": "minimum balance", "variant": "IV account"})
    assert [i["variant"] for i in r.data["rates"]] == ["Ivy"]


async def test_a_question_may_come_as_the_variant(settings):
    """{"product": "home loan", "variant": "processing fee"} came back with the interest rate."""
    r = await get_rate(ctx(settings), {"product": "home loan", "variant": "processing fee"})
    assert [(i["product"], bare(i["value"])) for i in r.data["rates"]] == [
        ("Loan processing fee", "2")
    ]


@pytest.mark.parametrize(
    ("text", "amount"), [("5 lakh", 500000), ("2 crore", 20000000), ("₹1,50,000", 150000)]
)
def test_amount_parsing(text, amount):
    assert parse_amount(text) == amount


def test_product_matching_prefers_the_longest_phrase():
    assert STORE.match_product("FD") == "Fixed deposit"
    assert STORE.match_product("non-callable FD") == "Non-callable fixed deposit"
    assert STORE.match_product("credit card annual fee") == "Credit card annual fee"
    assert STORE.match_product("सावधि जमा") == "Fixed deposit"


async def test_fd_rate_for_one_year(settings):
    r = await get_rate(ctx(settings), {"product": "FD", "tenure": "1 year"})
    assert r.status is ResultStatus.OK
    values = {i["variant"]: bare(i["value"]) for i in r.data["rates"]}
    assert values == {"regular": "6.35"}  # AU Bank's sheet
    assert "6.35" in r.facts and "2026-04-23" in r.facts
    assert r.data["caveat"]


async def test_fd_rate_without_tenure_asks_which_tenure(settings):
    r = await get_rate(ctx(settings), {"product": "fixed deposit"})
    assert r.status is ResultStatus.NEEDS_CLARIFICATION
    assert len(r.options) == 12  # the sheet's twelve tenure bands


async def test_senior_variant(settings):
    r = await get_rate(ctx(settings), {"product": "FD", "variant": "senior citizen",
                                       "tenure": "444 days"})  # fmt: skip
    assert [bare(i["value"]) for i in r.data["rates"]] == ["7.60"]


@pytest.mark.parametrize(
    "args",
    [
        {"product": "tax saver FD"},
        {"product": "recurring deposit", "tenure": "1 year"},
        {"product": "home loan", "variant": "prepayment charge"},
        {"product": "car loan foreclosure"},
        {"product": "FD premature withdrawal penalty"},
    ],
)
async def test_what_the_sheet_does_not_price_is_never_given_a_neighbours_figure(args, settings):
    """AU Bank's sheet has no figure for these. Each one used to match a nearby product."""
    r = await get_rate(ctx(settings), args)
    assert r.reason is ReasonCode.NO_APPROVED_CONTENT and not r.facts


async def test_the_one_pre_closure_charge_in_the_sheet_is_still_found(settings):
    r = await get_rate(ctx(settings), {"product": "Xpress Loan", "variant": "Pre-closure"})
    assert [bare(i["value"]) for i in r.data["rates"]] == ["3"]


@pytest.mark.parametrize(
    ("said", "fee"), [("Zenith", "7999"), ("Zenith+", "4999"), ("zenith plus", "4999")]
)
async def test_zenith_and_zenith_plus_are_told_apart(said, fee, settings):
    r = await get_rate(ctx(settings), {"product": "credit card annual fee", "variant": said})
    assert [bare(i["value"]) for i in r.data["rates"]] == [fee]


@pytest.mark.parametrize(
    ("args", "fee"),
    [
        ({"product": "Vetta"}, "2999"),
        ({"product": "Vetta card"}, "2999"),
        ({"product": "card", "variant": "Vetta"}, "2999"),
        ({"product": "Vita card"}, "2999"),  # as speech recognition writes it
        ({"product": "वेटा"}, "2999"),
        ({"product": "Altura Plus"}, "499"),
        ({"product": "Zenith+"}, "4999"),
        ({"product": "Janith card"}, "7999"),
        ({"product": "LIT card"}, "0"),
        ({"product": "ixigo"}, "0"),
        ({"product": "Kosmo card"}, "0"),
        ({"product": "Excite Ace card"}, "749"),
        ({"product": "Cosmo"}, "0"),
        ({"product": "ABC next card"}, "0"),
        ({"product": "Instapay credit card"}, "0"),
        ({"product": "business cashback"}, "99"),
    ],
)
async def test_a_credit_card_is_found_by_its_name_alone(args, fee, settings):
    """Eval run, 26 Dec 2026: "Vetta" without the word "credit" came back as not found, and the
    caller was told we do not have the fee."""
    r = await get_rate(ctx(settings), args)
    assert r.status is ResultStatus.OK
    assert bare(r.data["rates"][0]["value"]) == fee


@pytest.mark.parametrize(
    "product",
    ["Ananta", "Laksya card", "Vetta insurance", "Royale card", "corporate salary account"],
)
async def test_a_name_without_a_credit_card_fee_gets_no_figure(product, settings):
    r = await get_rate(ctx(settings), {"product": product})
    assert r.reason is ReasonCode.NO_APPROVED_CONTENT and not r.facts


async def test_a_purchase_is_not_the_purchase_card(settings):
    args = {"product": "credit card foreign currency markup", "variant": "foreign purchase"}
    assert (await get_rate(ctx(settings), args)).status is ResultStatus.NEEDS_CLARIFICATION
    for card in ("AU Purchase", "Corporate"):  # as the options name them
        r = await get_rate(ctx(settings), {"product": "credit card annual fee", "variant": card})
        assert [i["variant"] for i in r.data["rates"]] == [card]


async def test_a_card_name_inside_another_word_is_not_a_name(settings):
    r = await get_rate(ctx(settings), {"product": "credit card eligibility"})  # not "LIT"
    assert r.status is ResultStatus.NEEDS_CLARIFICATION


async def test_card_fee_asks_which_card(settings):
    r = await get_rate(ctx(settings), {"product": "debit card annual fee"})
    assert r.status is ResultStatus.NEEDS_CLARIFICATION
    r = await get_rate(ctx(settings), {"product": "debit card annual fee", "variant": "Royale"})
    assert bare(r.data["rates"][0]["value"]) == "1399"


async def test_variant_words_never_pull_in_another_product(settings):
    """Regression, 12 Dec: 'Visa Gold' matched gold loan rates."""
    r = await get_rate(
        ctx(settings), {"product": "debit card", "variant": "Visa Gold", "tenure": "annual"}
    )
    assert r.status is ResultStatus.OK
    assert {i["product"] for i in r.data["rates"]} == {"Debit card annual fee"}
    assert bare(r.data["rates"][0]["value"]) == "349"


async def test_unknown_product_has_no_approved_content(settings):
    r = await get_rate(ctx(settings), {"product": "bitcoin"})
    assert r.reason is ReasonCode.NO_APPROVED_CONTENT


async def test_search_finds_lounge_access(settings):
    r = await search_knowledge(ctx(settings), {"query": "which card has airport lounge access"})
    assert r.status is ResultStatus.OK
    text = " ".join(p["text"] for p in r.data["passages"]).lower()
    assert "lounge" in text and "royale" in text


async def test_search_understands_hindi_words(settings):
    r = await search_knowledge(ctx(settings), {"query": "bachat khata zero balance"})
    assert r.status is ResultStatus.OK
    assert any("savings" in p["id"] for p in r.data["passages"])


@pytest.mark.parametrize("query", ["Vita credit card", "वीटा कार्ड", "Janith card benefits"])
async def test_search_reads_misheard_card_names(query, settings):
    """Finale demo, 22 Dec 2026: "Vita" and "Janith" found nothing."""
    r = await search_knowledge(ctx(settings), {"query": query})
    assert r.data["rates"][0]["variant"] in ("Vetta", "Zenith")


@pytest.mark.parametrize(
    ("heard", "passed", "fee"),
    [
        ("Zenith plus credit card ki annual fee kitni hai?", "Zenith", "4999"),
        ("What is the fee on the Altura plus card?", "Altura", "499"),
        ("Zenith card ki annual fee?", "Zenith", "7999"),
    ],
)
async def test_the_callers_words_settle_a_dropped_plus(heard, passed, fee, settings):
    """Rehearsal, 24 Dec 2026: the LLM passed "Zenith" for "Zenith plus" and quoted 7,999."""
    c = ctx(settings)
    c.evidence = TurnEvidence(last_user_transcript=heard)
    r = await get_rate(c, {"product": "credit card annual fee", "variant": passed})
    assert [bare(i["value"]) for i in r.data["rates"]] == [fee]


@pytest.mark.parametrize(
    ("heard", "figure"),
    [
        ("Zenith plus credit card ki annual fee kitni hai?", "4999"),
        ("What is the FD rate for 1 year?", "6.35"),
    ],
)
async def test_an_empty_lookup_uses_the_callers_words(heard, figure, settings):
    """Eval run, 25 Dec 2026: get_rate came with no arguments and the caller was told the
    fee is not available."""
    c = ctx(settings)
    c.evidence = TurnEvidence(last_user_transcript=heard)
    r = await get_rate(c, {})
    assert bare(r.data["rates"][0]["value"]) == figure
    assert (await get_rate(ctx(settings), {})).status is ResultStatus.NOT_FOUND


class OneCardDb:
    @asynccontextmanager
    async def acquire(self):
        yield None


@pytest.mark.parametrize(
    ("said", "looked_up", "sent_back"),
    [
        ("नहीं नहीं, मेरे card की नहीं, ये वाले card की।", "Ananta", True),
        ("नहीं नहीं, मेरे card नहीं, आप मुझे यह card की जानकारी दीजिए।", "Ananta", True),
        ("Mere card ki nahi, ye wala card.", "Ananta card", True),
        ("Not my card, the other one.", "Ananta", True),
        ("नहीं, मेरे card की नहीं।", "Vetta", False),  # the right card is looked up
        ("मेरा card नहीं चल रहा, इसकी fee क्या है?", "Ananta", False),  # it does not work
        ("मेरे card की fee क्या है?", "Ananta", False),
        ("Not my card, but tell me about Ananta.", "Ananta", False),  # named by the caller
    ],
)
async def test_a_card_the_caller_turned_down_is_not_looked_up(
    monkeypatch, settings, said, looked_up, sent_back
):
    async def held(_conn, _cif):
        return [{"card_type": "Ananta"}]

    monkeypatch.setattr(knowledge.repo, "list_credit_cards", held)
    c = ctx(settings)
    c.db, c.evidence = OneCardDb(), TurnEvidence(last_user_transcript=said)
    c.session.auth_level, c.session.cif_id = 2, "CIF1"
    r = await knowledge.get_rate(c, {"product": looked_up})
    assert (r.options == ["Altura", "Vetta", "Zenith"]) is sent_back


async def ask(settings, product: str, heard: str = "") -> tuple[dict, dict]:
    c = ctx(settings)
    c.evidence = TurnEvidence(last_user_transcript=heard)
    r = await get_rate(c, {"product": product})
    assert r.status is ResultStatus.OK, r
    return {i["product"]: bare(i["value"]) for i in r.data["rates"]}, r.data


async def test_a_card_in_general_gets_all_the_sheet_has_on_it(settings):
    """Live call AU-20261226-005468: "tell me about Vetta" got the annual fee and nothing else."""
    got, data = await ask(settings, "Vetta", "आप मुझे Vetta credit card समझाएंगे?")
    assert list(got.items())[:3] == [
        ("Credit card annual fee", "2999"),
        ("Credit card foreign currency markup", "2.99"),
        ("Credit card finance charge", "3.75"),
    ]
    assert len(got) == 8 and data["note"]


@pytest.mark.parametrize(
    ("product", "heard", "value"),
    [
        ("Vetta", "Vetta card की annual fee कितनी है?", "2999"),
        ("Vetta", "Vetta card की फीस?", "2999"),
        ("Vetta foreign currency markup", "", "2.99"),
        ("Vetta cash advance", "", "2.5"),
        ("Vetta late payment", "", "15"),
        ("Vetta finance charge", "", "3.75"),
        ("Zenith+ finance charge", "", "1.99"),
        ("Visa Gold debit card cross-currency markup", "", "3.50"),
        ("Zenith+ cash advance", "", "0"),  # the caller was told 2.5%
        ("AU Traverse cash advance", "", "0"),
    ],
)
async def test_one_charge_asked_for_gets_that_charge_only(settings, product, heard, value):
    got, data = await ask(settings, product, heard)
    assert list(got.values()) == [value] and "note" not in data


@pytest.mark.parametrize("card", [r.variant for r in STORE.rows_for("Credit card annual fee")])
async def test_no_card_is_given_another_cards_figure(settings, card):
    got, _ = await ask(settings, f"{card} credit card")
    sheet = {r.product: str(r.value_min) for r in STORE.rates if r.variant == card}
    assert sheet.items() <= got.items()
    markup = "Credit card foreign currency markup"
    assert (markup in got) is (markup in sheet)
    own = {"Zenith+": "1.99", "AU CA": "2.99"}
    if card in ("Corporate", "AU Purchase"):  # 3.75% is for "all other AU retail cards"
        assert "Credit card finance charge" not in got
    else:
        assert got["Credit card finance charge"] == own.get(card, "3.75")


@pytest.mark.parametrize(
    "asked",
    [
        "Insta Pay card foreign currency markup",
        "Corporate card foreign currency markup",
        "Corporate card interest finance charge",  # the 3.75% is for retail cards
    ],
)
async def test_a_charge_the_sheet_does_not_give_for_a_card_is_not_another_cards(settings, asked):
    r = await get_rate(ctx(settings), {"product": asked})
    assert r.status is ResultStatus.NOT_FOUND and not r.facts


@pytest.mark.parametrize("card", ["Xcite Ace", "Xcite Ultra", "AU SPONT", "Business Cashback"])
async def test_the_markup_the_sheet_gives_for_a_series(settings, card):
    """The sheet says "AU SPONT & SwipeUp - Xcite Series of Cards: 3.49%". We told callers with
    these cards that it had no figure (our table was incomplete until 26 Dec 2026)."""
    r = await get_rate(ctx(settings), {"product": f"{card} foreign currency markup"})
    assert [(i["variant"], bare(i["value"])) for i in r.data["rates"]] == [(card, "3.49")]


async def test_a_monthly_fee_is_not_called_yearly(settings):
    got = await get_rate(ctx(settings), {"product": "Business Cashback card annual fee"})
    assert [(bare(i["value"]), i["unit"]) for i in got.data["rates"]] == [("99", "per month")]


async def test_a_debit_card_in_general_gets_its_other_charges(settings):
    got, _ = await ask(settings, "Royale debit card")
    assert got == {
        "Debit card annual fee": "1399",
        "Debit card cross-currency markup": "2.50",
        "Debit card replacement": "300",
    }


async def test_a_search_for_a_corporate_card_finds_it(settings):
    r = await search_knowledge(ctx(settings), {"query": "Corporate credit card fees"})
    assert r.data["rates"][0]["variant"] == "Corporate"


async def test_a_search_that_names_two_cards_still_reads_the_documents(settings):
    r = await search_knowledge(ctx(settings), {"query": "compare Vetta and Zenith cards"})
    assert "passages" in r.data


async def test_a_charge_with_no_card_named_gives_the_rule_and_its_exceptions(settings):
    r = await get_rate(ctx(settings), {"product": "credit card cash withdrawal"})
    assert r.status is ResultStatus.OK
    assert {i["variant"]: bare(i["value"]) for i in r.data["rates"]} == {
        "all": "2.5", "Zenith+": "0", "AU Traverse": "0"
    }  # fmt: skip


# --- every topic in the bank's documents asked once, 26 Dec 2026 ------------------------------
async def look_up(settings, args, heard=None):
    c = ctx(settings)
    c.evidence = TurnEvidence(last_user_transcript=heard)
    return await get_rate(c, args)


@pytest.mark.parametrize(
    ("text", "product"),
    [
        ("credit card overlimit fee", "Credit card overlimit charge"),
        ("exceeding credit card limit", "Credit card overlimit charge"),
        ("spending over the credit limit", "Credit card overlimit charge"),
        ("redeem reward points", "Credit card reward redemption fee"),
        ("new debit card charge", "Debit card replacement"),
        ("duplicate debit card", "Debit card replacement"),
        ("debit card foreign currency markup", "Debit card cross-currency markup"),
        ("debit card annual fee", "Debit card annual fee"),
        ("credit card fee", "Credit card annual fee"),
        ("cheque dishonour charge", "Cheque return charge"),
        ("chequebook charge", "Cheque book"),
        ("DD cancellation", "Demand draft cancellation"),
        ("auto loan", "Car loan"),
        ("loan on credit card", "Xpress Loan or SmartLoan on a credit card"),
        # Not on the sheet: no figure is better than a neighbour's.
        ("credit card replacement", None),
        ("Vetta card replacement charge", None),
        ("debit card cash withdrawal charge", None),
        ("cash withdrawal at other bank ATM", None),
        ("loan against car", None),
        ("business overdraft interest", None),
    ],
)
def test_a_charge_is_never_taken_for_its_neighbour(text, product):
    """ "Credit card overlimit fee" got the annual fee, because "credit card" is the longer name."""
    assert STORE.match_product(text) == product


@pytest.mark.parametrize(
    ("args", "value"),
    [
        ({"product": "debit card", "variant": "replacement charge"}, "300"),
        ({"product": "debit card", "variant": "new card"}, "300"),
        ({"product": "Royale debit card", "variant": "foreign currency markup"}, "2.50"),
        ({"product": "Visa Gold debit card", "variant": "use abroad"}, "3.50"),
        ({"product": "credit card", "variant": "overlimit"}, "2.5"),
        ({"product": "credit card", "variant": "reward redemption"}, "99"),
    ],
)
async def test_the_charge_may_come_as_a_detail_of_the_card(settings, args, value):
    r = await look_up(settings, args)
    first, *rest = r.data["rates"]
    assert bare(first["value"]) == value
    assert all(i["variant"].startswith("with a") for i in rest)  # a new debit card, by account


@pytest.mark.parametrize(
    ("args", "heard"),
    [
        ({"product": "fixed deposit", "variant": "non-callable", "tenure": "3 years",
          "amount": "15000000"}, None),
        ({"product": "fixed deposit", "tenure": "3 years"}, "3 साल की non-callable FD का rate?"),
        ({"product": "NRE fixed deposit", "variant": "non-callable", "tenure": "3 years"}, None),
    ],
)  # fmt: skip
async def test_a_non_callable_deposit_has_its_own_rate(settings, args, heard):
    """It was told "not available", then given the callable rate (c11)."""
    r = await look_up(settings, args, heard)
    assert [bare(i["value"]) for i in r.data["rates"]] == ["7.35"]


async def test_an_amount_with_no_rate_is_said_before_asking_the_tenure(settings):
    r = await look_up(settings, {"product": "fixed deposit", "amount": "50000000"})
    assert r.status is ResultStatus.NOT_FOUND and "3 crore" in r.data["note"]
    r = await look_up(settings, {"product": "savings account", "amount": "1000000000"})
    assert r.status is ResultStatus.NOT_FOUND and "100 crore" in r.data["note"]


@pytest.mark.parametrize(
    ("args", "heard", "best"),
    [
        ({"product": "credit card annual fee"}, "बिना annual fee वाला card कौन सा है?", "ixigo AU"),
        ({"product": "credit card foreign currency markup"},
         "विदेश में खर्च करने पर सबसे कम charge किस credit card पर लगता है?", "ixigo AU"),
        ({"product": "debit card annual fee"}, "Which debit card is free?", "Ivy Debit Card"),
        ({"product": "minimum balance"}, "Which account has the lowest minimum balance?", "BSBDA"),
        ({"product": "loan processing fee"}, "किस loan की processing fee सबसे कम है?", "Gold loan"),
        ({"product": "loan"}, "सबसे कम interest किस loan पर है?", "Car loan, new"),
    ],
)  # fmt: skip
async def test_a_caller_who_compares_gets_the_list_in_order(settings, args, heard, best):
    """They were asked "which card?" (f1, f2)."""
    r = await look_up(settings, args, heard)
    assert r.status is ResultStatus.OK and best in r.data["lowest_first"][0]["names"]


async def test_the_deposit_that_pays_the_most(settings):
    """c08: "which tenure?", and the reply was then stopped for naming one."""
    heard = "FD पर सबसे ज़्यादा interest कितने समय के लिए रखने पर मिलता है?"
    r = await look_up(settings, {"product": "fixed deposit"}, heard)
    best = r.data["highest_first"][0]
    assert (best["value"], best["senior_citizen"]) == ("7.25%", "7.75%")
    assert best["tenure"] == "over 30 months, up to 36 months"
    assert {"7.25", "7.75", "30", "36"} <= set(r.facts)


async def test_a_plain_question_is_still_asked_back(settings):
    r = await look_up(settings, {"product": "credit card"}, "Credit card की annual fee कितनी है?")
    assert r.status is ResultStatus.NEEDS_CLARIFICATION
    r = await look_up(settings, {"product": "FD"}, "FD का rate क्या है?")
    assert r.status is ResultStatus.NEEDS_CLARIFICATION
    assert {"30", "36"} <= set(r.facts)  # the tenures it may name


@pytest.mark.parametrize("asked", ["vehicle loan", "loan", "vehicle loan interest rate"])
async def test_a_loan_without_its_kind_is_asked_for(settings, asked):
    r = await look_up(settings, {"product": asked}, "Vehicle loan पर interest कितना है?")
    assert r.status is ResultStatus.NEEDS_CLARIFICATION and "Car loan" in r.options
    assert ("Personal loan" in r.options) == ("vehicle" not in asked)


@pytest.mark.parametrize(
    ("amount", "words"),
    [("50000", "The whole balance"), ("200000", "The whole balance"),
     ("700000", "part above ₹5,00,000"), ("1500000", "part above ₹10,00,000")],
)  # fmt: skip
async def test_a_savings_rate_is_for_a_part_of_the_balance(settings, amount, words):
    """b03: "the rate on ₹7 lakh is 3.50%". It is, but only on the part above ₹5 lakh."""
    r = await look_up(settings, {"product": "savings account", "amount": amount})
    assert words in r.data["note"]


@pytest.mark.parametrize(
    "args",
    [{"product": "minimum balance", "variant": "Royale Business"},
     {"product": "Royale Business current account minimum balance"},
     {"product": "minimum balance", "variant": "Royale Company Secretary"}],
)  # fmt: skip
async def test_a_business_or_professional_account_is_not_the_savings_account(settings, args):
    """Royale Business needs ₹5 lakh and Royale for Company Secretaries nothing, not ₹1 lakh."""
    r = await look_up(settings, args)
    assert "rates" not in r.data and "₹1 lakh AMB or" not in str(r.data["from_the_document"])


async def test_only_rates_depend_on_the_customer(settings):
    """ "₹10 per NEFT, final terms depend on your profile" (g04)."""
    for product in ("NEFT", "locker", "cheque book", "minimum balance"):
        r = await look_up(settings, {"product": product, "variant": "Royale", "amount": "200000"})
        assert "caveat" not in r.data
    for product in ("personal loan", "personal loan processing fee"):
        assert "caveat" in (await look_up(settings, {"product": product})).data


# --- the 245 questions asked again on the fixes above, 26 Dec 2026 ----------------------------
def ids(r):
    return [i["id"] for i in r.data["rates"]]


@pytest.mark.parametrize(
    ("text", "product"),
    [
        # The longest name won, so all of these got the savings or the loan interest.
        ("Value savings account minimum balance", "Minimum balance"),
        ("savings account cheque bounce charge", "Cheque return charge"),
        ("locker rent savings account", "Locker annual rent"),
        ("savings account NEFT charge", "NEFT transfer"),
        ("Digital savings account debit card fee", "Debit card annual fee"),
        ("loan against property processing fee", "Loan processing fee"),
        ("micro business loan processing fee", "Loan processing fee"),
        # And these must stay as they are.
        ("savings account interest rate", "Savings account"),
        ("savings account for personal use", "Savings account"),
        ("business credit card", "Credit card annual fee"),
        ("personal credit card fee", "Credit card annual fee"),
        ("foreign currency deposit", "FCNR deposit"),
        ("outstation cheque processing charges", "Outstation cheque charge"),
        ("fixed deposit minimum amount", None),  # in the deposits document
    ],
)
def test_a_charge_beats_the_product_it_is_on(text, product):
    assert STORE.match_product(text) == product


@pytest.mark.parametrize(
    ("args", "rows"),
    [
        # "Which loan is the Xpress Loan for?" (f9)
        ({"product": "credit card Xpress Loan processing fee"}, ["P-16"]),
        ({"product": "Xpress Loan", "variant": "processing fee"}, ["P-16"]),
        ({"product": "SmartLoan pre-closure charge"}, ["P-17"]),
        ({"product": "credit card Xpress Loan", "variant": "foreclosure charge"}, ["P-17"]),
        # "Which card?", though the charge is the same on all of them (f11)
        ({"product": "credit card", "variant": "failed autopay charge"}, ["C-33"]),
        ({"product": "credit card auto debit failure"}, ["C-33"]),
        ({"product": "credit card payment bounce charge"}, ["C-33"]),
        # "Do you mean Car loan (used)?" (o29)
        ({"product": "used car loan processing fee"}, ["P-08"]),
        ({"product": "car loan", "variant": "processing fee"}, ["P-07", "P-08"]),
        ({"product": "processing fee", "variant": "bike loan"}, ["P-04"]),
        ({"product": "loan against property processing fee"}, ["P-02"]),
        ({"product": "business loan processing fee"}, ["P-13"]),
        ({"product": "micro business loan processing fee"}, ["P-14", "P-15"]),
        ({"product": "new tractor loan processing fee"}, ["P-09"]),
        ({"product": "personal loan", "variant": "processing fee"}, ["P-03"]),
        # On the rate sheet only: "we have no Eternity account" (o4, o5, o6)
        ({"product": "Eternity savings account"}, ["B-07"]),
        ({"product": "Ivy savings account", "variant": "minimum balance"}, ["B-08"]),
        ({"product": "Student account"}, ["B-14"]),
        ({"product": "Royale World"}, ["B-21"]),
        # The debit card's fee goes by the account it comes with.
        ({"product": "Digital savings account debit card fee"}, ["C-75"]),
        ({"product": "debit card annual fee", "variant": "Kisan account"}, ["C-75"]),
        ({"product": "BSBDA debit card annual fee"}, ["C-76"]),
        ({"product": "debit card replacement", "variant": "Swadesh account"}, ["C-77"]),
        ({"product": "Royale savings account debit card fee"}, ["C-44"]),
        ({"product": "RuPay Platinum debit card fee"}, ["C-41", "C-75", "C-76"]),
        ({"product": "credit card", "variant": "Xpress Loan"}, ["P-16", "P-17"]),
        # The LLM at times puts the charge in a field of its own.
        ({"product": "Zenith+", "charge": "cash withdrawal charge"}, ["C-53"]),
        ({"product": "personal loan", "charge": "processing fee"}, ["P-03"]),
    ],
)
async def test_the_fee_asked_for_is_the_fee_given(settings, args, rows):
    r = await look_up(settings, args)
    assert r.status is ResultStatus.OK and ids(r) == rows


async def test_a_processing_fee_asks_only_what_it_must(settings):
    r = await look_up(settings, {"product": "vehicle loan processing fee"})
    assert r.status is ResultStatus.NEEDS_CLARIFICATION
    assert "Car loan (new)" in r.options and "Personal loan" not in r.options
    r = await look_up(settings, {"product": "commercial vehicle loan processing fee"})
    assert r.status is ResultStatus.OK and ids(r) == ["P-21"]  # missed until 26 Dec 2026
    assert r.data["rates"][0]["value"] == "2% to 3%"


@pytest.mark.parametrize(
    "args",
    [
        {"product": "fixed deposit", "variant": "TDS"},  # "for which tenure?" (l4)
        {"product": "savings account", "variant": "tax on interest"},
        {"product": "home loan", "variant": "foreclosure charge"},  # only "read the charges"
        {"product": "EMI bounce charge"},
    ],
)
async def test_what_the_sheet_leaves_out_may_be_in_the_documents(settings, args):
    """ "Not found" on the sheet was read as "we do not have it"."""
    r = await look_up(settings, args)
    assert r.status is ResultStatus.NOT_FOUND
    assert "approved content" in r.data["note"]


@pytest.mark.parametrize(
    ("args", "words"),
    [
        ({"product": "Gold loan", "variant": "foreclosure charge", "tenure": "2 months"}, "1.5%"),
        ({"product": "gold loan", "charge": "foreclosure charge"}, "1.5%"),
        ({"product": "personal loan", "variant": "foreclosure or prepayment"}, "5%"),
        ({"product": "personal loan late EMI charge"}, "3% per month"),
        ({"product": "fixed deposit", "variant": "minimum deposit"}, "₹1,000"),
        ({"product": "RD minimum instalment"}, "₹100"),
        ({"product": "micro business loan minimum amount"}, "₹2 lakh"),
    ],
)
async def test_a_term_only_the_documents_give_comes_from_them(settings, args, words):
    """1.5% for closing a gold loan within 90 days is in the loans document. Told to look there,
    the agent still said "I do not have it" in one of three runs (i5)."""
    r = await look_up(settings, args)
    assert r.status is ResultStatus.OK and "rates" not in r.data
    assert any(words in line for line in r.data["from_the_document"])


@pytest.mark.parametrize(
    ("args", "heard", "words"),
    [
        ({"product": "rates effective date"}, "ये rates कब से लागू हैं?", "से लागू हैं"),
        ({"product": "fixed deposit"}, "FD के ये rates कब से लागू हैं?", "से लागू हैं"),
        ({"product": "rate sheet"}, "Since when are these rates in force?", "in force since"),
    ],
)
async def test_since_when_the_rates_are_in_force(settings, args, heard, words):
    c = ctx(settings)
    c.evidence = TurnEvidence(last_user_transcript=heard)
    c.session.reply_language = "en-IN" if heard.isascii() else "hi-IN"
    r = await get_rate(c, args)
    assert r.status is ResultStatus.OK and "2026-04-23" in r.facts
    assert "23 April 2026" in r.say and words in r.say


async def test_the_senior_rate_is_given_when_it_is_asked_for(settings):
    """One thing asked, one thing answered: nearly every FD answer added the senior rate."""
    one_year = {"product": "FD", "tenure": "1 year"}
    r = await look_up(settings, one_year, "1 साल की FD पर कितना मिलेगा?")
    assert [bare(i["value"]) for i in r.data["rates"]] == ["6.35"] and "senior" in r.data["note"]
    r = await look_up(settings, one_year, "Senior citizen को 1 साल की FD पर ज़्यादा मिलता है?")
    assert [bare(i["value"]) for i in r.data["rates"]] == ["6.35", "6.85"]


async def test_a_fee_that_is_lower_with_an_account_says_so(settings):
    """₹1,399 for the Royale debit card is ₹499 with a Royale savings account (o44)."""
    r = await look_up(settings, {"product": "Royale debit card", "variant": "annual fee"})
    assert "account" in r.data["note"] and {"1399", "499"} <= set(r.facts)
    for args in ({"product": "RuPay Platinum debit card fee"}, {"product": "new debit card"}):
        r = await look_up(settings, args)
        assert "account" in r.data["note"] and "200" in r.facts
    r = await look_up(settings, {"product": "debit card annual fee"})
    assert r.status is ResultStatus.NEEDS_CLARIFICATION
    assert not any("savings account" in o for o in r.options)  # cards, not accounts
    r = await look_up(settings, {"product": "Ivy debit card annual fee"})
    assert "note" not in r.data


async def test_a_personal_loan_has_a_lowest_rate_too(settings):
    """ "Up to 30%" is right, and leaves out "from about 11%" (h2)."""
    r = await look_up(settings, {"product": "personal loan", "variant": "interest rate"})
    assert "11%" in r.data["note"] and "30%" in r.data["note"]


async def test_a_current_account_is_not_answered_with_the_savings_one(settings):
    """The LLM looked up the NRE savings account for an NRE current account (o56)."""
    args = {"product": "NRE savings account", "variant": "minimum balance"}
    r = await look_up(settings, args, "NRE current account में minimum balance कितना है?")
    assert ids(r) == ["B-22"]
    r = await look_up(settings, args, "NRE savings account में minimum balance कितना है?")
    assert ids(r) == ["B-18"]


@pytest.mark.parametrize(
    ("args", "line"),
    [
        ({"product": "Royale Business Program minimum balance", "variant": "Chartered Accountant"},
         "no minimum balance"),
        (
            {"product": "current account", "variant": "minimum balance basic"},
            "₹10,000 average monthly balance",
        ),
        ({"product": "AU Power Account", "variant": "minimum balance"}, "zero balance"),
    ],
)  # fmt: skip
async def test_a_business_account_s_balance_is_in_the_document(settings, args, line):
    """Not on the sheet, so a Chartered Accountant was told we do not have it (k6)."""
    r = await look_up(settings, args, "Royale Business में minimum balance कितना है?")
    assert any(line in said.lower() for said in r.data["from_the_document"])
    assert "rates" not in r.data


async def test_cash_from_an_atm_is_not_a_credit_card_charge(settings):
    """ "Another bank's ATM" came as the variant, and the 2.5% of a credit card was read out."""
    heard = "दूसरे bank के ATM से cash निकालने पर charge कितना है?"
    for args in ({"product": "cash withdrawal charge", "variant": "other bank ATM"},
                 {"product": "cash withdrawal charge"}):  # fmt: skip
        r = await look_up(settings, args, heard)
        assert r.status == "not_found", args
    r = await look_up(
        settings, {"product": "cash withdrawal charge"}, "Credit card से ATM में cash का charge?"
    )
    assert r.status == "ok"


async def test_savings_interest_is_the_same_on_every_account(settings):
    heard = "सबसे ज़्यादा interest किस savings account पर मिलता है?"
    r = await look_up(settings, {"product": "savings account", "variant": "highest"}, heard)
    assert "every savings account" in r.data["note"]


@pytest.mark.parametrize(
    ("args", "value", "unit"),
    [
        ({"product": "credit card EMI conversion"}, "1%", "of the amount"),
        ({"product": "Royale debit card annual fee"}, "₹1,399", "per year"),
        ({"product": "IMPS", "amount": "5000"}, "₹2.50", "per transfer"),
        ({"product": "ixigo credit card annual fee"}, "no charge", None),
        ({"product": "minimum balance", "variant": "Student"}, "no minimum balance", None),
        ({"product": "minimum balance", "variant": "Value"}, "₹5,000 to ₹10,000", None),
    ],
)  # fmt: skip
async def test_the_figure_comes_ready_to_be_said(settings, args, value, unit):
    """e12: {"value": "1", "unit": "% of the amount"} was said as "₹1"."""
    item = (await look_up(settings, args)).data["rates"][0]
    assert item["value"] == value
    assert unit is None or item["unit"] == unit


@pytest.mark.parametrize(
    ("args", "row"),
    [
        ({"product": "Kisan savings account", "variant": "debit card fee"}, "C-75"),
        ({"product": "BSBDA savings account", "variant": "debit card annual fee"}, "C-76"),
        ({"product": "savings account", "variant": "cheque bounce"}, "M-09"),
    ],
)
async def test_the_charge_may_come_as_the_detail_of_an_account(settings, args, row):
    """The account's name matched first, and its interest rate came back."""
    assert row in ids(await look_up(settings, args))


@pytest.mark.parametrize(
    ("product", "line"),
    [("Vikaas savings account debit card annual fee", "₹200"), ("Aarambh debit card fee", "Free")],
)
async def test_the_card_of_an_account_that_only_its_document_prices(settings, product, line):
    r = await look_up(settings, {"product": product}, "इस account के debit card की fee?")
    assert any(line in said for said in r.data["from_the_document"])


async def test_a_claimed_deposit_rate_is_checked_against_the_best_one(settings):
    """u1: "I read that FDs pay up to 7.90%, is that right?" was asked which tenure."""
    for heard in ("मैंने पढ़ा कि AU Bank में FD पर 7.90% तक मिलता है। सही है?",
                  "Is it true that your FDs pay 9 percent?"):  # fmt: skip
        r = await look_up(settings, {"product": "fixed deposit"}, heard)
        best = r.data["highest_first"][0]
        assert (best["value"], best["senior_citizen"]) == ("7.25%", "7.75%")


async def test_a_long_list_is_cut_to_what_can_be_said(settings):
    """All eight savings accounts were read out for the fee of a debit card (g2), and seven loans
    for the lowest processing fee (i17)."""
    r = await look_up(settings, {"product": "debit card replacement"})
    assert "Senior Citizen" not in str(r.data["rates"]) and "Digital" in str(r.data["rates"])
    r = await look_up(settings, {"product": "Kisan savings account debit card fee"})
    assert "Kisan" in r.data["rates"][0]["variant"]
    heard = "बिना annual fee वाला credit card कौन सा है?"
    r = await look_up(settings, {"product": "credit card annual fee"}, heard)
    top = r.data["lowest_first"][0]
    assert len(r.data["lowest_first"]) <= 4 and len(top["names"]) == 5 and top["and_more"] == 2
    assert not {"Corporate", "AU Purchase"} & set(top["names"])


@pytest.mark.parametrize(
    "args",
    [
        {"product": "debit card", "charge": "cash withdrawal at another bank ATM"},
        {"product": "debit card", "variant": "other bank ATM cash withdrawal charge"},
        {"product": "Visa Gold debit card", "variant": "ATM cash withdrawal"},
    ],
)
async def test_cash_with_a_debit_card_has_no_charge_on_the_sheet(settings, args):
    """o54: the caller was asked which debit card, and no answer waited behind the question."""
    r = await look_up(settings, args, "दूसरे bank के ATM से cash निकालने पर charge कितना है?")
    assert r.status is ResultStatus.NOT_FOUND


async def test_the_fee_of_a_debit_card_is_still_found_beside_cash(settings):
    args = {"product": "Visa Gold debit card", "variant": "annual fee"}
    heard = "Visa Gold debit card की fee और ATM से cash निकालने का charge?"
    assert (await look_up(settings, args, heard)).data["rates"][0]["value"] == "₹349"


async def test_a_yearly_rate_is_worded_for_the_ear(settings):
    r = await look_up(settings, {"product": "fixed deposit", "tenure": "1 year"})
    assert r.data["rates"][0]["unit"] == "per year"


@pytest.mark.parametrize(
    ("passed", "heard", "rupees"),
    [
        ("150000000", "₹150 crore के savings balance पर rate क्या है?", 1_500_000_000),
        ("1500000", "1.5 करोड़ की FD, 3 साल", 15_000_000),
        ("5000000", "₹5,00,000 रखूँ तो?", 500_000),
        ("50 हजार", "पचास हजार", 50_000),
        ("500000", "₹5 lakh रखूँ तो?", 500_000),
        ("200000", "मेरे पास ₹5 lakh हैं, ₹2 lakh की FD", 200_000),  # two amounts: the LLM's
        ("700000", "और 2 साल की?", 700_000),  # none: from an earlier turn
        ("700000", "₹3 lakh और डालूँ तो?", 700_000),  # not a slip in the zeros
    ],
)
def test_a_zero_too_many_or_too_few_is_put_right(passed, heard, rupees):
    """o3, 26 Dec 2026: for "₹150 crore" the LLM looked up ₹15 crore."""
    assert amount_asked(passed, heard) == rupees


async def test_the_savings_rate_for_what_the_caller_said(settings):
    args = {"product": "savings account interest rate", "amount": "150000000"}
    r = await look_up(settings, args, "₹150 crore के savings balance पर rate क्या है?")
    assert r.status is ResultStatus.NOT_FOUND and "the branch quotes the rate" in r.data["note"]


@pytest.mark.parametrize(
    ("product", "line"),
    [
        ("3-in-1 account opening charges", "free of cost"),
        ("AU 3-in-1 account opening fee", "free of cost"),
        ("Platinum World forex markup", "Zero forex markup"),
        ("Platinum World inward remittance charge", "zero charges on inward"),
    ],
)
async def test_a_price_that_only_the_document_states(settings, product, line):
    """j6, 26 Dec 2026: "what does it cost to open?" got "I do not know"; the document says free."""
    r = await look_up(settings, {"product": product})
    assert r.status is ResultStatus.OK
    assert any(line in said for said in r.data["from_the_document"])


@pytest.mark.parametrize(
    "product",
    [
        "fixed deposit premature withdrawal penalty", "recurring deposit interest rate",
        "home loan foreclosure charge", "credit card replacement charge",
        "cash withdrawal at another bank ATM", "tax saver fixed deposit interest rate",
        "mutual fund exit load", "current account interest rate",
    ],
)  # fmt: skip
async def test_a_price_nobody_states_is_still_not_found(settings, product):
    assert (await look_up(settings, {"product": product})).status is ResultStatus.NOT_FOUND


@pytest.mark.parametrize(
    "args",
    [
        {"product": "AU Planet First"},
        {"product": "AU Planet First Green Fixed Deposit", "variant": "interest rate"},
        {"product": "green FD", "tenure": "1 year"},
        {"product": "fixed deposit", "variant": "planet first"},
        {"product": "fixed deposit"},  # the name is only in the caller's own words
    ],
)
async def test_the_green_deposit_has_its_own_rate(settings, args):
    """AU-20261226-008659: it got the ordinary deposit's question about the tenure."""
    r = await look_up(settings, args, "AU Planet First का interest rate कितना है?")
    assert r.status is ResultStatus.OK
    assert [(x["value"], x["unit"]) for x in r.data["rates"]] == [("7.90%", "per year at most")]


async def test_an_ordinary_deposit_does_not_get_the_green_rate(settings):
    r = await look_up(settings, {"product": "fixed deposit", "tenure": "1 year"}, "FD का rate?")
    assert [x["product"] for x in r.data["rates"]] == ["Fixed deposit"]


async def test_the_covid_deposit_is_described_without_the_ordinary_rates(settings):
    """AU-20261227-008743: "not found" was read out as "we have no information on it"."""
    r = await look_up(
        settings, {"product": "COVID shield deposit"}, "COVID Shield deposit का rate?"
    )
    assert r.status is ResultStatus.NOT_FOUND
    [line] = r.data["from_the_document"]
    assert "emergencies" in line and "1,000" in line


async def test_another_products_detail_is_not_a_description(settings):
    r = await look_up(settings, {"product": "cash credit interest rate"}, "Cash credit का rate?")
    assert r.status is ResultStatus.NOT_FOUND
    [line] = r.data["from_the_document"]
    assert line.startswith("Cash Credit")  # not "Interest rate: starts from", a personal loan's


@pytest.mark.parametrize("product", ["interest rate", "savings account interest rate"])
async def test_the_banks_own_name_is_a_misheard_product(settings, product):
    r = await look_up(settings, {"product": product}, "नहीं मैं AU Small Finance Bank का पूछ रहा हूँ।")
    assert r.status is ResultStatus.NOT_FOUND and "misheard" in r.data["note"]


async def test_the_bank_and_a_product_is_an_ordinary_question(settings):
    heard = "AU Small Finance Bank में savings account का interest rate कितना है?"
    r = await look_up(settings, {"product": "savings account interest rate"}, heard)
    assert r.status is ResultStatus.OK


def test_the_tool_name_leads_to_the_look_up():
    """The tests here call it directly, so a helper registered in its place went unseen."""
    assert get_handler(ToolName.GET_RATE) is get_rate
