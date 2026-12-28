"""Barge-in that ignores backchannels (review against a competitor, 22 Dec 2026).

Pipecat's rule stopped the agent on any two words while it spoke, so "haan haan" or "hmm
okay" cut a sentence off. A backchannel is not an interruption; a stop word always is.
"""

import asyncio

import pytest
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    InterimTranscriptionFrame,
    ProposedUserStartedSpeakingFrame,
    TranscriptionFrame,
    VADUserStartedSpeakingFrame,
)

from aus_agent.voice.pronounce import as_spoken
from aus_agent.voice.turns import (
    BackchannelAwareStartStrategy,
    ListeningAwareVADStartStrategy,
    unfinished,
)


def _run(text: str, bot_speaking: bool = True, answer_due: bool = False) -> str:
    strategy = BackchannelAwareStartStrategy(min_words=2, answer_due=lambda: answer_due)
    seen: list[str] = []

    async def started() -> None:
        seen.append("interrupt")

    async def reset() -> None:
        seen.append("ignored")

    strategy.report_user_turn_started = started
    strategy.trigger_reset_aggregation = reset

    async def go() -> None:
        if bot_speaking:
            await strategy.process_frame(BotStartedSpeakingFrame())
        await strategy.process_frame(InterimTranscriptionFrame(text, "u", "t"))

    asyncio.run(go())
    return seen[-1]


@pytest.mark.parametrize(
    "text", ["haan haan", "hmm okay", "ji ji", "achha theek hai", "हाँ जी", "हम्म", "ok ok right"]
)
def test_backchannels_do_not_interrupt(text):
    assert _run(text) == "ignored"


@pytest.mark.parametrize("text", ["nahi", "ruko", "wait", "stop", "hello", "नहीं", "रुकिए"])
def test_a_stop_word_interrupts_at_once(text):
    assert _run(text) == "interrupt"


@pytest.mark.parametrize("text", ["mera card block karo", "what is the fee", "haan but which card"])
def test_real_words_interrupt(text):
    assert _run(text) == "interrupt"


def test_any_word_starts_a_turn_when_the_agent_is_quiet():
    assert _run("haan", bot_speaking=False) == "interrupt"


@pytest.mark.parametrize("text", ["haan", "जी yes sir.", "ठीक है"])
def test_an_awaited_yes_counts_even_over_the_reminder(text):
    """Simulated call, 25 Dec 2026: "जी yes sir" met "please say yes or no" and was dropped."""
    assert _run(text) == "ignored"
    assert _run(text, answer_due=True) == "interrupt"


# --- words over the agent (review of the real calls, 29 Dec 2026) ----------------------


def test_words_that_do_not_interrupt_are_handed_over_once():
    kept: list[str] = []
    strategy = BackchannelAwareStartStrategy(min_words=2, ignored=kept.append)

    async def go() -> None:
        await strategy.process_frame(BotStartedSpeakingFrame())
        await strategy.process_frame(InterimTranscriptionFrame("हाँ", "u", "t"))
        await strategy.process_frame(TranscriptionFrame("हाँ।", "u", "t"))
        await strategy.process_frame(TranscriptionFrame("।", "u", "t"))

    asyncio.run(go())
    assert kept == ["हाँ।"]


@pytest.mark.parametrize(
    ("heard", "answer_due", "stops"),
    [
        ("हाँ हाँ, ठीक है", False, False),
        ("haan haan", False, False),
        ("हाँ लेकिन मेरा", False, True),
        ("", False, True),  # nothing written down yet: as before
        ("हाँ हाँ", True, True),  # a yes we are waiting for
    ],
)
def test_a_second_of_listening_sounds_does_not_cut_the_agent_off(heard, answer_due, stops):
    strategy, seen = ListeningAwareVADStartStrategy(answer_due=lambda: answer_due), []

    async def started() -> None:
        seen.append("stopped")

    strategy.report_user_turn_started = started

    async def go() -> None:
        await strategy.process_frame(BotStartedSpeakingFrame())
        await strategy.process_frame(ProposedUserStartedSpeakingFrame())
        if heard:
            await strategy.process_frame(InterimTranscriptionFrame(heard, "u", "t"))
        await strategy.process_frame(VADUserStartedSpeakingFrame(start_secs=0.8))

    asyncio.run(go())
    assert bool(seen) is stops


@pytest.mark.parametrize(
    ("said", "more_to_come"),
    [
        ("Actually मुझे.", True),
        ("अच्छा आप.", True),
        ("जी actually मुझे", True),
        ("क्या बाद में हम लोग A U?", True),
        ("balance बता दो मुझे।", False),
        ("कितना देना है मुझे।", False),
        ("कौन हैं आप?", False),
        ("What is AU?", False),
        ("I want to open a savings account with AU.", False),
        ("Can I?", False),
        ("हाँ।", False),
    ],
)
def test_a_line_that_has_not_said_what_it_wants(said, more_to_come):
    """ "Actually मुझे." got "जी, बताइए" in the middle of the caller's sentence
    (AU-20261227-009311)."""
    assert unfinished(said) is more_to_come


# --- acronyms for the voice only -------------------------------------------------------


def test_acronyms_are_spelled_for_the_voice():
    from aus_agent.voice.pronounce import spell_acronyms

    assert spell_acronyms("AU Small Finance Bank, EMI and UPI.") == (
        "A U Small Finance Bank, E M I and U P I."
    )
    assert spell_acronyms("आपका AU card") == "आपका A U card"
    # words that merely contain the letters are left alone
    assert spell_acronyms("AUTO, EMIs, Australia, au revoir") == "AUTO, EMIs, Australia, au revoir"


async def test_a_name_the_voice_gets_wrong_is_spelled_the_way_it_sounds():
    """The voice said "Altude" and "Altitude" for "Altura", a card callers ask about
    (simulated calls, 26 Dec 2026). Only the voice service sees the other spelling."""
    from aus_agent.voice.pronounce import spell_acronyms_transform as spoken

    assert await spoken("Altura credit card की annual fee ₹199 है।", "sentence") == (
        "अल्टुरा credit card की annual fee ₹199 है।"
    )
    assert await spoken("The AU ALTURA Plus and Altura+ cards", "sentence") == (
        "The A U अल्टुरा Plus and अल्टुरा Plus cards"
    )
    assert await spoken("Alturas, Vetta, Zenith+", "sentence") == "Alturas, Vetta, Zenith Plus"


def test_short_forms_are_said_the_way_people_say_them():
    """Spoken by the live voice and written down word for word (29 Dec 2026): NRE, NRO, FCNR,
    BSBDA, GST and 20 more are spelled out by the voice itself, but "PIN" was "P I N", and "EMIs"
    in Hindi was "E M I zed"."""
    from aus_agent.voice.pronounce import as_spoken

    assert as_spoken("Never share your PIN, CVV or OTP.") == "Never share your pin, CVV or OTP."
    assert as_spoken("PIN code") == "pin code"
    # Hindi has no English plural: "26 EMI बाकी हैं"
    assert as_spoken("26 EMIs बाकी हैं।") == "26 EMI बाकी हैं।"
    assert as_spoken("आपकी FDs की जानकारी") == "आपकी FD की जानकारी"
    # money
    assert as_spoken("held in USD, EUR, GBP or CAD, helping you") == (
        "held in US dollars, euros, pounds or Canadian dollars, helping you"
    )
    assert as_spoken("यह केवल USD, EUR, GBP या CAD में होता है।") == (
        "यह केवल US dollar, euro, pound या Canadian dollar में होता है।"
    )
    assert as_spoken("deposits below USD 5,00,000, and more") == (
        "deposits below 5,00,000 US dollars, and more"
    )
    assert as_spoken("सालाना USD 1 million तक है।") == "सालाना 1 million US dollar तक है।"
    assert as_spoken("a 2-year USD FCNR deposit") == "a 2-year US dollar FCNR deposit"
    # an English plural was "E M I S"
    assert as_spoken("You have 26 EMIs left.") == "You have 26 E M I's left."
    assert as_spoken("Which of your FDs?") == "Which of your F D's?"
    # brackets were read out: "F C N R left parenthesis B right parenthesis"
    assert as_spoken("An FCNR (B) deposit") == "An FCNR B deposit"
    assert as_spoken("shop (POS) payments") == "shop POS payments"
    assert as_spoken("Section 10(32) के तहत") == "Section 10 32 के तहत"
    assert as_spoken("a card (with no annual fee) for you") == "a card, with no annual fee, for you"
    assert as_spoken("It is free (for the first year).") == "It is free, for the first year."
    # left alone
    assert as_spoken("SPINE, PINK, USDA, NRE") == "SPINE, PINK, USDA, NRE"


@pytest.mark.parametrize(
    ("written", "said"),
    [
        # after every card action: one 12-digit number to a voice
        ("Your reference number is AUC261226757582.",
         "Your reference number is A U C, 2 6 1 2, 2 6 7 5, 7 5 8 2."),
        ("Reference number AUC261226757582 है।",
         "Reference number A U C, 2 6 1 2, 2 6 7 5, 7 5 8 2 है।"),
        # phone numbers, with the dashes of the bank's papers
        ("अमेरिका से +91-1417141000 या +91-1416673220 पर",
         "अमेरिका से plus 9 1, 1 4 1 7 1, 4 1 0 0 0 या plus 9 1, 1 4 1 6 6, 7 3 2 2 0 पर"),
        ("Call 1800-1200-1200.", "Call 1 8 0 0, 1 2 0 0, 1 2 0 0."),
        ("0141-7141000 पर", "0 1 4 1, 7 1 4 1, 0 0 0 पर"),
        ("mobile number 9876543210 hai", "mobile number 9 8 7 6 5, 4 3 2 1 0 hai"),
        ("The ARN is ARN-124591.", "The ARN is ARN 1 2 4 5 9 1."),
        # the bank's own app
        ("AU 0101 app में", "AU 0 1 0 1 app में"),
        ("आप nriservices@aubank.in पर email करें।",
         "आप N R I services at A U bank dot in पर email करें।"),
        ("Write to customercare@aubank.in.", "Write to customer care at A U bank dot in."),
        ("App में Investments > Equity Trading पर", "App में Investments, फिर Equity Trading पर"),
        ("Open Investments > Equity Trading", "Open Investments, then Equity Trading"),
        ("For 4–5 trips a year", "For 4 to 5 trips a year"),
        ("2-3 दिन में", "2 से 3 दिन में"),
        ("open 24x7 for you", "open 24 hours, 7 days a week for you"),
        ("interest rate ₹6.75% प्रति वर्ष", "interest rate 6 point 7 5 percent प्रति वर्ष"),
        ("Insights & Investment", "Insights and Investment"),
        ("Rs. 500 a year", "₹500 a year"),
        ("**Digital** account", "Digital account"),
    ],
)  # fmt: skip
def test_what_is_written_for_the_eye_is_said_for_the_ear(written, said):
    from aus_agent.voice.pronounce import as_spoken

    assert as_spoken(written) == said


@pytest.mark.parametrize(
    ("written", "said"),
    [
        # heard as "छह दशमलव तीन पाँच", a newsreader's word
        ("1 साल की FD पर 6.35% per year है।", "1 साल की FD पर 6 point 3 5 percent per year है।"),
        ("rate 7.00% है", "rate 7% है"),
        # the ending of a card or deposit, however it is put
        ("7824 से खत्म होने वाली FD", "7 8 2 4 से खत्म होने वाली FD"),
        ("4521 वाला account", "4 5 2 1 वाला account"),
        ("₹5000 वाला plan", "₹5000 वाला plan"),
        ("2027 वाली FD", "2027 वाली FD"),
        ("rate 7.90% है", "rate 7 point 9 percent है"),
        ("GST 18% है", "GST 18% है"),
        ("The rate is 7.00% per year.", "The rate is 7% per year."),
        ("The rate is 6.35% per year.", "The rate is 6.35% per year."),
        ("from 2.50% to 6.75%", "from 2.5% to 6.75%"),
        # heard as "दो दशमलव पाँच रुपये", "two point five rupees"
        ("Charge ₹2.50 per transfer है।", "Charge ₹2 और 50 पैसे per transfer है।"),
        ("The charge is ₹2.50 per transfer.", "The charge is ₹2 and 50 paise per transfer."),
        ("आपका balance ₹2,05,023.35 है।", "आपका balance ₹2,05,023 और 35 पैसे है।"),
        ("The fee is ₹0.05.", "The fee is 5 paise."),
        ("It is ₹99.00 now", "It is ₹99 now"),
        ("शुल्क ₹2.50 आहे", "शुल्क ₹2 आणि 50 पैसे आहे"),
        # heard as "एक दशमलव पाँच करोड़"
        ("₹1.5 crore की FD", "डेढ़ करोड़ रुपये की FD"),
        ("₹2.5 lakh तक", "ढाई लाख रुपये तक"),
        ("₹1.5 करोड़ रुपये की FD", "डेढ़ करोड़ रुपये की FD"),
        ("An FD of ₹1.5 crore", "An FD of ₹1.5 crore"),
        ("₹3.5 crore की FD", "₹3.5 crore की FD"),
        ("ABC Nxt card", "ABC Next card"),
    ],
)  # fmt: skip
def test_rates_and_amounts_are_said_the_way_people_say_them(written, said):
    """Each was spoken by the live voice and written down word for word (29 Dec 2026)."""
    from aus_agent.voice.pronounce import as_spoken

    assert as_spoken(written) == said


@pytest.mark.parametrize(
    "text",
    [
        "₹31,94,305 हैं", "6.35% per year", "a 12-month FD", "the 3-in-1 account",
        "15 May 2027 को", "card ending 5 4 6 4", "₹25 per transfer", "7 days से 10 years तक",
        "press 1 for yes and 2 for no", "₹1.5 crore", "18 months, 7.25%", "zero-balance",
        "₹1,00,000 से ₹10,00,000", "Section 80C",
    ],
)  # fmt: skip
def test_figures_that_are_already_right_are_left_alone(text):
    from aus_agent.voice.pronounce import as_spoken

    assert as_spoken(text) == text


def test_tts_spells_acronyms_unless_a_dictionary_is_set():
    from aus_agent.config import AgentSettings
    from aus_agent.services import make_tts

    plain = make_tts(AgentSettings(_env_file=None, sarvam_api_key="x"))
    with_dict = make_tts(AgentSettings(_env_file=None, sarvam_api_key="x", sarvam_tts_dict_id="d1"))
    assert plain._text_transforms and not with_dict._text_transforms
    assert with_dict._settings.dict_id == "d1"


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("7.87% p.a. पर", "7 point 8 7 percent per year पर"),
        ("Zenith+ credit card", "Zenith Plus credit card"),
        ("family/group level पर", "family या group level पर"),
        ("NRE/NRO accounts", "NRE or NRO accounts"),
        ("your card ending 6712.", "your card ending 6 7 1 2."),
        ("6712 पर खत्म होने वाला card", "6 7 1 2 पर खत्म होने वाला card"),
        ("24/7, ₹6,712 और 2026", "24 घंटे, सातों दिन, ₹6,712 और 2026"),
    ],
)
def test_written_forms_are_said_as_a_person_would(written, said):
    assert as_spoken(written) == said
