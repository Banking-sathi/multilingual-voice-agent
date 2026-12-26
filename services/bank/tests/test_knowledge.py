"""Rate lookups and passage search against the built knowledge base (kb/built)."""

from contextlib import asynccontextmanager

import pytest

from aus_bank.audit.writer import InMemoryAuditWriter
from aus_bank.control.context import Session, ToolContext
from aus_bank.control.handlers import knowledge
from aus_bank.control.handlers.knowledge import get_rate, search_knowledge
from aus_bank.control.policy import load_policy
from aus_bank.knowledge.store import KnowledgeStore, parse_amount, parse_tenure_days
from aus_shared.api import TurnEvidence
from aus_shared.envelope import ReasonCode, ResultStatus

STORE = KnowledgeStore().load()


def ctx(settings) -> ToolContext:
    return ToolContext(
        session=Session("c", "AU-T", "eval_text"), evidence=TurnEvidence(),
        policy=load_policy(), settings=settings, audit=InMemoryAuditWriter(), knowledge=STORE,
    )  # fmt: skip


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
    assert {i["variant"]: i["value"] for i in r.data["rates"]}["regular"] == rate


async def test_tenure_bands_are_named_in_months(settings):
    r = await get_rate(ctx(settings), {"product": "FD"})
    assert "over 12 months, up to 15 months" in r.options
    r = await get_rate(ctx(settings), {"product": "FD", "tenure": "15 months"})
    assert {"12", "15"} <= set(r.facts)


@pytest.mark.parametrize(
    "args",
    [
        {"product": "car insurance"},
        {"product": "NRE fixed deposit", "tenure": "1 year"},
        {"product": "FD", "tenure": "1 year", "amount": "5 crore"},
    ],
)
async def test_what_the_sheet_does_not_price_gets_no_figure(settings, args):
    r = await get_rate(ctx(settings), args)
    assert r.status is ResultStatus.NOT_FOUND
    assert not r.facts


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


async def test_fd_rate_for_one_year_gives_regular_and_senior(settings):
    r = await get_rate(ctx(settings), {"product": "FD", "tenure": "1 year"})
    assert r.status is ResultStatus.OK
    values = {i["variant"]: i["value"] for i in r.data["rates"]}
    assert values == {"regular": "6.35", "senior citizen": "6.85"}  # AU Bank's sheet
    assert "6.35" in r.facts and "2026-04-23" in r.facts
    assert r.data["caveat"]


async def test_fd_rate_without_tenure_asks_which_tenure(settings):
    r = await get_rate(ctx(settings), {"product": "fixed deposit"})
    assert r.status is ResultStatus.NEEDS_CLARIFICATION
    assert len(r.options) == 12  # the sheet's twelve tenure bands


async def test_senior_variant(settings):
    r = await get_rate(ctx(settings), {"product": "FD", "variant": "senior citizen",
                                       "tenure": "444 days"})  # fmt: skip
    assert [i["value"] for i in r.data["rates"]] == ["7.60"]


@pytest.mark.parametrize(
    "args",
    [
        {"product": "tax saver FD"},
        {"product": "recurring deposit", "tenure": "1 year"},
        {"product": "home loan", "variant": "prepayment charge"},
        {"product": "personal loan foreclosure"},
        {"product": "FD premature withdrawal penalty"},
    ],
)
async def test_what_the_sheet_does_not_price_is_never_given_a_neighbours_figure(args, settings):
    """AU Bank's sheet has no figure for these. Each one used to match a nearby product."""
    r = await get_rate(ctx(settings), args)
    assert r.reason is ReasonCode.NO_APPROVED_CONTENT and not r.facts


async def test_the_one_pre_closure_charge_in_the_sheet_is_still_found(settings):
    r = await get_rate(ctx(settings), {"product": "Xpress Loan", "variant": "Pre-closure"})
    assert [i["value"] for i in r.data["rates"]] == ["3"]


@pytest.mark.parametrize(
    ("said", "fee"), [("Zenith", "7999"), ("Zenith+", "4999"), ("zenith plus", "4999")]
)
async def test_zenith_and_zenith_plus_are_told_apart(said, fee, settings):
    r = await get_rate(ctx(settings), {"product": "credit card annual fee", "variant": said})
    assert [i["value"] for i in r.data["rates"]] == [fee]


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
    ],
)
async def test_a_credit_card_is_found_by_its_name_alone(args, fee, settings):
    """Eval run, 26 Dec 2026: "Vetta" without the word "credit" came back as not found, and the
    caller was told we do not have the fee."""
    r = await get_rate(ctx(settings), args)
    assert r.status is ResultStatus.OK
    assert r.data["rates"][0]["value"] == fee


@pytest.mark.parametrize("product", ["Ananta", "Laksya card", "Vetta insurance", "Royale card"])
async def test_a_name_without_a_credit_card_fee_gets_no_figure(product, settings):
    r = await get_rate(ctx(settings), {"product": product})
    assert r.reason is ReasonCode.NO_APPROVED_CONTENT and not r.facts


async def test_a_card_name_inside_another_word_is_not_a_name(settings):
    r = await get_rate(ctx(settings), {"product": "credit card eligibility"})  # not "LIT"
    assert r.status is ResultStatus.NEEDS_CLARIFICATION


async def test_card_fee_asks_which_card(settings):
    r = await get_rate(ctx(settings), {"product": "debit card annual fee"})
    assert r.status is ResultStatus.NEEDS_CLARIFICATION
    r = await get_rate(ctx(settings), {"product": "debit card annual fee", "variant": "Royale"})
    assert r.data["rates"][0]["value"] == "1399"


async def test_variant_words_never_pull_in_another_product(settings):
    """Regression, 12 Dec: 'Visa Gold' matched gold loan rates."""
    r = await get_rate(
        ctx(settings), {"product": "debit card", "variant": "Visa Gold", "tenure": "annual"}
    )
    assert r.status is ResultStatus.OK
    assert [(i["product"], i["value"]) for i in r.data["rates"]] == [
        ("Debit card annual fee", "349")
    ]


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
    assert [i["value"] for i in r.data["rates"]] == [fee]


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
    assert r.data["rates"][0]["value"] == figure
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
    return {i["product"]: i["value"] for i in r.data["rates"]}, r.data


async def test_a_card_in_general_gets_all_the_sheet_has_on_it(settings):
    """Live call AU-20261226-005468: "tell me about Vetta" got the annual fee and nothing else."""
    got, data = await ask(settings, "Vetta", "आप मुझे Vetta credit card के बारे में बताएंगे?")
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
    got, _ = await ask(settings, card)
    sheet = {r.product: str(r.value_min) for r in STORE.rates if r.variant == card}
    assert sheet.items() <= got.items()
    markup = "Credit card foreign currency markup"
    assert (markup in got) is (markup in sheet)
    assert got["Credit card finance charge"] == ("1.99" if card == "Zenith+" else "3.75")


async def test_a_charge_the_sheet_does_not_give_for_a_card_is_not_its_namesakes(settings):
    r = await get_rate(ctx(settings), {"product": "Xcite Ace foreign currency markup"})
    assert r.status is ResultStatus.NOT_FOUND and not r.facts


async def test_a_debit_card_in_general_gets_its_other_charges(settings):
    got, _ = await ask(settings, "Royale debit card")
    assert got == {
        "Debit card annual fee": "1399",
        "Debit card cross-currency markup": "2.50",
        "Debit card replacement": "300",
    }


async def test_a_search_that_names_two_cards_still_reads_the_documents(settings):
    r = await search_knowledge(ctx(settings), {"query": "compare Vetta and Zenith cards"})
    assert "passages" in r.data


async def test_a_charge_with_no_card_named_gives_the_rule_and_its_exceptions(settings):
    r = await get_rate(ctx(settings), {"product": "credit card cash withdrawal"})
    assert r.status is ResultStatus.OK
    assert {i["variant"]: i["value"] for i in r.data["rates"]} == {
        "all": "2.5", "Zenith+": "0", "AU Traverse": "0"
    }  # fmt: skip
