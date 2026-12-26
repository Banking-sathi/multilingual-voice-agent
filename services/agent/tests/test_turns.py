"""Barge-in that ignores backchannels (review against a competitor, 22 Dec 2026).

Pipecat's rule stopped the agent on any two words while it spoke, so "haan haan" or "hmm
okay" cut a sentence off. A backchannel is not an interruption; a stop word always is.
"""

import asyncio

import pytest
from pipecat.frames.frames import BotStartedSpeakingFrame, InterimTranscriptionFrame

from aus_agent.voice.turns import BackchannelAwareStartStrategy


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
        "The A U अल्टुरा Plus and अल्टुरा+ cards"
    )
    assert await spoken("Alturas, Vetta, Zenith+", "sentence") == "Alturas, Vetta, Zenith+"


def test_tts_spells_acronyms_unless_a_dictionary_is_set():
    from aus_agent.config import AgentSettings
    from aus_agent.services import make_tts

    plain = make_tts(AgentSettings(_env_file=None, sarvam_api_key="x"))
    with_dict = make_tts(AgentSettings(_env_file=None, sarvam_api_key="x", sarvam_tts_dict_id="d1"))
    assert plain._text_transforms and not with_dict._text_transforms
    assert with_dict._settings.dict_id == "d1"
