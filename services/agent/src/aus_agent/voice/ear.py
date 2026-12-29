"""Hears which language the caller is speaking (decision 136).

Speech-to-text listens in one language at a time, and set to Hindi it writes spoken Tamil as Hindi
words. So until 26 Dec 2026 a caller had to ask for Tamil by name, in Hindi or English. Here the
sound itself is checked as well, by Sarvam's one-shot speech-to-text with no language given: it
says which language it heard, how sure it is, and what was said.

It must cost a Hindi or English caller no time:
- the first check runs while they are still talking (after PROBE_AFTER seconds of speech), so its
  answer is there before the transcript is;
- only a short first line is waited for, and for a moment only;
- a second, full pass runs only when a check heard another language. Its transcript then replaces
  the one written by the wrong model.

Nothing is checked while keys are awaited, during a read-back or before its answer, or once the
call is closing. A failed or late check changes nothing. No audio is kept and no text is logged.

Measured 26 Dec 2026 on synthetic voices at 8 kHz: none of 75 English, Hindi and Hinglish lines
was taken for another language, 35 of them in regional accents; 52 of 56 lines in the preview
languages were named (three Punjabi lines were taken for Hindi, one Tamil line for Malayalam with
a low score). Real callers have not been measured.
"""

import asyncio
import io
import wave
from collections.abc import Coroutine
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import httpx
from loguru import logger
from pipecat.frames.frames import (
    CancelFrame,
    EndFrame,
    Frame,
    InputAudioRawFrame,
    ProposedUserStartedSpeakingFrame,
    ProposedUserStoppedSpeakingFrame,
    StartFrame,
    TranscriptionFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from aus_agent.language import (
    NOT_OFFERED,
    SURE,
    ReplyLanguage,
    heard_language,
    is_preview,
    speech_code,
)
from aus_agent.speech_keys import SpeechKeys, post_with, speech_keys

if TYPE_CHECKING:
    from aus_agent.voice.call import VoiceCall

SARVAM_STT_URL = "https://api.sarvam.ai/speech-to-text"
BYTES = 2  # per sample
BEFORE = 0.5  # seconds kept from before speech was noticed: its first sounds
PROBE_AFTER = 1.6  # seconds of speech before the first check, and what the next ones look at
PROBE_EVERY = 2.0
PROBES = 4  # checks of one utterance, at most
LONGEST = 28.0  # seconds; the service takes 30
# How long a finished transcript is held for a check that is still out. The first two lines decide
# the language of most calls; after that a late answer is dropped, and the next line shows it.
WAIT_FIRST, WAIT_LATER = 0.7, 0.15
FIRST_LINES = 2
WAIT_WORDS = 1.6  # for the full pass, once another language has been heard
HEARD, UNOFFERED = "heard", "unoffered"  # marks on the transcript frame


@dataclass(frozen=True)
class Heard:
    code: str  # "ta-IN"
    probability: float
    text: str


class SpeechCheck:
    """One-shot speech-to-text that also names the language."""

    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.AsyncClient | None = None,
        keys: SpeechKeys | None = None,
    ) -> None:
        self.model, self._keys = model, keys or SpeechKeys(api_key)
        self._client = client or httpx.AsyncClient(
            timeout=2.0, limits=httpx.Limits(keepalive_expiry=120)
        )

    async def connect(self) -> None:
        """Open the connection before the first line needs it."""
        try:
            await self._client.get("https://api.sarvam.ai/")
        except httpx.HTTPError as exc:
            logger.info(f"language check: not connected yet ({type(exc).__name__})")

    async def hear(self, audio: bytes, sample_rate: int) -> Heard | None:
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as sound:
            sound.setnchannels(1)
            sound.setsampwidth(BYTES)
            sound.setframerate(sample_rate)
            sound.writeframes(audio)
        try:
            resp = await post_with(
                self._keys,
                lambda key: self._client.post(
                    SARVAM_STT_URL,
                    headers={"api-subscription-key": key},
                    files={"file": ("line.wav", buffer.getvalue(), "audio/wav")},
                    data={"model": self.model, "mode": "codemix", "language_code": "unknown"},
                ),
            )
            resp.raise_for_status()
            body = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning(f"language check failed ({type(exc).__name__})")
            return None
        code, probability = body.get("language_code"), body.get("language_probability")
        if not code or probability is None:
            return None
        return Heard(code, float(probability), (body.get("transcript") or "").strip())

    async def close(self) -> None:
        await self._client.aclose()


@dataclass
class _Utterance:
    listening_in: str  # the language speech-to-text was set to when it began
    audio: bytearray
    probes: list[asyncio.Task] = field(default_factory=list)
    whole: asyncio.Task | None = None  # a pass over all of it


class LanguageEar(FrameProcessor):
    """Sits right after speech-to-text and lets everything through unchanged, but for a transcript
    in the wrong language: that one leaves with the right words and a mark for the call."""

    def __init__(self, call: "VoiceCall", check: SpeechCheck | None = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.call = call
        key = call.settings.sarvam_api_key.get_secret_value()
        self._check = check
        if check is None and key and call.settings.language_detection:
            keys = speech_keys(call.settings)
            self._check = SpeechCheck(key, call.settings.sarvam_stt_model, keys=keys)
        self._recent = bytearray()
        self._speaking: _Utterance | None = None
        self._spoken: _Utterance | None = None  # ended; its transcript is on the way
        self._lines = 0  # transcripts seen
        self._releasing: asyncio.Task | None = None  # keeps held transcripts in order

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if self._check is None:
            await self.push_frame(frame, direction)
            return
        if isinstance(frame, StartFrame):
            self._run(self._check.connect(), "language-connect")
        elif isinstance(frame, InputAudioRawFrame):
            self._listen(frame.audio)
        elif isinstance(frame, ProposedUserStartedSpeakingFrame):
            self._begin()
        elif isinstance(frame, ProposedUserStoppedSpeakingFrame):
            self._end()
        elif isinstance(frame, TranscriptionFrame):
            spoken, self._spoken = self._spoken or self._speaking, None
            # In a task: an interruption cancels what a processor is waiting on, and the caller's
            # words must not be lost with it.
            before = self._releasing
            self._releasing = self._run(self._release(frame, direction, spoken, before), "heard")
            return
        elif isinstance(frame, EndFrame | CancelFrame):
            await self._check.close()
        await self.push_frame(frame, direction)

    def _run(self, work: Coroutine[Any, Any, Any], name: str) -> asyncio.Task:
        return self.create_task(work, name)

    def _seconds(self, seconds: float) -> int:
        return int(seconds * self.call.sample_rate) * BYTES

    # --- the sound ---------------------------------------------------------------------
    def _wanted(self) -> bool:
        s = self.call.state
        answer_due = s.readback_completed and s.readback_text
        busy = s.ended or s.awaiting_keypad or s.readback_phase or s.transfer_phase or answer_due
        return not busy

    def _begin(self) -> None:
        self._speaking = None
        if self._wanted():
            language = speech_code(self.call.lang.current)
            self._speaking = _Utterance(language, bytearray(self._recent))
        self._recent.clear()

    def _listen(self, audio: bytes) -> None:
        if (u := self._speaking) is None:
            self._recent += audio
            del self._recent[: -self._seconds(BEFORE)]
            return
        if len(u.audio) < self._seconds(LONGEST):
            u.audio += audio
        due = BEFORE + PROBE_AFTER + PROBE_EVERY * len(u.probes)
        if len(u.probes) < PROBES and len(u.audio) >= self._seconds(due):
            self._probe(u, bytes(u.audio[-self._seconds(BEFORE + PROBE_AFTER) :]))

    def _end(self) -> None:
        u, self._speaking = self._speaking, None
        self._spoken = u
        if u is None:
            return
        if not u.probes:  # short: one check of all of it
            u.whole = self._probe(u, bytes(u.audio))
        elif self._another_language(u):
            self._hear_all(u)

    def _probe(self, u: _Utterance, audio: bytes) -> asyncio.Task:
        task = self._run(self._hear(audio), "language-check")
        u.probes.append(task)
        return task

    def _hear_all(self, u: _Utterance) -> asyncio.Task:
        if u.whole is None:
            u.whole = self._run(self._hear(bytes(u.audio)), "language-words")
        return u.whole

    async def _hear(self, audio: bytes) -> Heard | None:
        self.call.usage.language_check_seconds += len(audio) / BYTES / self.call.sample_rate
        return await self._check.hear(audio, self.call.sample_rate)

    # --- the transcript ----------------------------------------------------------------
    def _another_language(self, u: _Utterance) -> bool:
        """Did a check that is back hear something else than the call is in?"""
        now = self.call.lang.current
        core = ("en-IN", "hi-IN")
        for task in u.probes:
            heard = task.result() if task.done() and not task.cancelled() else None
            if heard is None or heard.probability < SURE:
                continue
            if heard.code != now.value and (is_preview(now) or heard.code not in core):
                return True
        return False

    async def _release(
        self,
        frame: TranscriptionFrame,
        direction: FrameDirection,
        spoken: _Utterance | None,
        before: asyncio.Task | None,
    ) -> None:
        if before is not None:
            await asyncio.wait([before])
        self._lines += 1
        try:
            if spoken is not None:
                await self._settle(frame, spoken)
        except Exception as exc:  # the caller's words go on, whatever went wrong here
            logger.warning(f"language check: {type(exc).__name__}")
        await self.push_frame(frame, direction)

    async def _settle(self, frame: TranscriptionFrame, u: _Utterance) -> None:
        now = self.call.lang.current
        words = len(frame.text.split())
        # The call moved while they were speaking: the wrong model wrote this line.
        misheard = u.listening_in != speech_code(now)
        if not misheard:
            if words < 2 or (is_preview(now) and words < 3):
                return  # "yes", "okay, thanks": says nothing about the language
            last = u.probes[-1] if u.probes else None
            if last is not None and not last.done():
                first = self._lines <= FIRST_LINES
                await asyncio.wait([last], timeout=WAIT_FIRST if first else WAIT_LATER)
            if not self._another_language(u):
                return
        whole = self._hear_all(u)
        await asyncio.wait([whole], timeout=WAIT_WORDS)
        heard: Heard | None = whole.result() if whole.done() and not whole.cancelled() else None
        if heard is None or not heard.text:
            return
        language = heard_language(heard.code, heard.probability, heard.text, now)
        if language is not None:
            frame.metadata[HEARD] = language
            frame.text = heard.text
            logger.info(f"Call {self.call.call_id}: heard {heard.code} ({heard.probability:.2f})")
        elif misheard and heard.code == now.value:
            frame.text = heard.text
        elif self._not_offered(heard, now):
            frame.metadata[UNOFFERED] = NOT_OFFERED[heard.code]
            frame.text = heard.text

    def _not_offered(self, heard: Heard, now: ReplyLanguage) -> bool:
        sure = heard.probability >= SURE and len(heard.text.split()) >= 3
        return sure and heard.code in NOT_OFFERED and not is_preview(now)
