"""The real call pipeline on Pipecat, with stand-ins for speech, the LLM, the line and the bank.

Review of 26 Dec 2026: these faults only show when the pieces run together, so neither the text
evals nor the tests of single functions could see them. The line plays faster than real time.
"""

import asyncio
import time

import pytest
from pipecat.audio.dtmf.types import KeypadEntry
from pipecat.frames.frames import (
    InputDTMFFrame,
    LLMContextFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    ProposedUserStartedSpeakingFrame,
    ProposedUserStoppedSpeakingFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameProcessor
from pipecat.services.llm_service import FunctionCallFromLLM, LLMService
from pipecat.services.settings import LLMSettings, TTSSettings
from pipecat.services.tts_service import TTSService
from pipecat.transports.base_input import BaseInputTransport
from pipecat.transports.base_output import BaseOutputTransport
from pipecat.transports.base_transport import BaseTransport, TransportParams
from pipecat.workers.runner import WorkerRunner

from aus_agent.clarity import ASKED_ALREADY_NOTE, NOT_HEARD, asks_to_repeat
from aus_agent.config import AgentSettings
from aus_agent.language import ReplyLanguage
from aus_agent.promises import promises_a_look, promises_verification
from aus_agent.safety.grounding import FALLBACK_EN, FALLBACK_HI
from aus_agent.voice import call as call_module
from aus_agent.voice import thinking
from aus_agent.voice.call import CANNOT_ANSWER, VoiceCall
from aus_shared.api import KeypadResponse
from aus_shared.envelope import ToolResult
from aus_shared.events import CallChannel
from aus_shared.tools import ToolStage

READBACK = (
    "I'll temporarily block your debit card ending 4 8 2 1. You can turn it on again at any time. "
    "Shall I go ahead? Say yes or no, or press 1 for yes and 2 for no."
)
ANSWER = "A fixed deposit pays a fixed rate of interest."
INSTRUCTIONS = "Please enter your date of birth on the keypad as 8 digits, then press hash."
FASTER = 4  # than real time
_UNSET = dict.fromkeys(
    ("system_instruction", "temperature", "max_tokens", "top_p", "top_k", "frequency_penalty",
     "presence_penalty", "seed", "user_turn_completion_config")
)  # fmt: skip


class _Ears(FrameProcessor):
    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)


class _Brain(LLMService):
    """Replies from a script: (text, tool)."""

    THINKS_FOR = 0.02  # seconds

    def __init__(self, script):
        settings = LLMSettings(model="stub", filter_incomplete_user_turns=False, **_UNSET)
        super().__init__(settings=settings)
        self.script, self.runs, self.seen = list(script), 0, []

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if not isinstance(frame, LLMContextFrame):
            await self.push_frame(frame, direction)
            return
        text, tool = self.script.pop(0) if self.script else ("I'm listening.", None)
        self.runs += 1
        self.seen.append(str(frame.context.messages))
        await self.push_frame(LLMFullResponseStartFrame())
        try:
            await asyncio.sleep(self.THINKS_FOR)
            if text:
                await self.push_frame(LLMTextFrame(text))
            if tool:
                call = FunctionCallFromLLM(
                    function_name=tool, tool_call_id=f"t{self.runs}", arguments={},
                    context=frame.context,
                )  # fmt: skip
                await self.run_function_calls([call])
        finally:  # also when the caller cuts it off, as the real services do
            await self.push_frame(LLMFullResponseEndFrame())


class _Voice(TTSService):
    """Streams like Sarvam: the request returns at once and the audio follows on its own."""

    def __init__(self, silent=()):
        super().__init__(
            push_stop_frames=True, push_start_frame=True, pause_frame_processing=True,
            sample_rate=8000, stop_frame_timeout_s=0.3,
            settings=TTSSettings(model="stub", voice="v", language=None),
        )  # fmt: skip
        self.silent, self.said = list(silent), []

    async def run_tts(self, text, context_id):
        self.said.append(text)
        if not any(s in text for s in self.silent):
            self.create_task(self._stream(text, context_id), name="audio")
        yield None

    async def _stream(self, text, context_id):
        await asyncio.sleep(0.05)
        for _ in range(max(1, len(text) // 14)):  # about a second for 14 letters
            sound = TTSAudioRawFrame(b"\x10\x20" * 8000, 8000, 1, context_id=context_id)
            await self.append_to_audio_context(context_id, sound)


class _In(BaseInputTransport):
    async def start(self, frame):
        await super().start(frame)
        await self.set_transport_ready(frame)


class _Out(BaseOutputTransport):
    _due = 0.0

    def __init__(self, params):
        super().__init__(params)
        self.played = []  # (what reached the line, when): "sound" is one of our small sounds

    async def start(self, frame):
        await super().start(frame)
        await self.set_transport_ready(frame)

    async def write_audio_frame(self, frame):
        # Paced by the clock: on Windows a sleep shorter than 16 ms may return at once.
        now = time.monotonic()
        kind = "speech" if isinstance(frame, TTSAudioRawFrame) else "sound"
        if not self.played or self.played[-1][0] != kind:
            self.played.append((kind, now))
        self._due = max(self._due, now) + len(frame.audio) / 16000 / FASTER
        if self._due - now > 0.05:
            await asyncio.sleep(self._due - now)
        return True


class _Line(BaseTransport):
    def __init__(self):
        super().__init__()
        params = TransportParams(audio_in_enabled=False, audio_out_enabled=True)
        self._in, self._out = _In(params), _Out(params)

    def input(self):
        return self._in

    def output(self):
        return self._out


class _Bank:
    def __init__(self):
        self.calls, self.lines, self.context = [], [], []

    async def call_tool(self, call_id, tool, args, evidence):
        self.calls.append((tool.value, evidence))
        if tool.value == "start_verification":
            return ToolResult.ok({"expect_keypad": True}, say=INSTRUCTIONS)
        if tool.value == "prepare_card_action":
            return ToolResult.ok({"pending_id": "p1"}, say=READBACK)
        if tool.value == "get_rate":
            return ToolResult.ok({"rates": []})
        return ToolResult.ok({"done": True}, say="Your card is blocked now.")

    async def event(self, *args): ...

    async def turn(self, call_id, speaker, text, *_):
        if speaker == "agent":
            self.lines.append(text)

    async def keypad(self, call_id, digits, language=None):
        raise AssertionError("no digits were expected")

    def confirmed(self):
        return [e for tool, e in self.calls if tool == "confirm_card_action"]


def _run(monkeypatch, script, happens, silent=(), verified=True):
    """`happens(call, worker, voice)` is what the caller does. Returns the bank and the voice."""
    brain, voice, bank = _Brain(script), _Voice(silent), _Bank()
    bank.context = brain.seen
    monkeypatch.setattr(call_module, "make_stt", lambda *a: _Ears())
    monkeypatch.setattr(call_module, "make_tts", lambda *a: voice)
    monkeypatch.setattr(call_module, "make_llm", lambda s: brain)

    async def go():
        settings = AgentSettings(_env_file=None)
        call = VoiceCall(bank, settings, "c1", None, CallChannel.EVAL_AUDIO)
        if verified:
            call.state.stage, call.state.auth_level = ToolStage.VERIFIED, 2
        worker = call.build(line := _Line())
        voice.played = line.output().played
        runner = WorkerRunner(handle_sigint=False)
        await runner.add_workers(worker)
        running = asyncio.create_task(runner.run())
        await asyncio.sleep(0.3)
        try:
            await asyncio.wait_for(happens(call, worker, voice), 25)
        finally:
            await runner.cancel()
            await asyncio.wait_for(running, 10)

    asyncio.run(go())
    return bank, voice


async def _makes_a_sound(worker):
    await worker.queue_frame(VADUserStartedSpeakingFrame(start_secs=0.8))
    await asyncio.sleep(0.2)
    await worker.queue_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2))


async def _says(worker, text):
    for frame in (ProposedUserStartedSpeakingFrame(), VADUserStartedSpeakingFrame(start_secs=0.2)):
        await worker.queue_frame(frame)
    await asyncio.sleep(0.2)
    await worker.queue_frame(ProposedUserStoppedSpeakingFrame())
    await worker.queue_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2))
    await worker.queue_frame(TranscriptionFrame(text, "", "", finalized=True))


async def _until(true, seconds=12):
    for _ in range(int(seconds / 0.02)):
        if true():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("it never happened")


@pytest.mark.parametrize("first", ["Don't worry.", ""])
def test_a_yes_over_the_readback_runs_nothing(monkeypatch, first):
    """A short line before the read-back used to be taken for it: its end marked the read-back as
    heard, and a "haan" said over the read-back ran the card action."""

    async def happens(call, worker, voice):
        await _says(worker, "Block my debit card.")
        await _until(lambda: READBACK in voice.said)
        await asyncio.sleep(1.0)  # any line before it has ended, and the read-back is playing
        await _says(worker, "Haan.")
        await asyncio.sleep(0.3)
        assert not bank_calls(call)
        await _until(lambda: call.state.readback_completed)
        await _says(worker, "Haan, kar do.")
        await _until(lambda: bank_calls(call))

    def bank_calls(call):
        return call.bank.confirmed()

    script = [(first, "prepare_card_action"), ("", "confirm_card_action")]
    bank, _ = _run(monkeypatch, script, happens)
    (evidence,) = bank.confirmed()
    assert evidence.readback_completed and evidence.last_user_transcript == "Haan, kar do."


def test_a_readback_without_sound_is_played_again_and_never_mutes_the_caller(monkeypatch):
    monkeypatch.setattr(call_module, "READBACK_LOST", 1.5)

    async def happens(call, worker, voice):
        await _says(worker, "Block my debit card.")
        await _until(lambda: voice.said.count(READBACK) == 2)
        await _until(lambda: CANNOT_ANSWER[call.lang.current] in voice.said)
        assert call.state.readback_phase is None and not call.state.readback_completed

    _run(monkeypatch, [("", "prepare_card_action")], happens, silent=["temporarily"])


def test_a_key_pressed_during_the_readback_is_not_an_answer(monkeypatch):
    async def happens(call, worker, voice):
        await _says(worker, "Block my debit card.")
        await _until(lambda: call.state.readback_phase == "speaking")
        await worker.queue_frame(InputDTMFFrame(button=KeypadEntry("1")))
        await _until(lambda: call.state.readback_completed)
        assert call.state.last_keypad_digit is None and not call.bank.confirmed()
        await worker.queue_frame(InputDTMFFrame(button=KeypadEntry("1")))
        await _until(lambda: call.bank.confirmed())

    script = [("", "prepare_card_action"), ("", "confirm_card_action")]
    bank, _ = _run(monkeypatch, script, happens)
    assert [e.keypad_digit for e in bank.confirmed()] == ["1"]


def test_an_empty_reply_is_tried_again(monkeypatch):
    async def happens(call, worker, voice):
        await _says(worker, "What is a fixed deposit?")
        await _until(lambda: "It pays a fixed rate." in voice.said, 8)
        # Live call, 26 Dec 2026: "I'll check that again", then "sorry, I didn't catch that".
        assert not {FALLBACK_HI, FALLBACK_EN} & set(voice.said), "tried again without a word"

    _run(monkeypatch, [("", None), ("It pays a fixed rate.", None)], happens)


def test_a_caller_who_goes_on_talking_is_not_talked_over(monkeypatch):
    """Simulated call, 26 Dec 2026: "Hello," and, after a breath, the question. The reply to the
    "Hello" was cut off, taken for an empty one and asked for again, over the question."""
    monkeypatch.setattr(_Brain, "THINKS_FOR", 0.4)

    async def happens(call, worker, voice):
        await _says(worker, "Hello,")
        await _until(lambda: call.bank.context)  # the LLM is on it
        await worker.queue_frame(ProposedUserStartedSpeakingFrame())
        await worker.queue_frame(VADUserStartedSpeakingFrame(start_secs=0.8))
        await asyncio.sleep(1.5)
        assert not voice.said, "the caller is still talking"
        await worker.queue_frame(ProposedUserStoppedSpeakingFrame())
        await worker.queue_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2))
        words = "what is a fixed deposit?"
        await worker.queue_frame(TranscriptionFrame(words, "", "", finalized=True))
        await _until(lambda: ANSWER in voice.said)

    script = [("How may I help?", None), (ANSWER, None), (ANSWER, None)]
    bank, voice = _run(monkeypatch, script, happens)
    assert len(bank.context) == 2 and voice.said == [ANSWER]


def test_noise_over_an_answer_does_not_end_it(monkeypatch):
    monkeypatch.setattr(call_module, "NO_WORDS_SECONDS", 0.6)
    long = "A fixed deposit keeps your money for a set time and pays a fixed rate of interest."

    async def happens(call, worker, voice):
        await _says(worker, "Tell me about deposits.")
        for rest in ("The rest of it.", "And the rest again."):
            await _until(lambda: call.state.agent_speaking)
            await _makes_a_sound(worker)
            await _until(lambda rest=rest: rest in voice.said, 8)

    script = [(long, None), ("The rest of it.", None), ("And the rest again.", None)]
    _run(monkeypatch, script, happens)


# --- words said over the agent (review of the real calls, 29 Dec 2026) -------------------
OFFER = (
    "The Vetta card has a yearly fee. Would you like to know about the late payment fee, or the "
    "foreign currency markup?"
)


async def _says_briefly(worker, text):
    """Too short for our own voice detection, which needs 0.8 s."""
    await worker.queue_frame(ProposedUserStartedSpeakingFrame())
    await asyncio.sleep(0.05)
    await worker.queue_frame(ProposedUserStoppedSpeakingFrame())
    await worker.queue_frame(TranscriptionFrame(text, "", "", finalized=True))


@pytest.mark.parametrize(
    ("reply", "word", "after", "answered"),
    [
        (OFFER, "हाँ।", 1.0, True),  # over the end of our question: 15 s of silence before
        (OFFER, "Hmm.", 1.0, False),
        (OFFER.replace("?", "."), "हाँ।", 1.0, False),  # no question was asked: only listening
        (ANSWER, "Senior?", 0.1, True),  # one word is a question too
    ],
)
def test_a_word_over_the_agent_is_answered_once_it_stops(monkeypatch, reply, word, after, answered):
    monkeypatch.setattr(thinking.Thinking, "sound_for", lambda *_: None)

    async def happens(call, worker, voice):
        await _says(worker, "Tell me about that, please.")
        await _until(lambda: call.state.agent_speaking)
        await asyncio.sleep(after)
        assert call.state.agent_speaking, "said while the agent speaks"
        await _says_briefly(worker, word)
        await _until(lambda: not call.state.agent_speaking)
        await asyncio.sleep(1.0)

    bank, voice = _run(monkeypatch, [(reply, None), ("Here it is.", None)], happens)
    assert len(bank.context) == (2 if answered else 1)
    assert not answered or word in bank.context[1]
    assert voice.said[0].startswith(reply[:20]), "the agent was not cut off"


def test_a_yes_at_the_start_of_a_long_question_counts(monkeypatch):
    """It was kept only within 2 s of our stopping, and a long question takes 5 s to say."""
    monkeypatch.setattr(thinking.Thinking, "sound_for", lambda *_: None)
    monkeypatch.setattr(call_module, "YES_WITHIN", 0.1)

    async def happens(call, worker, voice):
        await _says(worker, "Tell me about that, please.")
        await _until(lambda: call.state.agent_speaking)
        await asyncio.sleep(0.9)
        await _says_briefly(worker, "हाँ।")
        await _until(lambda: "Here it is." in voice.said)

    _run(monkeypatch, [(OFFER, None), ("Here it is.", None)], happens)


@pytest.mark.parametrize("wait", [0.6, 0.0])
def test_a_rating_key_over_the_goodbye_counts(monkeypatch, wait):
    goodbye = "Thank you for calling. Please rate this call from 1 to 5 on the keypad. Good day."
    rated = []

    async def happens(call, worker, voice):
        async def event(_, kind, data):
            rated.append((kind, data))

        call.bank.event = event
        call.state.begin_closing(rating=True)
        await call.speak(goodbye, call_module.GOODBYE)
        await _until(lambda: call.state.closing_phase == "speaking")
        await asyncio.sleep(wait)
        await worker.queue_frame(InputDTMFFrame(button=KeypadEntry("5")))
        await _until(lambda: len(voice.said) == 2, 2)
        await asyncio.sleep(0.5)
        assert call.state.rating_phase == "given"

    _run(monkeypatch, [], happens)
    assert rated == [("feedback.received", {"rating": 5})]


def test_a_code_typed_over_the_instructions_ends_them(monkeypatch):
    async def happens(call, worker, voice):
        async def keypad(call_id, digits, language=None):
            return KeypadResponse(accepted=False, status="VERIFICATION_FAILED", say="Try again.")

        call.bank.keypad = keypad
        await _says(worker, "What is my balance?")
        await _until(lambda: call.state.agent_speaking and call.state.awaiting_keypad)
        started = time.monotonic()
        for key in "01011990":
            await worker.queue_frame(InputDTMFFrame(button=KeypadEntry(key)))
        await _until(lambda: "Try again." in voice.said)
        assert time.monotonic() - started < 1.0, "the rest of the instructions was played first"

    _run(monkeypatch, [("", "start_verification")], happens, verified=False)


def test_a_word_over_the_agent_and_then_a_sentence_get_one_answer(monkeypatch):
    monkeypatch.setattr(thinking.Thinking, "sound_for", lambda *_: None)

    async def happens(call, worker, voice):
        await _says(worker, "Tell me about that, please.")
        await _until(lambda: call.state.agent_speaking)
        await _says_briefly(worker, "Senior?")
        await asyncio.sleep(0.1)
        await _says(worker, "What does a senior citizen get?")
        await _until(lambda: "Half a percent more." in voice.said)
        await asyncio.sleep(1.0)

    script = [(OFFER, None), ("Half a percent more.", None), ("Not this one.", None)]
    bank, _ = _run(monkeypatch, script, happens)
    assert len(bank.context) == 2


def test_one_more_word_over_our_hmm_belongs_to_the_question(monkeypatch):
    monkeypatch.setattr(_Brain, "THINKS_FOR", 0.8)

    async def happens(call, worker, voice):
        await _says(worker, "Tell me about a credit card.")
        await _until(lambda: voice.played)
        await _says_briefly(worker, "Vetta.")
        await _until(lambda: ANSWER in voice.said)

    bank, voice = _run(monkeypatch, [("Not this one.", None), (ANSWER, None)], happens)
    assert "Not this one." not in voice.said and "Vetta" in bank.context[1]


def test_speech_without_words_is_asked_about_once(monkeypatch):
    """Too soft to make out: "could you say it once more?", and not a second time until the
    caller has been understood."""
    monkeypatch.setattr(call_module, "NO_WORDS_SECONDS", 0.6)

    async def happens(call, worker, voice):
        async def quiet():
            await _until(lambda: call.state.agent_speaking)
            await _until(lambda: not call.state.agent_speaking)
            await asyncio.sleep(0.2)

        await _says(worker, "Tell me about deposits.")
        await quiet()
        line = NOT_HEARD[call.lang.current]  # in English by now
        await _makes_a_sound(worker)
        await _until(lambda: line in voice.said)
        await quiet()
        await _makes_a_sound(worker)  # a television, perhaps: not asked about again
        await asyncio.sleep(1.5)
        assert voice.said.count(line) == 1
        await _says(worker, "What is the balance?")  # understood
        await _until(lambda: "Which account?" in voice.said)
        await quiet()
        await _makes_a_sound(worker)
        await _until(lambda: voice.said.count(line) == 2)

    script = [("It pays a fixed rate.", None), ("Which account?", None)]
    bank, _ = _run(monkeypatch, script, happens)
    assert ASKED_ALREADY_NOTE[:40] in bank.context[1]  # so the LLM does not ask again itself


def test_a_sound_while_an_answer_is_due_is_not_asked_about(monkeypatch):
    monkeypatch.setattr(call_module, "NO_WORDS_SECONDS", 0.4)

    async def happens(call, worker, voice):
        await _says(worker, "Block my debit card.")
        await _until(lambda: call.state.readback_completed)
        await _makes_a_sound(worker)  # the read-back asks for yes or no by itself
        await asyncio.sleep(1.5)
        assert NOT_HEARD[call.lang.current] not in voice.said

    _run(monkeypatch, [("", "prepare_card_action")], happens)


def test_a_small_sound_fills_the_wait_and_is_not_taken_for_the_answer(monkeypatch):
    """Owner, 26 Dec 2026: the silence before an answer sounds like a robot. The sound comes
    first; the reply time, the agent's own state and the LLM know nothing of it."""
    monkeypatch.setattr(_Brain, "THINKS_FOR", 0.8)

    async def happens(call, worker, voice):
        await _says(worker, "What is a fixed deposit?")
        await _until(lambda: voice.played)
        assert not call.state.agent_speaking and not call.latencies_ms
        await _until(lambda: call.latencies_ms)
        (first, sound_at), (then, answer_at) = voice.played
        assert (first, then) == ("sound", "speech") and answer_at - sound_at > 0.5
        await _until(lambda: not call.state.agent_speaking)
        assert "…" in call.bank.lines[0] and call.bank.lines[0].endswith(ANSWER), (
            "the console shows both"
        )
        await _says(worker, "And what else?")
        await _until(lambda: len(call.bank.context) == 2)

    bank, voice = _run(monkeypatch, [(ANSWER, None), ("Anything else?", None)], happens)
    assert "…" not in bank.context[1] and ANSWER in bank.context[1]
    assert voice.said[0] == ANSWER, "the voice service is not asked for the sound"


@pytest.mark.parametrize("heard", ["Hmm.", "Okay.", "haan"])
def test_our_sound_from_a_loudspeaker_does_not_cut_off_the_answer(monkeypatch, heard):
    monkeypatch.setattr(_Brain, "THINKS_FOR", 0.8)

    async def happens(call, worker, voice):
        await _says(worker, "What is a fixed deposit?")
        await _until(lambda: voice.played)
        await worker.queue_frame(TranscriptionFrame(heard, "", "", finalized=True))
        await _until(lambda: ANSWER in voice.said)
        assert call.state.last_user_transcript == "What is a fixed deposit?"

    bank, _ = _run(monkeypatch, [(ANSWER, None)], happens)
    assert len(bank.context) == 1, "the LLM was asked once"


def test_more_words_over_the_sound_are_the_callers(monkeypatch):
    monkeypatch.setattr(_Brain, "THINKS_FOR", 0.8)

    async def happens(call, worker, voice):
        await _says(worker, "What is a fixed deposit?")
        await _until(lambda: voice.played)
        await _says(worker, "And a recurring deposit?")
        await _until(lambda: ANSWER in voice.said)

    bank, voice = _run(monkeypatch, [("Not this one.", None), (ANSWER, None)], happens)
    assert "Not this one." not in voice.said and "recurring" in bank.context[1]


def test_a_question_asked_over_an_answer_gets_a_sound_too(monkeypatch):
    """Simulated call, 26 Dec 2026: the turn is over before the agent's own voice has stopped."""
    monkeypatch.setattr(thinking, "SKIP", 0.0)
    monkeypatch.setattr(_Brain, "THINKS_FOR", 0.8)
    long = "A fixed deposit keeps your money for a set time and pays a fixed rate of interest."

    async def happens(call, worker, voice):
        await _says(worker, "What is a fixed deposit?")
        await _until(lambda: call.state.agent_speaking)
        voice.played.clear()
        await _says(worker, "And how much is the annual fee?")
        await _until(lambda: ANSWER in voice.said)
        await _until(lambda: voice.played and voice.played[-1][0] == "speech")
        assert "sound" in [kind for kind, _ in voice.played]

    _run(monkeypatch, [(long, None), (ANSWER, None)], happens)


def test_no_sound_while_a_yes_is_being_acted_on(monkeypatch):
    """An "okay" there would say the card is blocked before it is."""
    monkeypatch.setattr(thinking, "SKIP", 0.0)

    async def happens(call, worker, voice):
        await _says(worker, "Block my debit card.")
        await _until(lambda: call.state.readback_completed)
        voice.played.clear()
        monkeypatch.setattr(_Brain, "THINKS_FOR", 0.5)
        await _says(worker, "Yes, go ahead.")
        await _until(lambda: "Your card is blocked now." in voice.said)
        await _until(lambda: voice.played)
        assert voice.played[0][0] == "speech"

    _run(monkeypatch, [("", "prepare_card_action"), ("", "confirm_card_action")], happens)


@pytest.mark.parametrize(
    ("reply", "asks"),
    [
        ("Sorry, I didn't catch that. Could you say it once more?", True),
        ("Could you please repeat the city?", True),
        ("माफ़ कीजिए, मैं ठीक से समझ नहीं पाई। एक बार फिर बताएँगे?", True),
        ("कृपया दोबारा बोलिए।", True),
        ("Your balance is ₹2,05,023.", False),
        ("Which card should I block, the debit card or the credit card?", False),
        ("You can switch it on again at any time.", False),
        ("आप इसे कभी भी फिर से चालू कर सकते हैं।", False),
        ("I couldn't get that answer just now.", False),
    ],
)
def test_only_a_request_to_repeat_counts(reply, asks):
    assert asks_to_repeat(reply) is asks


@pytest.mark.parametrize("calls_the_tool", [False, True])
def test_verification_that_was_announced_is_started_once(monkeypatch, calls_the_tool):
    """Evals, 26 Dec 2026: "I'll start verification now", and then nothing happened."""
    tool = "start_verification" if calls_the_tool else None

    async def happens(call, worker, voice):
        await _says(worker, "What is my balance?")
        await _until(lambda: INSTRUCTIONS in voice.said)
        await _until(lambda: call.state.awaiting_keypad)
        await asyncio.sleep(1.0)

    script = [("I'll start verification now.", tool), ("", None)]
    bank, voice = _run(monkeypatch, script, happens, verified=False)
    assert [t for t, _ in bank.calls] == ["start_verification"]
    assert voice.said.count(INSTRUCTIONS) == 1


@pytest.mark.parametrize(
    ("reply", "promised"),
    [
        ("I'll start verification now.", True),
        ("I’ll need to verify you first.", True),
        ("Please type the requested details on your keypad.", True),
        ("Verification ज़रूरी है; मैं verification शुरू कर रही हूँ।", True),
        ("कृपया keypad पर अपनी जानकारी डालिए।", True),
        ("I can tell you your balance after verification.", False),
        ("क्या मैं verification शुरू करूँ?", False),
        ("Only the account holder can be verified, so your wife will need to call.", False),
        ("This needs no verification. The rate is 7%.", False),
    ],
)
def test_what_counts_as_announcing_verification(reply, promised):
    assert promises_verification(reply) is promised


@pytest.mark.parametrize("looked_up", [False, True])
def test_a_promise_to_check_is_followed_by_the_answer(monkeypatch, looked_up):
    """Typed question, 26 Dec 2026: "I'll check the rate sheet", and nothing was looked up. On a
    call the caller would have sat waiting for an answer that never came."""
    promise, answer = "I'll check the rate sheet for you.", "It is on the sheet."

    async def happens(call, worker, voice):
        await _says(worker, "What is the minimum balance of the Ivy account?")
        await _until(lambda: answer in voice.said, 8)
        await asyncio.sleep(0.5)

    script = [(promise, "get_rate" if looked_up else None), (answer, None)]
    bank, voice = _run(monkeypatch, script, happens)
    assert len(bank.context) == 2 and voice.said.count(promise) == 1
    assert CANNOT_ANSWER[ReplyLanguage.ENGLISH] not in voice.said


@pytest.mark.parametrize(
    ("reply", "promised"),
    [
        ("Ivy account का minimum balance जानने के लिए मैं rate sheet check करती हूँ।", True),
        ("एक second, मैं देखती हूँ।", True),
        ("Student account के लिए मैं rate sheet से जाँच करती हूँ।", True),
        ("मैं check करके बताती हूँ।", True),
        ("मैं इसका charge देख रही हूँ।", True),
        ("I'll check the rate sheet for you.", True),
        ("Let me look that up.", True),
        # Typed run, 27 Dec 2026: said with no tool called, so the caller would have waited.
        ("Student account का minimum balance मैं rate sheet से check करके बता सकती हूँ।", True),
        ("मैं rate sheet देखकर बता सकती हूँ।", True),
        ("मैं आपके लिए balance check कर सकती हूँ।", False),
        ("क्या मैं check करूँ?", False),
        ("मैं check करती हूँ। FD का rate 7.10% है।", False),  # and then it says it
        ("Let me confirm: is it the Vetta card?", False),
        ("Let me know if you need the documents.", False),
        ("आप AU 0101 app में balance देख सकते हैं।", False),
        ("The cards team will check it.", False),
    ],
)
def test_what_counts_as_a_promise_to_look(reply, promised):
    assert promises_a_look(reply) is promised


def test_we_do_not_have_it_is_not_said_before_a_look(monkeypatch):
    """ "I don't have that fee. Shall I connect you?", and the fee is on the sheet."""
    asked, offer = "What is the processing fee on a loan against property?", "I can connect you."

    async def happens(call, worker, voice):
        await _says(worker, asked)
        await _until(lambda: "It is on the sheet." in voice.said, 8)

    script = [(f"I don't have that information. {offer}", None), ("", "get_rate"),
              ("It is on the sheet.", None)]  # fmt: skip
    bank, voice = _run(monkeypatch, script, happens)
    assert [t for t, _ in bank.calls] == ["get_rate"]
    assert offer not in voice.said and "I don't have that information." not in voice.said


def test_an_offer_of_the_team_does_not_come_before_the_answer(monkeypatch):
    """AU-20261229-011525: "nothing in the last 30 days" was held back for its 30, and the caller
    heard "I can connect you to the team. One moment, let me check. There is no request"."""
    offer, answer = "I can connect you to our team.", "No request is on record."

    async def happens(call, worker, voice):
        await _says(worker, "Do you know why I called last time?")
        await _until(lambda: answer in voice.said, 8)

    script = [(f"There is nothing in the last 47 days. {offer}", None), (answer, None)]
    _, voice = _run(monkeypatch, script, happens)
    assert offer not in voice.said and voice.said.index(FALLBACK_EN) < voice.said.index(answer)


def test_what_the_bank_gave_us_is_told_and_not_denied(monkeypatch):
    """AU-20261229-011293: the registration number is in the bank's papers; we said six times that
    we had no information, while the caller's words were written a new way each time."""
    denial = "I don't have information about that."
    answer = "AU is a registered SIF Distributor. Its ARN number is ARN-124591."

    async def happens(call, worker, voice):
        await _says(worker, "Can you tell me about A U distributor registration?")
        await _until(lambda: "ARN-124591" in " ".join(voice.said), 8)
        call.state.attempts.we_said(denial)
        await asyncio.sleep(0.3)
        await _says(worker, "No, I am asking about Xylo distributor registration.")
        await _until(lambda: "Yes, that one." in voice.said, 8)

    script = [(denial, None), (answer, None), ("Yes, that one.", None)]
    bank, voice = _run(monkeypatch, script, happens)
    assert denial not in voice.said and FALLBACK_EN not in voice.said
    assert "ARN-124591" in str(bank.context[1])  # the retry had the lines in front of it
    assert "asked for the same thing 2 times" in str(bank.context[2])
    assert "SIF distributor registration" in str(bank.context[2])  # not "Xylo"


def test_we_do_not_have_it_is_said_after_a_look(monkeypatch):
    said = "I don't have that information."

    async def happens(call, worker, voice):
        await _says(worker, "What is the penalty for closing a deposit early, what is the charge?")
        await _until(lambda: said in voice.said, 8)

    bank, voice = _run(monkeypatch, [("", "get_rate"), (said, None)], happens)
    assert len(bank.context) == 2 and FALLBACK_EN not in voice.said
