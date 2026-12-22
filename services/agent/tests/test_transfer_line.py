"""Moving a phone call to the desk, and silence once a transfer or goodbye is under way.

Found by voice, 14 Dec 2026 (AU-20261214-001124): the agent waited for Plivo to close the
stream, but Plivo holds the transfer until the stream has closed, so the caller sat in 30 s of
silence; and a second LLM reply announced the transfer again.
"""

import asyncio
from types import SimpleNamespace

from pipecat.frames.frames import EndFrame, LLMTextFrame
from pipecat.processors.frame_processor import FrameDirection

from aus_agent.language import ReplyLanguage
from aus_agent.turn_state import TurnState
from aus_agent.voice.call import IDLE_GOODBYE, STILL_THERE, STILL_THERE_KEYPAD, VoiceCall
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
        guard=SimpleNamespace(problems=lambda s: []),
        note_agent_text=noted.append,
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


# --- a silent caller (review against a competitor, 22 Dec 2026) -------------------------
# Pipecat raised an idle event after 15 s of silence and nothing handled it.


def _idle_call(**state):
    spoken: list[str] = []

    async def speak(text: str) -> None:
        spoken.append(text)

    async def localise(text: str) -> str:
        return text

    call = SimpleNamespace(
        call_id="c1", state=TurnState(call_id="c1", **state), worker=_Worker(),
        lang=SimpleNamespace(current=ReplyLanguage.ENGLISH), speak=speak, localise=localise,
        _idle_count=0, _abandoned=False, _hang_up_anyway=lambda: _noop(), last_key_at=0.0,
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
