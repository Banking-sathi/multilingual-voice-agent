"""A caller who simply speaks another language (decision 136), on the real pipeline with
stand-ins for speech, the LLM and the language check."""

import asyncio
import importlib.util
import time
from pathlib import Path

import pytest
from pipecat.frames.frames import (
    InputAudioRawFrame,
    ProposedUserStartedSpeakingFrame,
    ProposedUserStoppedSpeakingFrame,
    TranscriptionFrame,
)

from aus_agent.language import ReplyLanguage as R
from aus_agent.voice import call as call_module
from aus_agent.voice import ear
from aus_agent.voice.ear import Heard, LanguageEar

_spec = importlib.util.spec_from_file_location(
    "live_pipeline", Path(__file__).with_name("test_live_pipeline.py")
)
live = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(live)

TAMIL = "என் account balance எவ்வளவு?"
AS_HINDI = "एन अकाउंट बैलेंस एवला"  # what speech-to-text set to Hindi made of it


class Check:
    """Hears what it is told to, after `delay` seconds."""

    def __init__(self, *heard, delay=0.0):
        self.heard, self.delay, self.sent = list(heard), delay, []

    async def connect(self): ...

    async def close(self): ...

    async def hear(self, audio, sample_rate):
        self.sent.append(len(audio) / 2 / sample_rate)
        heard = self.heard.pop(0) if len(self.heard) > 1 else self.heard[0]
        await asyncio.sleep(self.delay)
        if isinstance(heard, Exception):
            raise heard
        return heard


async def speaks(worker, text, seconds=1.0):
    await worker.queue_frame(ProposedUserStartedSpeakingFrame())
    for _ in range(int(seconds * 10)):
        await worker.queue_frame(InputAudioRawFrame(b"\x00\x00" * 800, 8000, 1))
    await asyncio.sleep(0.05)
    await worker.queue_frame(ProposedUserStoppedSpeakingFrame())
    await worker.queue_frame(TranscriptionFrame(text, "", "", finalized=True))


def run(monkeypatch, check, happens, replies=2):
    monkeypatch.setattr(call_module, "LanguageEar", lambda call: LanguageEar(call, check))
    params = live.TransportParams  # the line's own sound, which the other tests do without
    monkeypatch.setattr(
        live, "TransportParams", lambda **k: params(**(k | {"audio_in_enabled": True}))
    )
    script = [("சரி, பார்க்கிறேன்.", None)] * replies
    return live._run(monkeypatch, script, happens, verified=False)


def test_a_tamil_caller_is_answered_in_tamil_without_asking(monkeypatch):
    async def happens(call, worker, voice):
        await speaks(worker, AS_HINDI)
        await live._until(lambda: "சரி, பார்க்கிறேன்." in voice.said)
        assert call.lang.current is R.TAMIL
        assert call.state.detected_language == "ta-IN"
        assert call.state.last_user_transcript == TAMIL
        assert call.usage.language_check_seconds > 0

    bank, _ = run(monkeypatch, Check(Heard("ta-IN", 0.99, TAMIL)), happens)
    assert TAMIL in bank.context[0] and AS_HINDI not in bank.context[0]
    assert "speaking Tamil" in bank.context[0]


def test_a_long_line_is_checked_while_it_is_spoken(monkeypatch):
    """Two checks on the way, then one pass over all of it for the words."""
    check = Check(Heard("en-IN", 0.99, "Hello"), Heard("ta-IN", 0.99, TAMIL))

    async def happens(call, worker, voice):
        await speaks(worker, AS_HINDI, seconds=4.5)
        await live._until(lambda: call.lang.current is R.TAMIL)

    run(monkeypatch, check, happens)
    assert [round(s, 1) for s in check.sent] == [2.1, 2.1, 4.5]


@pytest.mark.parametrize(
    "check",
    [
        Check(Heard("en-IN", 1.0, "I want to know my balance.")),
        Check(Heard("ta-IN", 0.7, TAMIL)),  # not sure
        Check(None),
        Check(RuntimeError("down")),
    ],
)
def test_an_english_caller_notices_nothing(monkeypatch, check):
    async def happens(call, worker, voice):
        await speaks(worker, "I want to know my balance.")
        await live._until(lambda: bool(voice.said))
        assert call.lang.current is R.ENGLISH
        assert call.state.last_user_transcript == "I want to know my balance."

    run(monkeypatch, check, happens)


def test_a_slow_check_never_holds_the_caller_up(monkeypatch):
    """The first two lines wait a moment, later ones hardly at all, and the words always go on."""
    monkeypatch.setattr(ear, "WAIT_FIRST", 0.3)
    waited = []

    async def happens(call, worker, voice):
        for line in ("I want to know my balance.", "And what is the rate?", "Tell me the charges."):
            before = time.monotonic()
            await speaks(worker, line)
            await live._until(lambda line=line: call.state.last_user_transcript == line)
            waited.append(time.monotonic() - before)
            await asyncio.sleep(0.6)

    run(monkeypatch, Check(Heard("ta-IN", 0.99, TAMIL), delay=5.0), happens, replies=3)
    assert max(waited[:2]) < 0.9 and waited[2] < 0.6


def test_nothing_is_checked_while_keys_or_an_answer_are_awaited(monkeypatch):
    check = Check(Heard("ta-IN", 0.99, TAMIL))

    async def happens(call, worker, voice):
        call.state.awaiting_keypad, call.state.keypad_length = True, 8
        await speaks(worker, "twenty third of April")
        await asyncio.sleep(0.3)
        call.state.awaiting_keypad = False
        call.state.readback_completed, call.state.readback_text = True, "Shall I go ahead?"
        await speaks(worker, "haan ji kar dijiye")
        await asyncio.sleep(0.3)
        assert check.sent == [] and call.lang.current is not R.TAMIL

    run(monkeypatch, check, happens)


def test_a_yes_or_a_thank_you_is_not_waited_for(monkeypatch):
    async def happens(call, worker, voice):
        before = time.monotonic()
        await speaks(worker, "Yes.")
        await live._until(lambda: call.state.last_user_transcript == "Yes.")
        assert time.monotonic() - before < 0.5

    run(monkeypatch, Check(Heard("en-IN", 0.99, "Yes."), delay=3.0), happens)


def test_a_language_we_do_not_have_is_named_once(monkeypatch):
    malayalam = "എന്റെ account balance എത്രയാണ് പറയൂ"

    async def happens(call, worker, voice):
        await speaks(worker, "एंटे अकाउंट बैलेंस")
        await live._until(lambda: call.state.last_user_transcript == malayalam)
        await live._until(lambda: bool(voice.said))
        assert call.lang.current is not R.TAMIL
        assert call.not_offered_note("Malayalam") is None  # said already

    bank, _ = run(monkeypatch, Check(Heard("ml-IN", 0.98, malayalam)), happens)
    assert "speaking Malayalam, which is not available yet" in bank.context[0]


def test_a_line_begun_before_the_switch_is_written_again(monkeypatch):
    """Speech-to-text changes language at the next line; one already begun is still in Hindi."""

    async def happens(call, worker, voice):
        await worker.queue_frame(ProposedUserStartedSpeakingFrame())
        for _ in range(10):
            await worker.queue_frame(InputAudioRawFrame(b"\x00\x00" * 800, 8000, 1))
        await asyncio.sleep(0.1)
        call.lang.observe("Tamil please")
        await worker.queue_frame(ProposedUserStoppedSpeakingFrame())
        await worker.queue_frame(TranscriptionFrame(AS_HINDI, "", "", finalized=True))
        await live._until(lambda: call.state.last_user_transcript == TAMIL)

    run(monkeypatch, Check(Heard("ta-IN", 0.99, TAMIL)), happens)
