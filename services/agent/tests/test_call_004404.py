"""Live call AU-20261225-004404 (25 Dec 2026), replayed: a sentence said in pieces, a short
reply that changed the language, a read-back played twice, a request cut off by the goodbye, and
"one moment" nine times."""

import asyncio
import time
from types import SimpleNamespace

import pytest
from pipecat.frames.frames import EndWorkerFrame, TTSSpeakFrame, VADUserStartedSpeakingFrame

from aus_agent.brain.agent import ONE_AT_A_TIME, is_readback
from aus_agent.language import LanguageTracker, ReplyLanguage, has_more_to_say
from aus_agent.safety.grounding import Grounding, normalise
from aus_agent.safety.redaction import redact
from aus_agent.turn_state import TurnState
from aus_agent.voice import call as call_module
from aus_agent.voice import turns
from aus_agent.voice.call import FILLERS, REOPENED_NOTE, VoiceCall
from aus_agent.voice.processors import SpeechMonitor
from aus_agent.voice.turns import PatientExternalStopStrategy, unfinished
from aus_shared.envelope import ReasonCode, ResultStatus, ToolResult
from aus_shared.tools import ToolName, ToolStage

HINDI, ENGLISH = ReplyLanguage.HINDI, ReplyLanguage.ENGLISH


# --- 1. a sentence said in pieces ---------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["और मेरे actually मुझे मेरे debit card के ऊपर", "और जो e-commerce", "और मुझे अपना ATM भी", "और",
     "जी मुझे अपना debit card block", "I want to know the",
     # speech-to-text now and then ends a piece with a full stop (simulated call)
     "और मेरे debit card के ऊपर।", "और जो e-commerce.", "What about my.",
     # live call AU-20261226-005039: an "uh" at the end, and a full stop after it
     "अ जे मुझे अ.", "अ क्या आप please मुझे like अ", "I want to, um..."],
)  # fmt: skip
def test_a_sentence_without_an_end_is_unfinished(text):
    assert unfinished(text)


@pytest.mark.parametrize(
    "text",
    ["Shopping on है कि off है?", "जी।", "Hello", "हाँ जी", "जी हाँ हाँ", "Yes.", "", "Balance",
     "मेरा balance बताइए।", 'He said "yes."',
     "हिंदी में।", "Turn it on.", "और जो मेरा ATM है वो बंद कर दीजिए।", "Card किस का?"],
)  # fmt: skip
def test_a_finished_or_short_line_is_answered_at_once(text):
    assert not unfinished(text)


def _stop(monkeypatch, text: str, more_speech_after: float | None = None) -> list[float]:
    """When does the turn end, in seconds after the caller stopped? (Hold cut to 0.2 s.)"""
    monkeypatch.setattr(turns, "HOLD_SECONDS", 0.2)
    monkeypatch.setattr(turns, "HESITATION_SECONDS", 0.3)
    ended: list[float] = []

    async def go():
        strategy = PatientExternalStopStrategy()
        strategy.create_task = lambda coro, name=None: asyncio.ensure_future(coro)

        async def cancel(task):
            task.cancel()

        strategy.cancel_task = cancel
        started = time.monotonic()

        async def on_stopped(*_):
            ended.append(time.monotonic() - started)

        strategy.add_event_handler("on_user_turn_stopped", on_stopped)
        strategy._text = text
        await strategy.report_user_turn_stopped()
        if more_speech_after is not None:
            await asyncio.sleep(more_speech_after)
            await strategy.process_frame(VADUserStartedSpeakingFrame())
        await asyncio.sleep(0.4)

    asyncio.run(go())
    return ended


def test_an_unfinished_sentence_is_waited_for(monkeypatch):
    assert _stop(monkeypatch, "मेरा balance बताइए।")[0] < 0.1
    late = _stop(monkeypatch, "और जो e-commerce")
    assert len(late) == 1 and late[0] >= 0.15
    assert _stop(monkeypatch, "और जो e-commerce", more_speech_after=0.05) == []
    assert _stop(monkeypatch, "अ जे मुझे अ.")[0] >= 0.25, "longer after an 'uh'"


def _caller(**state):
    """A call that hears words, with the real language tracker."""
    log = SimpleNamespace(events=[], lines=[])

    async def event(call_id, kind, summary):
        log.events.append(kind)

    call = SimpleNamespace(
        call_id="c1", state=TurnState(call_id="c1", **state), lang=LanguageTracker(HINDI),
        bank=SimpleNamespace(event=event), settings=None, slow=False, _abandoned=False,
        guard=Grounding(),
        _spoken_this_turn=[normalise("The read-back")], _idle_count=0,
        _recoveries=0, _first_words=False,
        _language_moved=lambda before: None, flush_agent_turn=lambda: None,
        answer_begins=lambda: None, _post_turn=lambda who, text: log.lines.append(text),
    )  # fmt: skip
    call._reopens = lambda said: VoiceCall._reopens(call, said)
    call._whole_sentence = lambda said: VoiceCall._whole_sentence(call, said)
    call.hears = lambda text: asyncio.run(VoiceCall.on_caller_words(call, redact(text)))
    return call


def test_the_bank_gets_the_whole_sentence():
    call = _caller()
    for piece in ("और मेरे debit card के ऊपर", "और जो e-commerce", "Shopping on है कि off है?"):
        call.hears(piece)
    said = "और मेरे debit card के ऊपर और जो e-commerce Shopping on है कि off है?"
    assert call.state.last_user_transcript == said
    call.hears("जी।")
    assert call.state.last_user_transcript == "जी।", "a finished sentence stands alone"


def test_words_from_before_a_readback_never_join_the_answer():
    call = _caller()
    call.hears("हाँ जी मेरा card block")
    call.state.last_user_transcript = None  # as the read-back does
    call.hears("नहीं।")
    assert call.state.last_user_transcript == "नहीं।"


# --- 3. a read-back played twice ---------------------------------------------------------


@pytest.mark.parametrize(("phase", "kept"), [("speaking", True), ("queued", True), (None, False)])
def test_words_over_a_readback_do_not_make_it_play_again(phase, kept):
    call = _caller(readback_phase=phase)
    call.hears("जी yes sir.")
    assert VoiceCall.already_spoken(call, "The read-back") is kept


def test_already_done_is_not_a_readback():
    """`ok` with nothing to agree to: it once muted the caller until the next sentence."""
    done = ToolResult.refused(ResultStatus.OK, ReasonCode.ALREADY_DONE)
    assert not is_readback(ToolName.PREPARE_CARD_ACTION, done)
    assert is_readback(ToolName.PREPARE_CARD_ACTION, ToolResult.ok({}, say="Shall I?"))


# --- 2. two actions, one read-back at a time ----------------------------------------------


def test_a_second_action_waits_for_the_first_readback():
    results = []

    async def callback(view, properties=None):
        results.append((view, properties.run_llm))

    state = TurnState(call_id="c1", stage=ToolStage.VERIFIED, readback_phase="speaking",
                      readback_text="first", pending_id="p1")  # fmt: skip
    call = SimpleNamespace(state=state, _preparing=False)  # no bank: it must not be asked
    params = SimpleNamespace(
        function_name="prepare_card_action", arguments={}, result_callback=callback
    )
    asyncio.run(VoiceCall._handler(call, params))
    assert results == [(ONE_AT_A_TIME, False)]
    assert (state.readback_text, state.pending_id) == ("first", "p1")


def test_the_request_travels_with_each_result():
    state = TurnState(call_id="c1", last_user_transcript="Turn off ATM and online payments.")
    done = ToolResult.ok({"done": True, "next": "check the request"})
    state.note_card_request()
    state.last_user_transcript = "Yes."  # answers the first read-back
    first = state.request_reminder(done)
    assert first.data["the_caller_asked"] == "Turn off ATM and online payments."
    state.note_card_request()  # the second action, prepared at once
    assert state.card_request == "Turn off ATM and online payments."
    state.last_user_transcript = "Also block my credit card."
    state.note_card_request()
    assert state.card_request == "Also block my credit card."
    unclear = ToolResult.refused(ResultStatus.NOT_CONFIRMED, ReasonCode.UNCLEAR_REPLY)
    assert "the_caller_asked" not in state.request_reminder(unclear).data


# --- 4. short replies and the language ----------------------------------------------------


@pytest.mark.parametrize(
    "said", ["जी yes sir.", "Okay, Thank you.", "Okay thank you so much.",
             "Yes yes, please go ahead.", "No, thank you sir."]
)  # fmt: skip
def test_a_short_reply_never_changes_the_language(said):
    lang = LanguageTracker(HINDI)
    assert not lang.observe(said) and lang.current is HINDI


@pytest.mark.parametrize("said", ["What is my balance?", "Yes, block my card.", "English please."])
def test_real_english_still_does(said):
    lang = LanguageTracker(HINDI)
    assert lang.observe(said) and lang.current is ENGLISH


def test_hindi_replies_do_not_change_an_english_call():
    lang = LanguageTracker(ENGLISH)
    assert not lang.observe("जी हाँ ठीक है।")


# --- 5. more to say during the goodbye ------------------------------------------------------


@pytest.mark.parametrize(
    "said",
    ["क्या आप तमिल में बात कर सकते हैं?", "Tamil", "रुकिए, मेरा balance भी बताइए", "What about my EMI?",
     "नहीं रुको, एक सवाल और है", "Wait, one more question"],
)  # fmt: skip
def test_a_request_during_the_goodbye_reopens_the_call(said):
    call = _caller()
    call.state.begin_closing(rating=True)
    note = call.hears(said)
    assert REOPENED_NOTE in note
    assert not call.state.ended and call.state.closing_phase is call.state.rating_phase is None


@pytest.mark.parametrize(
    "said",
    ["Okay, thank you, bye.", "धन्यवाद, आपका भी दिन शुभ रहे।", "नहीं, और कुछ नहीं चाहिए।",
     "Thanks, you too.", "No, that's all, thank you.", "मुझे और कुछ नहीं चाहिए।", "जी।",
     "Thanks for your help."],
)  # fmt: skip
def test_a_goodbye_stays_a_goodbye(said):
    assert not has_more_to_say(said)
    call = _caller()
    call.state.begin_closing()
    call.hears(said)
    assert call.state.ended


def test_a_silent_caller_who_comes_back_is_heard():
    call = _caller()
    call.state.begin_closing()
    call._abandoned = True
    call.hears("Hello?")
    assert not call.state.ended and not call._abandoned


def _hang_up(during=None, sound_at: float | None = None) -> list:
    state = TurnState(call_id="c1")
    state.begin_closing()
    monitor = SpeechMonitor(SimpleNamespace(state=state))
    monitor.HANG_UP_DELAY, monitor.LAST_WORDS, monitor.LAST_WORDS_MAX = 0.05, 0.15, 0.6
    pushed = []

    async def push(frame, direction=None):
        pushed.append(frame)

    monitor.push_frame = push

    async def go():
        task = asyncio.create_task(monitor._hang_up())
        await asyncio.sleep(0.02)
        if during:
            during(state)
        await task

    asyncio.run(go())
    return [type(f) for f in pushed]


def test_the_line_drops_only_for_the_goodbye_that_still_stands():
    def reopened(state):
        state.reopen()

    def reopened_then_closed_again(state):
        state.reopen()
        state.begin_closing()

    def still_talking(state):
        state.caller_speaking = True

    assert _hang_up() == [EndWorkerFrame]
    assert _hang_up(reopened) == []
    assert _hang_up(reopened_then_closed_again) == []
    assert _hang_up(still_talking) == [EndWorkerFrame], "a noisy line still ends"


# --- "bye" after our goodbye (live call AU-20261226-004708: 3.3 s until the line dropped) ---


def _after_goodbye(said: str, phase: str) -> tuple[TurnState, list]:
    call = _caller()
    call.state.begin_closing(rating=True)
    call.state.closing_phase = phase
    if phase == "done":
        call.state.rating_phase = "asked"
    tasks = []

    def create_task(coro, name=None):
        tasks.append(name)
        coro.close()

    call.worker = SimpleNamespace(create_task=create_task)
    call._hang_up_after_bye = lambda: VoiceCall._hang_up_after_bye(call)
    call.hears(said)
    return call.state, tasks


@pytest.mark.parametrize(
    "said", ["Thank you. Bye.", "Bye.", "धन्यवाद।", "Okay, thank you, bye bye."]
)
def test_a_bye_ends_the_wait_for_a_rating(said):
    state, tasks = _after_goodbye(said, "done")
    assert tasks == ["hang-up-after-bye"] and state.said_bye
    state, tasks = _after_goodbye(said, "speaking")  # our own goodbye is finished first
    assert tasks == [] and state.said_bye


@pytest.mark.parametrize("said", ["जी।", "Okay.", "Five.", "Wait, what about my EMI?"])
def test_anything_else_does_not(said):
    state, tasks = _after_goodbye(said, "done")
    assert tasks == [] and not state.said_bye


def test_our_goodbye_is_never_said_twice():
    seen = []

    async def callback(view, properties=None):
        seen.append(properties.run_llm)

    state = TurnState(call_id="c1")
    state.begin_closing()
    params = SimpleNamespace(function_name="end_call", arguments={}, result_callback=callback)
    asyncio.run(VoiceCall._handler(SimpleNamespace(state=state), params))  # no bank to ask
    assert seen == [False] and state.closings == 1


# --- 6. "one moment" ----------------------------------------------------------------------


def _lookups(monkeypatch, answers_after: list[float]) -> list[str]:
    """Each lookup is answered after so many seconds; "one moment" is due after 0.05 s."""
    monkeypatch.setattr(call_module, "FILLER_AFTER", 0.05)
    said: list[str] = []

    class LLM:
        async def push_frame(self, frame):
            assert isinstance(frame, TTSSpeakFrame)
            said.append(frame.text)

    call = SimpleNamespace(
        lang=SimpleNamespace(current=HINDI), _filler_task=None, _fillers_said=0,
        _filler_last_time=False, note_agent_text=lambda t: None,
        guard=SimpleNamespace(add_server_sentence=lambda t: None),
    )  # fmt: skip
    call._filler = lambda llm: VoiceCall._filler(call, llm)

    async def as_it_is(text):
        return text

    call.localise = as_it_is

    async def go():
        for seconds in answers_after:
            VoiceCall.answer_is_due(call, LLM())
            await asyncio.sleep(seconds)
            VoiceCall.answer_begins(call)
        await asyncio.sleep(0.1)

    asyncio.run(go())
    return said


def test_one_moment_only_when_the_answer_is_slow(monkeypatch):
    assert _lookups(monkeypatch, [0.0, 0.01, 0.0]) == []
    assert len(_lookups(monkeypatch, [0.1])) == 1


def test_one_moment_is_never_said_twice_in_a_row_and_varies(monkeypatch):
    said = _lookups(monkeypatch, [0.1, 0.1, 0.1, 0.1])
    assert len(said) == 2 and said[0] != said[1]
    assert set(said) <= set(FILLERS[HINDI])
