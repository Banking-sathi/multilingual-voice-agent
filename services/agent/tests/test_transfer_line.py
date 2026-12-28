"""Moving a phone call to the desk, and silence once a transfer or goodbye is under way.

Found by voice, 14 Dec 2026 (AU-20261214-001124): the agent waited for Plivo to close the
stream, but Plivo holds the transfer until the stream has closed, so the caller sat in 30 s of
silence; and a second LLM reply announced the transfer again.
"""

import asyncio
from types import SimpleNamespace

import pytest
from pipecat.frames.frames import EndFrame, LLMTextFrame
from pipecat.processors.frame_processor import FrameDirection

from aus_agent.language import LanguageTracker, ReplyLanguage
from aus_agent.turn_state import TurnState
from aus_agent.voice.call import (
    IDLE_GOODBYE,
    RATING_THANKS,
    STILL_THERE,
    STILL_THERE_KEYPAD,
    VoiceCall,
)
from aus_agent.voice.processors import PreSpeechChecks
from aus_shared.api import TransferLineResponse


class _Worker:
    def __init__(self) -> None:
        self.frames: list = []
        self.tasks: list[str | None] = []

    async def queue_frame(self, frame) -> None:
        self.frames.append(frame)

    def create_task(self, coro, name=None):
        self.tasks.append(name)
        coro.close()


class _Bank:
    async def transfer_line(self, call_id: str, language: str | None) -> TransferLineResponse:
        return TransferLineResponse(moved=True, say=None)


async def _same(sentence: str) -> str:
    return sentence


def test_a_moved_call_closes_its_stream_at_once():
    call = SimpleNamespace(
        call_id="c1", state=TurnState(call_id="c1"), worker=_Worker(), bank=_Bank()
    )
    asyncio.run(VoiceCall.move_line(call))
    assert call.state.ended
    assert [type(f) for f in call.worker.frames] == [EndFrame]
    assert call.worker.tasks == []  # no 30 s wait for Plivo to close it


def _checks(**phases) -> tuple[PreSpeechChecks, list]:
    state = TurnState(call_id="c1")
    for name, value in phases.items():
        setattr(state, name, value)
    noted: list[str] = []
    call = SimpleNamespace(
        state=state,
        already_spoken=lambda s: False,
        answer_begins=lambda: None,
        guard=SimpleNamespace(problems=lambda s: [], note_said=lambda s: None),
        lang=LanguageTracker(ReplyLanguage.ENGLISH),
        thinking=SimpleNamespace(said_twice=lambda s: s),
        note_agent_text=noted.append,
        in_call_language=_same,
        take_speech_switch=lambda: None,
    )
    checks = PreSpeechChecks(call)
    pushed: list = []

    async def push(frame, direction=FrameDirection.DOWNSTREAM):
        pushed.append(frame)

    checks.push_frame = push
    return checks, pushed


def test_llm_text_is_not_spoken_while_the_line_moves_or_closes():
    for phases in ({"transfer_phase": "queued"}, {"closing_phase": "speaking"}):
        checks, pushed = _checks(**phases)
        asyncio.run(checks._release("मैं आपको team से जोड़ रही हूँ।", FrameDirection.DOWNSTREAM))
        assert pushed == [], phases


def test_llm_text_is_spoken_in_an_ordinary_turn():
    checks, pushed = _checks()
    asyncio.run(checks._release("जी, मैं सुन रही हूँ।", FrameDirection.DOWNSTREAM))
    assert [type(f) for f in pushed] == [LLMTextFrame]


def test_the_profile_line_is_said_once_in_a_call():
    """In 3 of 21 real calls "Final rate and terms depend on your profile" came after every rate,
    up to three times (29 Dec 2026). A person says it once."""
    checks, pushed = _checks()

    def say(*sentences: str) -> list[str]:
        pushed.clear()
        checks._said = ""  # a new reply
        for s in sentences:
            asyncio.run(checks._release(s, FrameDirection.DOWNSTREAM))
        return [f.text for f in pushed]

    rate, caveat = "1 साल की FD पर 6.35% है।", "Final rate और terms आपके profile पर निर्भर करते हैं।"
    assert say(rate, caveat) == [rate, caveat]
    assert say(rate, caveat, "और कुछ?") == [rate, "और कुछ?"]
    assert say("The rate is 7.25%.", "Final rate and terms depend on your profile.") == [
        "The rate is 7.25%."
    ]
    assert say("Rate 6.85% है; final rate और terms आपके profile पर depend करते हैं।") == [
        "Rate 6.85% है।"
    ]
    # asked about it, it is the answer
    assert say(caveat) == [caveat]
    # nor is who can get it
    who = "Final eligibility आपके profile पर निर्भर करती है।"
    assert say(rate, who) == [rate, who]
    # other words about a profile are not this line
    other = "Your profile shows two savings accounts."
    assert say(rate, other) == [rate, other]


# --- a silent caller (review against a competitor, 22 Dec 2026) -------------------------
# Pipecat raised an idle event after 15 s of silence and nothing handled it.


def _idle_call(**state):
    spoken: list[str] = []

    async def speak(text: str, mark: str | None = None) -> None:
        spoken.append(text)

    async def localise(text: str) -> str:
        return text

    call = SimpleNamespace(
        call_id="c1", state=TurnState(call_id="c1", **state), worker=_Worker(),
        lang=SimpleNamespace(current=ReplyLanguage.ENGLISH), speak=speak, localise=localise,
        _idle_count=0, _abandoned=False, _hang_up_anyway=lambda: _noop(), last_key_at=0.0,
        _hold_until=0.0, _idle_later=lambda wait: _noop(),
    )  # fmt: skip
    return call, spoken


async def _noop() -> None:
    return None


def test_silence_asks_twice_then_closes_politely():
    call, spoken = _idle_call()
    for _ in range(3):
        asyncio.run(VoiceCall.on_idle(call))
    assert spoken[0] == spoken[1] == STILL_THERE[ReplyLanguage.ENGLISH]
    assert spoken[2] == IDLE_GOODBYE[ReplyLanguage.ENGLISH]
    assert call.state.ended and call.state.closing_phase == "queued" and call._abandoned
    assert call.worker.tasks == ["hang-up-fallback"]


def test_silence_while_typing_digits_gets_a_keypad_reminder():
    call, spoken = _idle_call(awaiting_keypad=True)
    asyncio.run(VoiceCall.on_idle(call))
    assert spoken == [STILL_THERE_KEYPAD[ReplyLanguage.ENGLISH]]


def test_no_prompt_during_a_readback_or_after_the_goodbye():
    for state in ({"readback_phase": "speaking"}, {"ended": True}):
        call, spoken = _idle_call(**state)
        asyncio.run(VoiceCall.on_idle(call))
        assert spoken == []


def test_no_prompt_while_the_caller_is_typing():
    import time

    call, spoken = _idle_call(awaiting_keypad=True)
    call.last_key_at = time.monotonic()
    asyncio.run(VoiceCall.on_idle(call))
    assert spoken == [] and call._idle_count == 0
    # Pipecat raises its idle event once, so the prompt is made up for later.
    assert call.worker.tasks == ["idle-later"]


def test_no_prompt_while_the_caller_asked_us_to_wait():
    """Review, 26 Dec 2026: "ek minute rukiye" was followed by a hang-up 45 s later."""
    import time

    call, spoken = _idle_call()
    call._hold_until = time.monotonic() + 60
    asyncio.run(VoiceCall.on_idle(call))
    assert spoken == [] and call.worker.tasks == ["idle-later"]


# --- the 1 to 5 rating after the goodbye (the bank's sample calls end on one) -----------


def _rating_call(**state):
    events, spoken = [], []

    async def event(call_id, kind, summary):
        events.append((kind, summary))

    async def speak(text, mark=None):
        spoken.append(text)

    async def localise(text):
        return text

    call = SimpleNamespace(
        call_id="c1", state=TurnState(call_id="c1", ended=True, **state),
        bank=SimpleNamespace(event=event), speak=speak, localise=localise,
        lang=SimpleNamespace(current=ReplyLanguage.ENGLISH),
    )  # fmt: skip
    call.on_rating = lambda key: VoiceCall.on_rating(call, key)
    return call, events, spoken


def _press(call, key: str) -> None:
    from pipecat.audio.dtmf.types import KeypadEntry
    from pipecat.frames.frames import InputDTMFFrame

    from aus_agent.voice.processors import KeypadRouter

    router = KeypadRouter(call)

    async def go():
        async def push(frame, direction=FrameDirection.DOWNSTREAM):
            raise AssertionError("a keypad digit must never travel down the pipeline")

        router.push_frame = push
        await router.process_frame(
            InputDTMFFrame(button=KeypadEntry(key)), FrameDirection.DOWNSTREAM
        )

    asyncio.run(go())


def test_a_rating_key_is_recorded_and_thanked():
    call, events, spoken = _rating_call(rating_phase="asked", closing_phase="done")
    _press(call, "4")
    assert events == [("feedback.received", {"rating": 4})]
    assert spoken == [RATING_THANKS[ReplyLanguage.ENGLISH]]
    assert call.state.rating_phase == "given" and call.state.closing_phase == "queued"


@pytest.mark.parametrize("key", ["9", "0", "#"])
def test_other_keys_are_not_a_rating(key):
    call, events, spoken = _rating_call(rating_phase="asked", closing_phase="done")
    _press(call, key)
    assert events == [] and spoken == [] and call.state.rating_phase == "asked"


def test_no_key_is_taken_once_the_call_is_closing_without_a_rating_request():
    call, events, spoken = _rating_call(closing_phase="speaking")
    _press(call, "1")
    assert events == [] and spoken == []
