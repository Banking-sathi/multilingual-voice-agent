"""Barge-in that ignores backchannels.

Pipecat's MinWordsUserTurnStartStrategy stops the agent on any two transcribed words while it
speaks, so a caller saying "haan haan" or "hmm okay" (listening, not interrupting) cut the
agent off mid-sentence. Here, while the agent speaks:

- backchannel words ("haan", "hmm", "ji", "achha", "okay") do not count towards the two words
- one stop word ("nahi", "ruko", "wait", "stop", "hello") interrupts at once
- anything else interrupts at two words, as before

When the agent is quiet, any word starts the caller's turn ("haan" may be an answer).
Review against a competitor, 22 Dec 2026; their word lists are data in the same spirit.

The other half of this file is the end of a turn: a sentence the caller has not finished is
waited for. Live call, 25 Dec 2026 (AU-20261225-004404): "और मेरे debit card के ऊपर" ... "और जो
e-commerce" ... "Shopping on है कि off है?" was answered three times, piece by piece, and the
last answer was about the wrong switch. Speech-to-text ends a finished sentence with a mark, so
a line without one is a pause for thought (25 of 239 caller lines on our real calls). Now and
then it puts a full stop after a piece too, so a last word that cannot end a sentence ("मेरे",
"the") counts as well.
"""

import asyncio
import re
from collections.abc import Callable

from pipecat.frames.frames import (
    Frame,
    InterimTranscriptionFrame,
    ProposedUserStartedSpeakingFrame,
    TranscriptionFrame,
    UserStartedSpeakingFrame,
    VADUserStartedSpeakingFrame,
)
from pipecat.turns.user_start import MinWordsUserTurnStartStrategy
from pipecat.turns.user_stop import ExternalUserTurnStopStrategy, SpeechTimeoutUserTurnStopStrategy

BACKCHANNELS = {
    "haan", "haa", "han", "ha", "haanji", "hanji", "hmm", "hm", "hmmm", "mm", "mmm", "uh", "um",
    "huh", "achha", "accha", "acha", "ji", "jee", "ok", "okay", "theek", "thik", "hai",
    "right", "yes", "yeah", "yep", "sure", "alright", "fine", "correct",
    "हाँ", "हां", "हा", "जी", "अच्छा", "ठीक", "है", "हम्म", "हम", "ओके", "सही",
    # Marathi, Punjabi, Gujarati, Bengali, Tamil, Telugu, Kannada
    "हो", "बरं", "आहे", "ਹਾਂ", "ਜੀ", "ਅੱਛਾ", "ਠੀਕ", "ਹੈ", "હા", "બરાબર", "ઠીક", "છે", "હમ્મ",
    "হ্যাঁ", "হুম", "আচ্ছা", "ঠিক", "আছে", "ஆம்", "ஆமாம்", "ஆமா", "சரி", "ம்", "ஓகே",
    "అవును", "సరే", "ఊ", "ఓకే", "ಹೌದು", "ಸರಿ", "ಹೂಂ", "ಓಕೆ",
}  # fmt: skip
STOP_WORDS = {
    "nahi", "nahin", "no", "ruko", "rukiye", "ruk", "stop", "wait", "hold", "sorry", "excuse",
    "hello", "suno", "suniye", "sunye", "listen",
    "नहीं", "नही", "रुको", "रुकिए", "रुकिये", "सुनो", "सुनिए", "हेलो", "हैलो",
    "नाही", "नको", "थांबा", "ऐका", "ਨਹੀਂ", "ਰੁਕੋ", "ਸੁਣੋ", "ਹੈਲੋ", "ના", "થોભો", "સાંભળો", "હેલો",
    "না", "থামুন", "শুনুন", "হ্যালো", "இல்லை", "வேண்டாம்", "நிறுத்துங்க", "கேளுங்க", "ஹலோ",
    "వద్దు", "కాదు", "ఆగండి", "వినండి", "హలో", "ಬೇಡ", "ನಿಲ್ಲಿ", "ಕೇಳಿ", "ಹಲೋ",
}  # fmt: skip
_WORD = re.compile(r"[\w'\u0900-\u0963\u0966-\u0dff]+")


def words_of(text: str) -> list[str]:
    return [w.strip("'") for w in _WORD.findall(text.lower())]


class BackchannelAwareStartStrategy(MinWordsUserTurnStartStrategy):
    """`answer_due` tells whether a yes or no is awaited: then every word counts, also over our
    own "please say yes or no" (simulated call, 25 Dec 2026: a "जी yes sir" was dropped there)."""

    def __init__(self, *, answer_due: Callable[[], bool] = lambda: False, **kwargs) -> None:
        super().__init__(**kwargs)
        self._answer_due = answer_due

    async def _handle_transcription(
        self, frame: TranscriptionFrame | InterimTranscriptionFrame
    ) -> None:
        words = words_of(frame.text)
        if not self._bot_speaking or self._answer_due():
            trigger = bool(words)
        elif any(w in STOP_WORDS for w in words):
            trigger = True
        else:
            trigger = len([w for w in words if w not in BACKCHANNELS]) >= self._min_words
        if trigger:
            await self.report_user_turn_started()
        else:
            await self.trigger_reset_aggregation()


# Seconds an unfinished sentence is given to go on, after the turn would have ended.
HOLD_SECONDS = 1.5
# After "uh": the caller is looking for the word. Live call, 26 Dec 2026: "अ जे मुझे अ." was taken
# as finished, and the caller was asked to repeat it 2.8 s before going on.
HESITATION_SECONDS = 3.0
_HESITATIONS = {"uh", "um", "umm", "uhh", "er", "erm", "अ", "अह", "अं", "उम", "अम"}
_FINISHED = re.compile(r"[.?!।॥…]['\")\]\s]*$")
# One of these alone is the start of something, not an answer.
_CONNECTIVES = {
    "और",
    "तो",
    "या",
    "लेकिन",
    "मगर",
    "कि",
    "aur",
    "toh",
    "lekin",
    "and",
    "but",
    "so",
    "or",
}
# Words no sentence ends with, whatever mark follows. Not "में", "पर", "से", "on", "to": "हिंदी
# में।" and "turn it on." are whole requests.
_DANGLING = _CONNECTIVES | {
    "का", "की", "के", "को", "ने", "जो", "ऊपर", "मेरा", "मेरी", "मेरे", "अपना", "अपनी", "अपने",
    "ka", "ki", "ke", "ko", "ne", "jo", "upar", "mera", "meri", "mere", "apna", "apni", "apne",
    "the", "my", "a", "an", "of", "for", "with",
}  # fmt: skip
# "और जो e-commerce.": a "which ..." that has not said what about it.
_WHICH = re.compile(r"^\W*(?:और|aur|and)\s+(?:वो\s+|woh\s+)?(?:जो|jo)\s", re.I)


def hesitates(text: str) -> bool:
    """The line stops on an "uh": the rest is still to come."""
    words = words_of(text)
    return bool(words) and words[-1] in _HESITATIONS


def unfinished(text: str) -> bool:
    """The caller stopped in the middle of a sentence, and said more than "hello"."""
    words = words_of(text)
    if not words or "?" in text[-3:]:
        return False
    if hesitates(text) or words[-1] in _DANGLING or (_WHICH.match(text) and len(words) <= 5):
        return True
    if _FINISHED.search(text):
        return False
    return len(words) >= 3 and any(w not in BACKCHANNELS | STOP_WORDS for w in words)


class _WaitForTheRest:
    """Mixed into a stop strategy: when it decides the turn is over but the sentence is not,
    the decision waits HOLD_SECONDS, or longer after an "uh". More speech or more words cancel
    it; the strategy then decides again on the whole turn."""

    _hold_task: asyncio.Task | None = None

    async def process_frame(self, frame: Frame) -> None:
        if isinstance(
            frame,
            ProposedUserStartedSpeakingFrame
            | UserStartedSpeakingFrame
            | VADUserStartedSpeakingFrame
            | InterimTranscriptionFrame
            | TranscriptionFrame,
        ):
            await self._cancel_hold()
        await super().process_frame(frame)

    async def report_user_turn_stopped(self, **kwargs) -> None:
        await self._cancel_hold()
        if unfinished(self._text):
            self._hold_task = self.create_task(self._report_later(kwargs), "unfinished-sentence")
        else:
            await super().report_user_turn_stopped(**kwargs)

    async def _report_later(self, kwargs: dict) -> None:
        await asyncio.sleep(HESITATION_SECONDS if hesitates(self._text) else HOLD_SECONDS)
        self._hold_task = None  # ending the turn cancels a waiting hold, and this is not one
        await super().report_user_turn_stopped(**kwargs)

    async def _cancel_hold(self) -> None:
        if self._hold_task:
            task, self._hold_task = self._hold_task, None
            await self.cancel_task(task)

    @property
    def decision_scheduled(self) -> bool:
        return self._hold_task is not None

    async def handle_user_turn_started(self) -> None:
        await self._cancel_hold()
        await super().handle_user_turn_started()

    async def handle_user_turn_stopped(self) -> None:
        await self._cancel_hold()
        await super().handle_user_turn_stopped()

    async def cleanup(self) -> None:
        await self._cancel_hold()
        await super().cleanup()


class PatientExternalStopStrategy(_WaitForTheRest, ExternalUserTurnStopStrategy):
    """Speech-to-text says the caller stopped."""


class PatientTimeoutStopStrategy(_WaitForTheRest, SpeechTimeoutUserTurnStopStrategy):
    """Our own voice detection says so (the fallback)."""
