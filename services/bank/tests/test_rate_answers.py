"""Rates and fees the bank words itself, and the questions it leaves to the LLM (decision 141)."""

import pytest

from aus_bank.audit.writer import InMemoryAuditWriter
from aus_bank.control.answers import asks_only
from aus_bank.control.context import Session, ToolContext
from aus_bank.control.handlers.knowledge import get_rate, search_knowledge
from aus_bank.control.policy import load_policy
from aus_bank.knowledge.store import KnowledgeStore
from aus_shared.api import TurnEvidence
from aus_shared.envelope import ResultStatus

STORE = KnowledgeStore().load()
FEE, FOREIGN = "credit card annual fee", "credit card foreign currency markup"


async def ask(settings, heard, language="hi-IN", tool=get_rate, **args):
    ctx = ToolContext(
        session=Session("c", "AU-T", "eval_text"),
        evidence=TurnEvidence(last_user_transcript=heard, detected_language=language),
        policy=load_policy(), settings=settings, audit=InMemoryAuditWriter(), knowledge=STORE,
    )  # fmt: skip
    result = await tool(ctx, args)
    assert result.status is ResultStatus.OK
    assert result.data["rates"]  # the LLM still sees the rows, for the next question
    return result.say


@pytest.mark.parametrize(
    ("heard", "args", "say"),
    [
        # The four rate questions of live call AU-20261226-005728.
        (
            "अ जी actually मुझे credit card के बारे में जानना था। मुझे Vetta credit card चाहिए था।",
            {"product": "Vetta credit card"},
            "Vetta credit card की annual fee ₹2,999 है। Foreign currency markup 2.99% है, और "
            "बकाया रकम पर interest 3.75% प्रति माह है। क्या आप late payment या cash withdrawal का "
            "charge भी जानना चाहेंगे?",
        ),
        (
            "क्या आप मुझे Altura की foreign currency के बारे में बताएंगे?",
            {"product": FOREIGN, "variant": "Altura"},
            "Altura credit card पर foreign currency markup 3.49% है।",
        ),
        (
            "उसकी annual fee कितनी है?",
            {"product": FEE, "variant": "Altura"},
            "Altura credit card की annual fee ₹199 है।",
        ),
        (
            "और Xcite की annual fee?",
            {"product": FEE, "variant": "Xcite"},
            "Xcite credit card की annual fee ₹249 है, और taxes अलग से।",
        ),
        (
            "ixigo card की annual fee कितनी है?",
            {"product": FEE, "variant": "ixigo AU"},
            "ixigo AU credit card lifetime free है, इसकी कोई annual fee नहीं है।",
        ),
        (
            "Vetta credit card से cash निकालने पर कितना charge लगता है?",
            {"product": "Vetta cash advance charge"},
            "Vetta credit card से cash निकालने पर 2.5% या ₹500 charge लगता है, जो भी ज़्यादा हो।",
        ),
        (
            "Ek saal ki FD par interest rate kitna hai?",
            {"product": "FD", "tenure": "1 year"},
            "1 साल की FD पर interest rate 6.35% सालाना है। Final rate आपके profile पर निर्भर "
            "करता है।",
        ),
        (
            "Senior citizen ke liye 444 days ki FD ka rate kya hai?",
            {"product": "FD", "variant": "senior citizen", "tenure": "444 days"},
            "444 दिन की FD पर senior citizens के लिए interest rate 7.60% सालाना है। Final rate "
            "आपके profile पर निर्भर करता है।",
        ),
    ],
)  # fmt: skip
async def test_the_bank_words_a_plain_question(settings, heard, args, say):
    assert await ask(settings, heard, **args) == say


@pytest.mark.parametrize(
    ("heard", "args", "say"),
    [
        (
            "What is the annual fee of Zenith plus?",
            {"product": FEE, "variant": "Zenith"},  # the LLM dropped the "plus"
            None,
        ),
        (
            "What does Zenith plus charge if I withdraw cash?",
            {"product": "cash advance charge", "variant": "Zenith+"},
            "The Zenith Plus credit card has no cash withdrawal fee.",
        ),
        (
            "Interest rate on the Zenith card?",
            {"product": "credit card interest", "variant": "Zenith"},
            "Interest on unpaid dues on the Zenith credit card is 3.75% per month.",
        ),
        (
            "What is the FD rate for 18 months?",
            {"product": "FD", "tenure": "18 months"},
            "The rate on an FD for 18 months is 7.00% a year. The final rate depends on your "
            "profile.",
        ),
    ],
)
async def test_in_english(settings, heard, args, say):
    assert await ask(settings, heard, "en-IN", **args) == say


@pytest.mark.parametrize(
    ("heard", "args"),
    [
        ("Vetta और Altura की annual fee?", {"product": FEE, "variant": "Vetta"}),
        ("Vetta की नहीं, Altura की annual fee", {"product": FEE, "variant": "Vetta"}),
        ("Altura की annual fee?", {"product": FEE, "variant": "Vetta"}),  # the wrong card
        ("Annual fee और foreign currency charge?", {"product": FEE, "variant": "Vetta"}),
        ("Vetta की late payment fee कितनी है?", {"product": FEE, "variant": "Vetta"}),
        ("Vetta की annual fee क्यों है?", {"product": FEE, "variant": "Vetta"}),
        ("Vetta की annual fee कब माफ़ होती है?", {"product": FEE, "variant": "Vetta"}),
        ("NOMO की annual fee?", {"product": FEE, "variant": "NOMO"}),  # a one-time joining fee
        ("Vetta के बारे में और बताइए", {"product": "Vetta"}),  # more, not the same again
        ("Vetta के rewards के बारे में बताइए", {"product": "Vetta"}),
        ("LIT card के बारे में बताइए", {"product": "LIT"}),
        ("AU SPONT के बारे में बताइए", {"product": "AU SPONT"}),  # no markup on the sheet
        ("5 lakh ki 1 saal ki FD ka rate?", {"product": "FD", "tenure": "1 year"}),
        ("1 year or 2 years FD rate?", {"product": "FD", "tenure": "1 year"}),
        ("2 saal ki FD ka rate?", {"product": "FD", "tenure": "1 year"}),  # the wrong tenure
        ("Meri 1 saal ki FD ka rate kya hai?", {"product": "FD", "tenure": "1 year"}),
        ("FD ka rate kya hai?", {"product": "FD", "tenure": "1 year"}),
        ("Senior citizen 1 saal ki FD rate?", {"product": "FD", "tenure": "1 year"}),
        ("", {"product": FEE, "variant": "Vetta"}),
        (None, {"product": FEE, "variant": "Vetta"}),
    ],
)
async def test_anything_more_is_left_to_the_llm(settings, heard, args):
    say = await ask(settings, heard, **args)
    if heard and "Senior" in heard:  # the rate named must then be the senior one
        assert say is None or "senior citizens" in say
        assert say is None or "6.85%" in say
    else:
        assert say is None


async def test_a_card_looked_up_in_the_documents(settings):
    said = await ask(
        settings, "Vetta card के बारे में बताइए", tool=search_knowledge, query="Vetta credit card"
    )
    assert said.startswith("Vetta credit card की annual fee ₹2,999 है।")


async def test_every_card_is_worded_from_its_own_row(settings):
    for row in STORE.rows_for("Credit card annual fee"):
        heard = f"{row.variant} card annual fee?"
        say = await ask(settings, heard, "en-IN", product=FEE, variant=row.variant)
        if say is not None:
            fee = f"{int(row.value_min):,}" if row.value_min else "no annual fee"
            assert fee in say and row.variant.replace("+", " Plus") in say


def test_a_long_polite_balance_question_is_still_simple():
    """Live call AU-20261226-005728: "कि" and 17 words sent it to the LLM, with a filler."""
    assert asks_only(
        "balance",
        "Okay ठीक है। क्या आप मुझे बता सकते हैं कि like मेरे bank account में अभी कितने पैसे हैं?",
    )


async def test_the_limits_in_a_note_may_be_said(settings):
    """A late payment fee is "15%, minimum 10 and maximum 1,300 rupees": all from the sheet."""
    ctx = ToolContext(
        session=Session("c", "AU-T", "eval_text"), evidence=TurnEvidence(), policy=load_policy(),
        settings=settings, audit=InMemoryAuditWriter(), knowledge=STORE,
    )  # fmt: skip
    result = await get_rate(ctx, {"product": "late payment fee"})
    assert {"15", "10", "1300"} <= set(result.facts)


BOTH_HI = (
    "Altura credit card पर late payment fee कुल due amount का 15% है, कम से कम ₹10 और ज़्यादा से ज़्यादा "
    "₹1,300। Altura credit card से cash निकालने पर 2.5% या ₹500 charge लगता है, जो भी ज़्यादा हो।"
)


@pytest.mark.parametrize(
    "product",
    [
        "Altura credit card late payment fee",
        "Altura credit card late payment and cash withdrawal charges",
        "Altura credit card cash advance charge",
    ],
)
async def test_yes_to_the_offer_gets_both(settings, product):
    assert await ask(settings, "हाँ, बताइए।", product=product) == BOTH_HI


async def test_the_charge_may_come_as_the_variant(settings):
    """The annual fee came back, and the caller was told the sheet has no late payment fee."""
    args = {"product": "Zenith+ credit card", "variant": "late payment fee"}
    assert await ask(settings, "Yes, tell me more.", "en-IN", **args) == (
        "The late payment fee on the Zenith Plus credit card is 15% of the total due, from ₹10 up "
        "to ₹1,300. The Zenith Plus credit card has no cash withdrawal fee."
    )


async def test_one_of_the_two_offered(settings):
    late = "Altura credit card late payment fee"
    assert (
        await ask(settings, "हाँ, late payment का बताइए", product=late) == BOTH_HI.split(" Alt")[0]
    )


async def test_two_charges_in_one_lookup_both_come_back(settings):
    """Only the first came back, and the caller was told we do not have the second."""
    ctx = ToolContext(
        session=Session("c", "AU-T", "eval_text"), evidence=TurnEvidence(), policy=load_policy(),
        settings=settings, audit=InMemoryAuditWriter(), knowledge=STORE,
    )  # fmt: skip
    for asked, values in (
        ("Altura credit card late payment fee and cash withdrawal charge", ["15", "2.5"]),
        ("Zenith+ annual fee and foreign currency markup", ["4999", "0.99"]),
    ):
        result = await get_rate(ctx, {"product": asked})
        assert [r["value"] for r in result.data["rates"]] == values
