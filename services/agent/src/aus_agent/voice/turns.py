"""Barge-in that ignores backchannels.

Pipecat's MinWordsUserTurnStartStrategy stops the agent on any two transcribed words while it
speaks, so a caller saying "haan haan" or "hmm okay" (listening, not interrupting) cut the
agent off mid-sentence. Here, while the agent speaks:

- backchannel words ("haan", "hmm", "ji", "achha", "okay") do not count towards the two words
- one stop word ("nahi", "ruko", "wait", "stop", "hello") interrupts at once
- anything else interrupts at two words, as before

When the agent is quiet, any word starts the caller's turn ("haan" may be an answer).
Review against a competitor, 22 Dec 2026; their word lists are data in the same spirit.

Words that do not interrupt are kept, not lost (review of the real calls, 29 Dec 2026). A "haan"
said over the last words of "would you like to know the late payment fee?" was dropped, and the
caller sat in silence for 15 seconds. So was a single "balance" said over the greeting. They are
handed to the call (`ignored`), which answers them once the agent has stopped.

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
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    Frame,
    InterimTranscriptionFrame,
    ProposedUserStartedSpeakingFrame,
    TranscriptionFrame,
    UserStartedSpeakingFrame,
    VADUserStartedSpeakingFrame,
)
from pipecat.turns.user_start import MinWordsUserTurnStartStrategy, VADUserTurnStartStrategy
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
# The backchannels that say yes: an answer when they come at the end of our question.
ASSENT = {
    "haan", "haa", "han", "ha", "haanji", "hanji", "ji", "jee", "ok", "okay", "theek", "thik",
    "yes", "yeah", "yep", "sure", "हाँ", "हां", "हा", "जी", "ठीक", "ओके", "हो", "ਹਾਂ", "ਜੀ", "ਠੀਕ",
    "હા", "ઠીક", "হ্যাঁ", "ঠিক", "ஆம்", "ஆமாம்", "ஆமா", "சரி", "ஓகே", "అవును", "సరే", "ఓకే",
    "ಹೌದು", "ಸರಿ", "ಓಕೆ",
}  # fmt: skip
_WORD = re.compile(r"[\w'\u0900-\u0963\u0966-\u0dff]+")
LETTERS_A_SECOND = 14.0  # how fast our voice speaks, measured on the live line


def question_seconds(text: str) -> float:
    """How long the last question in a text, and what follows it, takes to say."""
    if "?" not in text:
        return 0.0
    before = text[: text.rindex("?")]
    begins = max(before.rfind(mark) for mark in ".।?!")
    return (len(text) - begins - 1) / LETTERS_A_SECOND


def words_of(text: str) -> list[str]:
    return [w.strip("'") for w in _WORD.findall(text.lower())]


def only_listening(text: str) -> bool:
    """ "Haan haan, theek hai": words, and all of them backchannels."""
    words = words_of(text)
    return bool(words) and all(w in BACKCHANNELS for w in words)


class BackchannelAwareStartStrategy(MinWordsUserTurnStartStrategy):
    """`answer_due` tells whether a yes or no is awaited: then every word counts, also over our
    own "please say yes or no" (simulated call, 25 Dec 2026: a "जी yes sir" was dropped there).
    `humming` tells whether all that is playing is our own "hmm": nobody is interrupted by one
    more word then, and it belongs to the question. `ignored` gets the words that did not count."""

    def __init__(
        self,
        *,
        answer_due: Callable[[], bool] = lambda: False,
        humming: Callable[[], bool] = lambda: False,
        ignored: Callable[[str], None] = lambda text: None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._answer_due, self._humming, self._ignored = answer_due, humming, ignored

    async def _handle_transcription(
        self, frame: TranscriptionFrame | InterimTranscriptionFrame
    ) -> None:
        words = words_of(frame.text)
        if not self._bot_speaking or self._answer_due() or self._humming():
            trigger = bool(words)
        elif any(w in STOP_WORDS for w in words):
            trigger = True
        else:
            trigger = len([w for w in words if w not in BACKCHANNELS]) >= self._min_words
        if trigger:
            await self.report_user_turn_started()
        else:
            if words and isinstance(frame, TranscriptionFrame):
                self._ignored(frame.text)
            await self.trigger_reset_aggregation()


class ListeningAwareVADStartStrategy(VADUserTurnStartStrategy):
    """Our own voice detection: about a second of the caller's voice stops the agent. A person
    listening also says "haan haan, theek hai", and that takes a second too, so it cut the answer
    off in the middle. When the words heard so far are only that, it does not count; real words
    after them still interrupt (above)."""

    def __init__(self, *, answer_due: Callable[[], bool] = lambda: False, **kwargs) -> None:
        super().__init__(**kwargs)
        self._answer_due = answer_due
        self._agent_speaking, self._heard = False, ""

    async def process_frame(self, frame: Frame) -> None:
        if isinstance(frame, BotStartedSpeakingFrame | BotStoppedSpeakingFrame):
            self._agent_speaking = isinstance(frame, BotStartedSpeakingFrame)
        elif isinstance(frame, ProposedUserStartedSpeakingFrame | TranscriptionFrame):
            self._heard = ""  # a new utterance, or the end of one
        elif isinstance(frame, InterimTranscriptionFrame):
            self._heard = frame.text
        elif (
            isinstance(frame, VADUserStartedSpeakingFrame)
            and self._agent_speaking
            and only_listening(self._heard)
            and not self._answer_due()
        ):
            return
        await super().process_frame(frame)


# Seconds an unfinished sentence is given to go on, after the turn would have ended.
HOLD_SECONDS = 1.5
# After "uh": the caller is looking for the word. Live call, 26 Dec 2026: "अ जे मुझे अ." was taken
# as finished, and the caller was asked to repeat it 2.8 s before going on.
HESITATION_SECONDS = 3.0
_HESITATIONS = {
    "uh", "um", "umm", "uhh", "er", "erm", "अ", "अह", "अं", "उम", "अम",
    "ਉਮ", "ਅੰ", "ம்ம்", "அது", "ఉమ్", "అం", "উম", "ইয়ে", "ઉમ", "અં", "ಉಮ್", "ಅಂ",
}  # fmt: skip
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
    # "And", "but", "my" in Marathi, Punjabi, Tamil, Telugu, Bengali, Gujarati, Kannada. "माझं" is
    # left out: a Marathi sentence may end on it.
    "आणि", "पण", "किंवा", "माझ्या", "ਅਤੇ", "ਪਰ", "ਜਾਂ", "ਮੇਰੇ", "மற்றும்", "ஆனால்", "ஆனா", "அல்லது",
    "என்", "என்னோட", "என்னுடைய", "మరియు", "కానీ", "లేదా", "నా", "কিন্তু", "এবং", "অথবা", "আমার",
    "અને", "પણ", "અથવા", "મારા", "ಮತ್ತು", "ಆದರೆ", "ಅಥವಾ", "ನನ್ನ",
}  # fmt: skip
# "और जो e-commerce.": a "which ..." that has not said what about it.
_WHICH = re.compile(r"^\W*(?:और|aur|and)\s+(?:वो\s+|woh\s+)?(?:जो|jo)\s", re.I)


# "Actually मुझे." and "अच्छा आप": who it is about, and nothing yet about what. Speech-to-text
# put a full stop there (AU-20261227-009311), so the caller was told "जी, बताइए" in mid-sentence.
# With a verb it is whole: "balance बता दो मुझे", "कौन हैं आप".
_WHO = {"मुझे", "मुझको", "मैं", "हमें", "हमको", "हम", "आप", "mujhe", "mujhko", "main", "hume", "humein",
        "aap", "i", "we"}  # fmt: skip
_VERB = re.compile(
    r"\b(?:h[aeo]i?n?|h[uo]n|bata\w*|do|dij\w*|dein|chahiye|kar\w*|mil\w*|am|is|are|can|do|did"
    r"|will|should|have|who|what|how|why|when|where)\b"
    r"|है|हैं|हूँ|हूं|हो|था|थी|थे|बता|दो|दीजि|चाहि|कर|मिल|कौन|क्या|कैसे|कैसी|क्यों|कब|कहाँ|कहां",
    re.I,
)
# "क्या बाद में हम लोग A U?": a product name begun and not said. "What is AU?" is a question, and
# "a savings account with AU" is whole.
_BEGINS_A_NAME = re.compile(
    r"(?<!\bwith )(?<!\bin )(?<!\bof )(?<!\bat )(?<!\bfrom )(?<!\babout )(?<!\bis )(?<!\bby )"
    r"\bA\s?U\s*[?.।]?\s*$",
    re.I,
)


def _no_verb_yet(words: list[str]) -> bool:
    return 2 <= len(words) <= 5 and words[-1] in _WHO and not _VERB.search(" ".join(words))


def hesitates(text: str) -> bool:
    """The line stops on an "uh": the rest is still to come."""
    words = words_of(text)
    return bool(words) and words[-1] in _HESITATIONS


def breaks_off(text: str) -> bool:
    """The words themselves show that more was coming, whatever mark follows them."""
    words = words_of(text)
    if len(words) >= 6 and _BEGINS_A_NAME.search(text):
        return True
    if not words or "?" in text[-3:]:
        return False
    which = _WHICH.match(text) and len(words) <= 5
    return bool(hesitates(text) or _no_verb_yet(words) or words[-1] in _DANGLING or which)


def unfinished(text: str) -> bool:
    """The caller stopped in the middle of a sentence, and said more than "hello"."""
    if breaks_off(text):
        return True
    words = words_of(text)
    if not words or "?" in text[-3:] or _FINISHED.search(text):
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
