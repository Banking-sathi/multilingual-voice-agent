"""Our pipeline processors. Order in the pipeline:

transport in -> KeypadRouter -> STT -> LanguageEar -> InputRedaction -> user aggregator -> LLM
  -> PreSpeechChecks -> TTS -> transport out -> SpeechMonitor -> assistant aggregator

They share one VoiceCall's state, so what actually happened on the line (the caller's words,
whether a read-back finished playing, a keypad press) is recorded by code, never by the LLM.
"""

import asyncio
import re
import time
from typing import TYPE_CHECKING

from loguru import logger
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    EndWorkerFrame,
    Frame,
    FunctionCallsStartedFrame,
    InputDTMFFrame,
    InterimTranscriptionFrame,
    InterruptionFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
    LLMMessagesAppendFrame,
    LLMTextFrame,
    MetricsFrame,
    STTUpdateSettingsFrame,
    TranscriptionFrame,
    TTSSpeakFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
    TTSTextFrame,
    TTSUpdateSettingsFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.turns.user_mute import BaseUserMuteStrategy

from aus_agent.clarity import asks_to_repeat
from aus_agent.heard_names import right_names
from aus_agent.language import ReplyLanguage
from aus_agent.promises import promises_a_look
from aus_agent.safety.grounding import FALLBACK_EN, FALLBACK_HI
from aus_agent.safety.redaction import ENDS_ON_SECRET, redact
from aus_agent.voice.ear import HEARD, UNOFFERED

if TYPE_CHECKING:
    from aus_agent.voice.call import VoiceCall

_SENTENCE_END = re.compile(r"[.!?।]\s")
# "Final rate and terms depend on your profile": true once, and tiresome after every rate.
_OFFERS_THE_TEAM = re.compile(r"\bconnect\b|जोड़|\bteam\b|\bdesk\b", re.I)
_PROFILE_LINE = re.compile(
    r"(?:^|(?<=\S)\s*[;,—]\s*(?:और |and |but )?)\s*(?:the )?(?:(?:final|अंतिम|rate|terms)\b"
    r"|(?:ਅੰਤਿਮ|இறுதி|అంతిమ|চূড়ান্ত|અંતિમ|ಅಂತಿಮ)(?=\s))"
    r"(?![^.।?;]*(?:eligib|approv|पात्र))[^.।?;\d]*(?:profile|प्रोफ़ाइल|प्रोफाइल)[^.।?;\d]*(?=[.।]?\s*$)",
    re.I,
)
# A pause this long ends an entry typed without '#': shorter when it could be a whole one.
KEYPAD_SUBMIT_AFTER_SECONDS = 5.0
KEYPAD_PART_SECONDS = 10.0
KEYPAD_MAX = 16  # the bank takes no more
# Marks on the bank's sentences whose playing matters. Text-to-speech repeats the mark on that
# sentence's own text frame, which always comes between its start and its stop, so other speech
# is never taken for it.
READBACK, GOODBYE, HANDOVER = "readback", "goodbye", "handover"


class KeypadRouter(FrameProcessor):
    """Keypad digits go to the control layer and nowhere else (no STT, LLM, transcript or log).

    - 1 or 2 right after a read-back: recorded as confirmation evidence, and the LLM is told to
      call confirm_card_action.
    - Anything else: buffered until '#' (or a pause), then sent to the bank's /session/keypad.
    """

    def __init__(self, call: "VoiceCall", **kwargs) -> None:
        super().__init__(**kwargs)
        self.call = call
        self._digits = ""
        self._timer: asyncio.Task | None = None

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if not isinstance(frame, InputDTMFFrame):
            await self.push_frame(frame, direction)
            return
        key = str(frame.button.value)
        state = self.call.state
        if state.ended:
            # The call is closing: the only key still taken is a 1 to 5 rating.
            asked = state.rating_phase == "asked" or (
                state.rating_phase == "queued" and state.closing_phase in ("speaking", "done")
            )
            if asked and key in "12345":
                await self._cut_off()  # they need not hear the rest of the goodbye
                await self.call.on_rating(key)
            return
        if state.readback_phase is not None and not state.awaiting_keypad:
            # Pressed before the read-back has ended: not an answer to it, and not a code
            # either. The answer is asked for as soon as it has played (after_readback).
            state.last_words_at = time.monotonic()
            return
        if (
            key in ("1", "2")
            and not self._digits
            and state.readback_completed
            and state.readback_text
            and not state.awaiting_keypad  # a code or a birth date may start with 1 or 2
        ):
            if state.last_keypad_digit is not None:
                return  # pressed twice: the first press is being answered
            state.last_keypad_digit = key
            await self.call.append_system(
                f"The caller pressed {key} on the keypad in reply to the read-back. "
                "Call confirm_card_action.",
                run_llm=True,
            )
            return
        whole = len(self._digits) in (4, state.keypad_length)
        if key == "#" or (key == "*" and whole):
            await self._submit()
            return
        if key == "*":  # start again
            self._digits = ""
            return
        if len(self._digits) >= KEYPAD_MAX:
            return
        self._digits += key
        self.call.last_key_at = time.monotonic()  # typing is not silence (idle prompts)
        if state.awaiting_keypad and len(self._digits) == state.keypad_length:
            await self._submit()  # a whole code or birth date: no need to wait for '#'
            return
        if self._timer:
            self._timer.cancel()
        part = state.awaiting_keypad and len(self._digits) not in (4, state.keypad_length)
        wait = KEYPAD_PART_SECONDS if part else KEYPAD_SUBMIT_AFTER_SECONDS
        self._timer = asyncio.create_task(self._submit_later(wait))

    async def _submit_later(self, wait: float) -> None:
        await asyncio.sleep(wait)
        await self._submit()

    async def _submit(self) -> None:
        digits, self._digits = self._digits, ""
        if self._timer and self._timer is not asyncio.current_task():
            self._timer.cancel()
        self._timer = None
        if digits:
            if self.call.state.awaiting_keypad:
                await self._cut_off()  # the entry is in: the rest of the instructions is not needed
            await self.call.on_keypad(digits)

    async def _cut_off(self) -> None:
        if self.call.state.agent_speaking:
            await self.broadcast_interruption()


async def push_speech_switch(processor: FrameProcessor, call: "VoiceCall") -> None:
    """The call changed language: speech-to-text (upstream) listens in it from the next
    utterance; the new language reaches text-to-speech ahead of the reply, because frames
    downstream stay in order."""
    if (switch := call.take_speech_switch()) is None:
        return
    stt_delta, tts_delta = switch
    if stt_delta is not None:
        await processor.push_frame(STTUpdateSettingsFrame(delta=stt_delta), FrameDirection.UPSTREAM)
    await processor.push_frame(TTSUpdateSettingsFrame(delta=tts_delta), FrameDirection.DOWNSTREAM)


class InputRedaction(FrameProcessor):
    """Secrets and long numbers out of the transcript before the LLM and logs; records the
    caller's words and language for the control layer's evidence."""

    def __init__(self, call: "VoiceCall", **kwargs) -> None:
        super().__init__(**kwargs)
        self.call = call
        self._secret_begun = False  # the last line ended on "my OTP is"

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if isinstance(frame, InterimTranscriptionFrame | TranscriptionFrame) and (
            self.call.thinking.echo(frame.text)
        ):
            return  # our own "hmm" from their loudspeaker: not the caller's words
        if isinstance(frame, VADUserStartedSpeakingFrame | VADUserStoppedSpeakingFrame):
            state = self.call.state
            state.caller_speaking = isinstance(frame, VADUserStartedSpeakingFrame)
            state.last_sound_at = time.monotonic()
        elif isinstance(frame, InterimTranscriptionFrame):
            # Words are coming in: sooner than our own voice detection says so.
            self.call.state.last_sound_at = time.monotonic()
            strict = self.call.state.awaiting_keypad or self._secret_begun
            frame.text = redact(frame.text, strict=strict).text
        elif isinstance(frame, TranscriptionFrame):
            # "My OTP is" ... "482913": the digits may arrive as a line of their own.
            strict = self.call.state.awaiting_keypad or self._secret_begun
            red = redact(frame.text, strict=strict)
            red.text = right_names(red.text)
            self._secret_begun = bool(ENDS_ON_SECRET.search(red.text))
            frame.text = red.text
            note = await self.call.on_caller_words(red, frame.metadata.get(HEARD))
            if (other := frame.metadata.get(UNOFFERED)) is not None:
                note = "\n".join(filter(None, (note, self.call.not_offered_note(other))))
            # Back in Hindi but still written in the old script: the LLM gets Devanagari, or it
            # answers in the script it sees.
            frame.text = self.call.lang.in_reply_script(red.text)
            await push_speech_switch(self, self.call)
            if (pace_delta := self.call.take_pace_change()) is not None:
                await self.push_frame(TTSUpdateSettingsFrame(delta=pace_delta), direction)
            if note:
                await self.push_frame(
                    LLMMessagesAppendFrame([{"role": "system", "content": note}], run_llm=False),
                    direction,
                )
        await self.push_frame(frame, direction)


class PreSpeechChecks(FrameProcessor):
    """Every sentence the LLM writes is checked before it reaches text-to-speech.

    Sentences are released as soon as they end, so this adds no delay beyond the sentence
    buffering text-to-speech does anyway. Server-written sentences arrive as TTSSpeakFrame and
    pass untouched.
    """

    CUT_OFF_NEWS = 0.1  # seconds

    def __init__(self, call: "VoiceCall", **kwargs) -> None:
        super().__init__(**kwargs)
        self.call = call
        self._buffer = ""
        self._kept = 0
        self._blocked: list[tuple[str, list[str]]] = []
        self._began = 0.0
        self._wrote = False  # this reply had any text at all
        self._cut_off_at = 0.0  # when the caller last cut a reply off
        self._said, self._used_tool = "", False  # what was let through, and any tool call
        self._profile_line_said = False  # in this call

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMFullResponseStartFrame):
            self._buffer, self._kept, self._blocked = "", 0, []
            self._began, self._wrote = time.monotonic(), False
            self._said, self._used_tool = "", False
            await self.push_frame(frame, direction)
        elif isinstance(frame, FunctionCallsStartedFrame):
            self._used_tool = True
            await self.push_frame(frame, direction)
        elif isinstance(frame, LLMTextFrame):
            self._wrote = self._wrote or bool(frame.text.strip())
            self._buffer += frame.text
            while (m := _SENTENCE_END.search(self._buffer)) is not None:
                sentence, self._buffer = self._buffer[: m.end()], self._buffer[m.end() :]
                await self._release(sentence, direction)
        elif isinstance(frame, LLMFullResponseEndFrame):
            if self._buffer.strip():
                await self._release(self._buffer, direction)
            self._buffer = ""
            if self._blocked:
                # "Final terms depend on your profile" without the rate before it is no answer.
                failed = self._kept <= len(self._blocked)
                await self.call.on_guard_blocked(self._blocked, nothing_kept=failed)
            elif not self._wrote:
                self.create_task(self._nothing_said(self._began), name="empty-reply")
            await self.push_frame(frame, direction)
            if self._used_tool:
                return
            if self.call.state.verification_due(self._said):
                await self.call.start_verification()
            elif not self._blocked and promises_a_look(self._said):
                await self.call.on_promise_only()
        elif isinstance(frame, InterruptionFrame):
            self._buffer, self._cut_off_at = "", time.monotonic()
            await self.push_frame(frame, direction)
        else:
            await self.push_frame(frame, direction)

    async def _nothing_said(self, began: float) -> None:
        """An empty reply is asked for again, unless it is empty because the caller went on
        talking: that turn gets its own answer, and ours would be spoken over them. The news of
        the interruption can arrive just after the end of the reply."""
        await asyncio.sleep(self.CUT_OFF_NEWS)
        if self._cut_off_at < began:
            await self.call.on_empty_reply(began)

    async def _release(self, sentence: str, direction: FrameDirection) -> None:
        state = self.call.state
        if state.transfer_phase is not None or state.closing_phase is not None:
            # The line is moving to a person or closing: the server's sentence is the last
            # thing said. Observed 14 Dec: a second reply announced the transfer again.
            self._kept += 1  # not a failure: nothing more should be said
            return
        if self.call.already_spoken(sentence):
            # The LLM repeating a server sentence the caller just heard: drop it quietly.
            # Observed 12 Dec: the outcome of a card block was played twice.
            self._kept += 1  # not a failure: the content was delivered
            return
        if any({"not_looked_up", "we_have_this"} & set(reasons) for _, reasons in self._blocked):
            return  # "Shall I connect you?" after a "we do not have it" that was held back
        if self._blocked and not self._kept and _OFFERS_THE_TEAM.search(sentence):
            return  # it was to follow the answer, and the answer was held back
        # A Hindi word in a neighbouring script is the right word: move it, don't lose the answer.
        sentence = self.call.lang.reply_text(sentence)
        sentence = self._profile_line_once(self.call.thinking.said_twice(sentence))
        if not sentence.strip():
            return
        problems = self.call.guard.problems(sentence)
        if problems:
            logger.warning(f"Pre-speech check blocked a sentence: {problems}")
            self._blocked.append((sentence, problems))
            return
        self._kept += 1
        state.repeat_asked = state.repeat_asked or asks_to_repeat(sentence)
        self.call.answer_begins()
        self._said += f" {sentence}"
        self.call.guard.note_said(sentence)
        sentence = await self.call.in_call_language(sentence)
        await push_speech_switch(self, self.call)
        self.call.note_agent_text(sentence)
        await self.push_frame(LLMTextFrame(sentence), direction)

    def _profile_line_once(self, sentence: str) -> str:
        """Without the line about their profile, if this caller has heard it. When it is all the
        reply says, they asked about it."""
        m = _PROFILE_LINE.search(sentence)
        if m is None:
            return sentence
        if self._profile_line_said and (self._said.strip() or m.start() > 0):
            before = sentence[: m.start()].rstrip()
            return before + sentence[m.end() :] if before else ""
        self._profile_line_said = True
        return sentence


class SpeechMonitor(FrameProcessor):
    """Watches what the caller actually heard.

    A read-back counts as completed only when its own audio has started and then ended without an
    interruption. Until 26 Dec 2026 any speech of ours counted: with "Don't worry." queued before
    the read-back, that line's end marked the read-back as heard, and a "haan" said over it ran
    the action. After `end_call`, the call ends once the server's goodbye has played (or been cut
    off by the caller). After `transfer_to_human` on the phone, the line moves to a person once
    'connecting you' has played.
    """

    HANG_UP_DELAY = 0.6  # seconds: lets the phone network play the last audio it holds
    RATING_WAIT = 8.0  # seconds the line stays open for a 1 to 5 key after the goodbye
    LAST_WORDS = 1.5  # seconds after a sound for its words to arrive; they may reopen the call
    LAST_WORDS_MAX = 15.0  # a noisy line is not held open for longer than this

    def __init__(self, call: "VoiceCall", **kwargs) -> None:
        super().__init__(**kwargs)
        self.call = call
        self._sentence_at = 0.0  # when text-to-speech began the sentence now playing
        self._spoke = False  # words, not only a "hmm", since the agent last stopped

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        state = self.call.state
        if isinstance(frame, BotStartedSpeakingFrame):
            state.agent_speaking, state.agent_sound_at = True, time.monotonic()
        elif isinstance(frame, TTSStartedFrame):
            self._sentence_at = time.monotonic()
            self._spoke, state.humming = True, False
        elif isinstance(frame, TTSTextFrame):
            if frame.text_type == READBACK and state.readback_phase == "queued":
                state.readback_phase = "speaking"
            elif frame.text_type == GOODBYE and state.closing_phase == "queued":
                state.closing_phase = "speaking"
            elif frame.text_type == HANDOVER and state.transfer_phase == "queued":
                state.transfer_phase = "speaking"
        elif isinstance(frame, BotStoppedSpeakingFrame):
            state.agent_speaking, state.agent_sound_at = False, time.monotonic()
            state.humming = False
            self.call.flush_agent_turn()
            self._sentence_played()
            if self._spoke:
                self._spoke = False
                self.create_task(self.call.after_speaking(), name="said-over-us")
        elif isinstance(frame, TTSStoppedFrame) and state.agent_sound_at > self._sentence_at:
            # The same moment for a voice that sends the text after its audio. A sentence that
            # made no sound also gets here, and it was not heard.
            self._sentence_played()
        elif isinstance(frame, MetricsFrame):
            self.call.usage.add(frame.id, frame.data)
        elif isinstance(frame, InterruptionFrame) and state.readback_phase:
            state.readback_phase = None  # interrupted: the caller did not hear it in full
        await self.push_frame(frame, direction)

    def _sentence_played(self) -> None:
        """Our audio stopped: if it was a marked sentence, its next step follows."""
        state = self.call.state
        if state.readback_phase == "speaking":
            state.readback_phase = None
            state.readback_completed = True
            self.create_task(self.call.after_readback(), name="answer-due")
        if state.closing_phase == "speaking":
            state.closing_phase = "done"
            if state.rating_phase == "queued" and not state.said_bye:
                # the goodbye asked for a rating: wait
                state.rating_phase = "asked"
                self.create_task(self._hang_up(self.RATING_WAIT), name="hang-up-no-rating")
            else:
                self.create_task(self._hang_up(), name="hang-up")
        if state.transfer_phase == "speaking":  # 'connecting you' has played
            state.transfer_phase = "moving"
            self.create_task(self.call.move_line(), name="transfer")

    async def _hang_up(self, wait: float | None = None) -> None:
        state = self.call.state
        closing = state.closings
        await asyncio.sleep(self.HANG_UP_DELAY if wait is None else wait)
        latest = time.monotonic() + self.LAST_WORDS_MAX
        while time.monotonic() < latest and (
            state.caller_speaking or time.monotonic() - state.last_sound_at < self.LAST_WORDS
        ):
            if not state.still_closing(closing):
                return
            await asyncio.sleep(0.1)
        if not state.still_closing(closing):
            return  # the caller had more to say: the call goes on
        if wait is not None and state.rating_phase != "asked":
            return  # a rating came in: its thanks line ends the call
        await self.push_frame(EndWorkerFrame(), FrameDirection.UPSTREAM)


class ReadbackMuteStrategy(BaseUserMuteStrategy):
    """The caller is muted while a read-back plays, so a stray 'haan' cannot confirm a sentence
    they have not heard in full, and while the call is being moved to a person."""

    def __init__(self, call: "VoiceCall", **kwargs) -> None:
        super().__init__(**kwargs)
        self.call = call

    async def process_frame(self, frame: Frame) -> bool:
        await super().process_frame(frame)
        state = self.call.state
        return state.readback_phase is not None or state.transfer_phase is not None


def fallback_sentence(lang: ReplyLanguage) -> str:
    """English for English and the preview languages (they have their own), else Hindi."""
    return FALLBACK_HI if lang in (ReplyLanguage.HINDI, ReplyLanguage.HINGLISH) else FALLBACK_EN


__all__ = [
    "GOODBYE",
    "HANDOVER",
    "READBACK",
    "InputRedaction",
    "KeypadRouter",
    "PreSpeechChecks",
    "ReadbackMuteStrategy",
    "SpeechMonitor",
    "TTSSpeakFrame",
    "fallback_sentence",
]
