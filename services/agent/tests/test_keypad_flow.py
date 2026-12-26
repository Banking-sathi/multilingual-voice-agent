"""The keypad on a real call. Text evals take another path through the code, so they passed
while a live caller sat in silence after a correct one-time code (24 Dec 2026)."""

import asyncio
import time
from types import SimpleNamespace

import pytest
from pipecat.audio.dtmf.types import KeypadEntry
from pipecat.frames.frames import InputDTMFFrame, LLMRunFrame
from pipecat.processors.frame_processor import FrameDirection

from aus_agent.language import ReplyLanguage
from aus_agent.safety.redaction import redact
from aus_agent.turn_state import TurnState
from aus_agent.voice import call as call_module
from aus_agent.voice.call import CANNOT_ANSWER, SAY_YES_OR_NO, VoiceCall
from aus_agent.voice.processors import KeypadRouter
from aus_shared.api import KeypadResponse
from aus_shared.tools import ToolStage


def _call(resp: KeypadResponse | None = None, **state):
    log = SimpleNamespace(spoken=[], notes=[], sent=[])

    async def keypad(call_id, digits, language=None):
        log.sent.append(digits)
        return resp

    async def speak(text):
        log.spoken.append(text)

    async def localise(text):
        return text

    async def append_system(text, run_llm=False):
        log.notes.append((text, run_llm))

    async def queue_frame(frame):
        if isinstance(frame, LLMRunFrame):
            log.notes.append(("run", True))

    call = SimpleNamespace(
        call_id="c1", state=TurnState(call_id="c1", **state), _idle_count=1, last_key_at=0.0,
        _recoveries=0,
        bank=SimpleNamespace(keypad=keypad), speak=speak, localise=localise,
        append_system=append_system, worker=SimpleNamespace(queue_frame=queue_frame),
        lang=SimpleNamespace(current=ReplyLanguage.HINDI),
    )  # fmt: skip
    call._raise_level = lambda level, run_llm: VoiceCall._raise_level(call, level, run_llm)
    call.on_keypad = lambda digits: VoiceCall.on_keypad(call, digits)
    return call, log


VERIFIED = {"stage": ToolStage.VERIFIED, "auth_level": 2}


@pytest.mark.parametrize(
    ("resp", "state"),
    [
        (dict(accepted=True, status="ok", say="verified", auth_level=2), {}),
        (dict(accepted=True, status="ok", say="code ok", auth_level=3), VERIFIED),
        (dict(accepted=True, status="ok", say="ok", auth_level=3), VERIFIED | {"auth_level": 3}),
        (dict(accepted=False, status="VERIFICATION_FAILED", say="try again", auth_level=1), {}),
        (dict(accepted=False, status="VERIFICATION_LOCKED", say="locked", auth_level=1), {}),
        (dict(accepted=False, status="PENDING_EXPIRED", say="expired", auth_level=2), VERIFIED),
        (dict(accepted=False, status=None, say=None, auth_level=2), VERIFIED),
    ],
)  # fmt: skip
def test_no_keypad_outcome_leaves_the_caller_in_silence(resp, state):
    call, log = _call(KeypadResponse(**resp), **state)
    asyncio.run(call.on_keypad("123456"))
    llm_runs = sum(run for _, run in log.notes)
    assert log.spoken or llm_runs, "nothing would be said"
    if resp["accepted"]:
        assert llm_runs == 1, "the agent must carry on by itself, once"


def test_after_a_code_the_agent_goes_back_to_the_card_action():
    call, log = _call(
        KeypadResponse(accepted=True, status="ok", say="code ok", auth_level=3), **VERIFIED
    )
    asyncio.run(call.on_keypad("123456"))
    assert call.state.auth_level == 3
    assert "prepare_card_action" in log.notes[-1][0]


def test_numbers_are_hidden_only_while_an_entry_is_awaited():
    call, _ = _call(KeypadResponse(accepted=True, status="ok", say="ok", auth_level=2))
    call.state.track_keypad("start_verification", {"expect_keypad": True}, None)
    said = "account ending 0018 on 7 November 2026"
    assert "0018" not in redact(said, strict=call.state.awaiting_keypad).text
    asyncio.run(call.on_keypad("01011990"))
    assert redact(said, strict=call.state.awaiting_keypad).text == said


def _press(call, keys: str) -> None:
    async def go():
        router = KeypadRouter(call)
        for k in keys:
            await router.process_frame(
                InputDTMFFrame(button=KeypadEntry(k)), FrameDirection.DOWNSTREAM
            )
        if router._timer:
            router._timer.cancel()

    asyncio.run(go())


@pytest.mark.parametrize(
    ("tool", "keys", "sent"),
    [
        ("request_step_up", "482913", ["482913"]),  # used to wait 4 s for '#'
        ("request_step_up", "482913#", ["482913"]),  # and '#' does not send it twice
        ("start_verification", "01011990", ["01011990"]),
        ("start_verification", "0101", []),  # may be the start of a birth date: wait
        ("start_verification", "4861#", ["4861"]),
    ],
)
def test_a_whole_entry_is_sent_at_once(tool, keys, sent):
    call, log = _call(KeypadResponse(accepted=False, status="VERIFICATION_FAILED", say="x"))
    call.state.track_keypad(tool, {"expect_keypad": True}, None)
    _press(call, keys)
    assert log.sent == sent


def _answer_due(monkeypatch, happens=None, early=False) -> list[str]:
    """Runs the wait with short times. `happens(state)` is what the caller does after 0.05 s."""
    for name, value in (("ANSWER_WAIT", 0.3), ("ANSWER_WAIT_EARLY", 0.1),
                        ("ANSWER_WAIT_WORDS", 0.2), ("ANSWER_POLL", 0.01)):  # fmt: skip
        monkeypatch.setattr(call_module, name, value)
    call, log = _call(readback_text="Shall I?", readback_completed=True)
    call.state.last_words_at = time.monotonic() - (0.5 if early else 60)

    async def go():
        task = asyncio.create_task(VoiceCall.after_readback(call))
        if happens:
            await asyncio.sleep(0.05)
            await happens(call.state)
        await asyncio.wait_for(task, 3)

    asyncio.run(go())
    return log.spoken


def test_a_yes_said_too_early_is_asked_for_again_soon(monkeypatch):
    """Live call: 'haan haan' over the end of the read-back got no answer for 8 seconds."""
    assert _answer_due(monkeypatch, early=True) == [SAY_YES_OR_NO[ReplyLanguage.HINDI]]


def test_a_quiet_caller_is_asked_once(monkeypatch):
    assert len(_answer_due(monkeypatch)) == 1


def test_a_caller_who_is_speaking_is_never_talked_over(monkeypatch):
    """Voice simulator, 24 Dec 2026: the reminder played while the caller was saying yes."""

    async def answers_slowly(state):
        state.caller_speaking, state.last_sound_at = True, time.monotonic()
        await asyncio.sleep(0.5)  # past the normal wait
        state.caller_speaking, state.last_sound_at = False, time.monotonic()
        await asyncio.sleep(0.1)
        state.last_words_at = time.monotonic() + 1

    assert _answer_due(monkeypatch, answers_slowly) == []


def test_a_sound_that_was_not_an_answer_is_followed_up(monkeypatch):
    async def coughs(state):
        state.last_sound_at = time.monotonic()

    assert len(_answer_due(monkeypatch, coughs)) == 1


def test_a_caller_who_answered_is_not_asked_again(monkeypatch):
    async def presses(state):
        state.last_keypad_digit = "1"

    async def confirmed(state):
        state.readback_text = None

    assert _answer_due(monkeypatch, presses) == []
    assert _answer_due(monkeypatch, confirmed) == []


# --- a reply that never came ------------------------------------------------------------


@pytest.mark.parametrize("note", ["draft blocked", None])  # a blocked reply; an LLM error
def test_a_lost_reply_is_tried_again_once_then_admitted(note):
    """Eval run, 24 Dec 2026: the caller heard "I'll check that again" and then nothing."""
    call, log = _call()

    async def go():
        await VoiceCall.recover(call, note)
        assert len(log.spoken) == 1 and sum(run for _, run in log.notes) == 1
        await VoiceCall.recover(call, note)

    asyncio.run(go())
    assert log.spoken[-1] == CANNOT_ANSWER[ReplyLanguage.HINDI]
    assert sum(run for _, run in log.notes) == 1, "no endless retries"


def test_nothing_is_retried_over_a_readback_or_after_the_goodbye():
    for state in ({"ended": True}, {"readback_phase": "speaking"}):
        call, log = _call(**state)
        asyncio.run(VoiceCall.recover(call, None))
        assert log.spoken == [] and log.notes == []


def test_a_hindi_word_in_a_neighbouring_script_does_not_lose_the_answer():
    from aus_agent.language import LanguageTracker
    from aus_agent.safety.grounding import Grounding

    guard = Grounding()
    guard.add_facts(["1234156"])
    line = "आपका બેલેન્સ ₹12,34,156 है।"  # one word in Gujarati letters
    assert guard.problems(line) == ["wrong_script"]
    fixed = LanguageTracker(ReplyLanguage.HINDI).in_reply_script(line)
    assert "बेलेन्स" in fixed and guard.problems(fixed) == []


# --- review, 26 Dec 2026 ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("keys", "sent"),
    [
        ("12*4821#", ["4821"]),  # '*' clears a part of an entry
        ("4821*", ["4821"]),  # and sends a whole one: some callers end with it
        ("##", []),
        ("1" * 30 + "#", ["1" * 16]),  # a key held down is cut, never logged whole
    ],
)
def test_star_and_too_many_keys(keys, sent):
    call, log = _call(KeypadResponse(accepted=False, status=None, say="x", auth_level=1))
    _press(call, keys)
    assert log.sent == sent


def test_a_double_tap_is_one_answer():
    call, log = _call(readback_text="Shall I?", readback_completed=True, **VERIFIED)
    _press(call, "11")
    assert call.state.last_keypad_digit == "1" and len(log.notes) == 1 and not log.sent


def test_a_one_is_not_a_yes_while_a_code_is_awaited():
    call, log = _call(
        KeypadResponse(accepted=False, status=None, say="x", auth_level=2),
        readback_text="Shall I?", readback_completed=True, awaiting_keypad=True, keypad_length=6,
        **VERIFIED,
    )  # fmt: skip
    _press(call, "148291")
    assert call.state.last_keypad_digit is None and log.sent == ["148291"]


def test_an_entry_the_bank_never_got_is_asked_for_again(caplog):
    call, log = _call()

    async def down(call_id, digits):
        raise ConnectionError(f"could not send {digits}")

    call.bank.keypad = down
    asyncio.run(call.on_keypad("482913"))
    assert log.spoken == [call_module.KEYPAD_LOST[ReplyLanguage.HINDI]]
    assert "482913" not in caplog.text


def _failing_call(fallback=None):
    call, log = _call()
    call.settings = SimpleNamespace(llm_fallback=fallback)
    call._line_failed = call._abandoned = False
    ended = []

    async def queue_frame(frame):
        ended.append(type(frame).__name__)

    async def speak(text, mark=None):
        log.spoken.append(text)

    async def nothing():
        return None

    call.speak = speak
    call._hang_up_anyway = nothing
    call.worker = SimpleNamespace(
        queue_frame=queue_frame, create_task=lambda coro, name=None: coro.close()
    )
    return call, log, ended


def test_the_caller_is_told_before_a_dead_line_closes():
    class Ears(call_module.STTService):
        def __init__(self): ...

        async def run_stt(self, audio):
            yield None

    call, log, ended = _failing_call()
    for _ in range(2):  # reported twice, said once
        asyncio.run(VoiceCall._service_gone(call, Ears()))
    assert log.spoken == [call_module.LINE_FAILED[ReplyLanguage.HINDI]]
    assert call.state.ended and not ended


def test_with_no_voice_left_the_line_just_closes():
    call, log, ended = _failing_call()
    asyncio.run(VoiceCall._service_gone(call, object()))
    assert ended == ["EndFrame"] and not log.spoken
