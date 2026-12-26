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


async def ask(settings, heard, language="hi-IN", tool=get_rate, session=None, **args):
    ctx = ToolContext(
        session=session or Session("c", "AU-T", "eval_text"),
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
        ("Vetta के rewards के बारे में बताइए", {"product": "Vetta"}),
        # "Cashback" is a word of another card's name.
        ("Vetta के cashback के बारे में बताइए", {"product": "Vetta"}),
        ("LIT card के बारे में बताइए", {"product": "LIT"}),
        ("NOMO के बारे में बताइए", {"product": "NOMO"}),
        ("Business Cashback card की fee?", {"product": "Business Cashback card fee"}),  # monthly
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


REST = "क्या मैं बाकी charges भी बताऊँ?"
BOTH_HI = (
    "Altura credit card पर late payment fee कुल due amount का 15% है, कम से कम ₹10 और ज़्यादा से ज़्यादा "
    "₹1,300। इससे cash निकालने पर 2.5% या ₹500 charge लगता है, जो भी ज़्यादा हो।"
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
    assert await ask(settings, "हाँ, बताइए।", product=product) == f"{BOTH_HI} {REST}"


async def test_the_charge_may_come_as_the_variant(settings):
    """The annual fee came back, and the caller was told the sheet has no late payment fee."""
    args = {"product": "Zenith+ credit card", "variant": "late payment fee"}
    assert await ask(settings, "Yes, tell me more.", "en-IN", **args) == (
        "The late payment fee on the Zenith Plus credit card is 15% of the total due, from ₹10 up "
        "to ₹1,300. This card has no cash withdrawal fee. Shall I go on with its other charges?"
    )


async def test_one_of_the_two_offered(settings):
    late = "Altura credit card late payment fee"
    assert (
        await ask(settings, "हाँ, late payment का बताइए", product=late) == BOTH_HI.split(" इससे")[0]
    )


async def test_two_charges_in_one_lookup_both_come_back(settings):
    """Only the first came back, and the caller was told we do not have the second."""
    ctx = ToolContext(
        session=Session("c", "AU-T", "eval_text"), evidence=TurnEvidence(), policy=load_policy(),
        settings=settings, audit=InMemoryAuditWriter(), knowledge=STORE,
    )  # fmt: skip
    for asked, values in (
        ("Altura credit card late payment fee and cash withdrawal charge", ["15%", "2.5%"]),
        ("Zenith+ annual fee and foreign currency markup", ["₹4,999", "0.99%"]),
    ):
        result = await get_rate(ctx, {"product": asked})
        assert [r["value"] for r in result.data["rates"]] == values


ALTURA = {"product": "Altura credit card"}
OFFER = "क्या आप late payment या cash withdrawal का charge भी जानना चाहेंगे?"


async def test_more_about_a_card_is_what_was_not_said_yet(settings):
    """Live call AU-20261226-005960: after the annual fee, "tell me more about it" got the same
    fee twice again and "I have no information on rewards or lounge access", which nobody had
    asked about. The sheet has seven more charges for the card."""
    s = Session("c", "AU-T", "eval_text")

    async def say(heard, **args):
        return await ask(settings, heard, session=s, **(args or ALTURA))

    fee = await say("Altura card की annual fee कितनी है?", product=FEE, variant="Altura")
    assert fee == "Altura credit card की annual fee ₹199 है।"
    assert await say("आप इसके बारे में और बताएंगे?") == (
        "Altura credit card पर foreign currency markup 3.49% है। इस पर बकाया रकम का interest "
        f"3.75% प्रति माह है। {OFFER}"
    )
    # "Yes": the LLM looks up either the two charges or the card again.
    assert await say("हाँ हाँ।") == f"{BOTH_HI} {REST}"
    assert await say("जी हाँ, बताइए") == (
        "Altura credit card पर limit से ज़्यादा खर्च होने पर, ऊपर की रकम का 2.5% charge लगता है, कम "
        "से कम ₹500। Cheque या autopay fail होने पर कुल due amount का 2% या ₹500 लगता है, जो भी ज़्यादा "
        "हो। Reward points redeem करने पर हर बार ₹99 लगते हैं, और GST अलग से।"
    )
    assert await say("और क्या?") == (
        "इस card के मुख्य charges मैं बता चुकी हूँ। किसी एक के बारे में फिर से सुनना चाहेंगे?"
    )


async def test_more_in_english(settings):
    s = Session("c", "AU-T", "eval_text")
    for heard, start, end in (
        ("Tell me about the Vetta card", "The Vetta credit card has an annual fee of ₹2,999.",
         "Would you like to know the late payment or the cash withdrawal charge too?"),
        ("What else?", "The late payment fee on the Vetta credit card is 15% of the total due, "
         "from ₹10 up to ₹1,300. Withdrawing cash on this card costs 2.5% or ₹500",
         "Shall I go on with its other charges?"),
        ("Yes please", "Going over the limit on the Vetta credit card costs 2.5%",
         "Redeeming reward points costs ₹99 plus GST each time."),
        ("Anything else?", "Those are the main charges on this card.",
         "Would you like to hear any of them again?"),
    ):  # fmt: skip
        said = await ask(settings, heard, "en-IN", session=s, product="Vetta credit card")
        assert said.startswith(start) and said.endswith(end), said


@pytest.mark.parametrize(
    "args",
    [
        {"product": "Vetta credit card EMI conversion"},
        {"product": "Vetta credit card", "variant": "EMI conversion"},
    ],
)
async def test_and_with_a_charge_named_is_not_more(settings, args):
    """ "और" is "and" as well as "more". The answer had no EMI charge in it."""
    s = Session("c", "AU-T", "eval_text")
    await ask(settings, "Vetta की annual fee?", session=s, product=FEE, variant="Vetta")
    ctx = ToolContext(
        session=s, evidence=TurnEvidence(last_user_transcript="और EMI conversion का charge?"),
        policy=load_policy(), settings=settings, audit=InMemoryAuditWriter(), knowledge=STORE,
    )  # fmt: skip
    rows = (await get_rate(ctx, args)).data["rates"]
    assert {r["variant"] for r in rows} == {"Xpress EMI", "Instant EMI"}


async def test_a_general_question_is_not_cut_short_by_what_was_said(settings):
    """ "Tell me about Vetta" after its fee: the overview, as a whole."""
    s = Session("c", "AU-T", "eval_text")
    await ask(settings, "Vetta की annual fee?", session=s, product=FEE, variant="Vetta")
    said = await ask(settings, "Vetta card के बारे में बताइए", session=s, product="Vetta")
    assert said.startswith("Vetta credit card की annual fee ₹2,999 है। Foreign currency markup")


async def test_what_one_card_was_said_to_cost_is_not_held_against_another(settings):
    s = Session("c", "AU-T", "eval_text")
    await ask(settings, "Vetta card के बारे में बताइए", session=s, product="Vetta")
    said = await ask(settings, "और Zenith के बारे में बताइए", session=s, product="Zenith")
    assert said.startswith("Zenith credit card की annual fee ₹7,999 है।")


async def test_when_the_llm_words_more_it_is_given_only_what_is_new(settings):
    """A question the bank cannot word itself. The LLM gets the rows not said yet, first."""
    s = Session("c", "AU-T", "eval_text")

    async def rows(heard, **args):
        ctx = ToolContext(
            session=s, evidence=TurnEvidence(last_user_transcript=heard), policy=load_policy(),
            settings=settings, audit=InMemoryAuditWriter(), knowledge=STORE,
        )  # fmt: skip
        return (await get_rate(ctx, args)).data

    await rows("LIT card के बारे में बताइए", product="LIT")
    more = await rows("और कुछ बताइए ना, थोड़ा detail में", product="LIT")
    assert [r["product"] for r in more["rates"]][:2] == [
        "Credit card late payment fee", "Credit card cash advance charge",
    ]  # fmt: skip
    assert "Credit card annual fee" in more["already_told"]


async def test_the_llm_is_not_handed_what_the_bank_will_say_next(settings):
    """With every figure in hand it answered "yes" itself and left out the limits (v15)."""
    heard = "Vetta के बारे में बताइए"
    ctx = ToolContext(
        session=Session("c", "AU-T", "eval_text"), policy=load_policy(), settings=settings,
        evidence=TurnEvidence(last_user_transcript=heard, detected_language="hi-IN"),
        audit=InMemoryAuditWriter(), knowledge=STORE,
    )  # fmt: skip
    data = (await get_rate(ctx, {"product": "Vetta"})).data
    assert [r["value"] for r in data["rates"]] == ["₹2,999", "2.99%", "3.75%"]
    assert "Credit card late payment fee" in data["not_said_yet"] and "get_rate" in data["note"]


@pytest.mark.parametrize(
    ("card", "start"),
    [
        ("ABC Flex", "ABC Flex credit card lifetime free है, इसकी कोई annual fee नहीं है। Foreign "
         "currency markup 3.5% है, और"),
        ("ixigo AU", "ixigo AU credit card lifetime free है, इसकी कोई annual fee नहीं है। Foreign "
         "currency markup नहीं लगता, और"),
        ("AU SPONT", None),  # "annual or renewal fee": the LLM explains
    ],
)  # fmt: skip
async def test_an_overview_of_a_free_card(settings, card, start):
    said = await ask(settings, f"{card} card के बारे में बताइए", product=card)
    assert said is None if start is None else said.startswith(start)
