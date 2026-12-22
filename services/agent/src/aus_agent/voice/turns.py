"""Barge-in that ignores backchannels.

Pipecat's MinWordsUserTurnStartStrategy stops the agent on any two transcribed words while it
speaks, so a caller saying "haan haan" or "hmm okay" (listening, not interrupting) cut the
agent off mid-sentence. Here, while the agent speaks:

- backchannel words ("haan", "hmm", "ji", "achha", "okay") do not count towards the two words
- one stop word ("nahi", "ruko", "wait", "stop", "hello") interrupts at once
- anything else interrupts at two words, as before

When the agent is quiet, any word starts the caller's turn ("haan" may be an answer).
Review against a competitor, 22 Dec 2026; their word lists are data in the same spirit.
"""

import re

from pipecat.frames.frames import InterimTranscriptionFrame, TranscriptionFrame
from pipecat.turns.user_start import MinWordsUserTurnStartStrategy

BACKCHANNELS = {
    "haan", "haa", "han", "ha", "haanji", "hanji", "hmm", "hm", "hmmm", "mm", "mmm", "uh", "um",
    "huh", "achha", "accha", "acha", "ji", "jee", "ok", "okay", "theek", "thik", "hai",
    "right", "yes", "yeah", "yep", "sure", "alright", "fine", "correct",
    "हाँ", "हां", "हा", "जी", "अच्छा", "ठीक", "है", "हम्म", "हम", "ओके", "सही",
}  # fmt: skip
STOP_WORDS = {
    "nahi", "nahin", "no", "ruko", "rukiye", "ruk", "stop", "wait", "hold", "sorry", "excuse",
    "hello", "suno", "suniye", "sunye", "listen",
    "नहीं", "नही", "रुको", "रुकिए", "रुकिये", "सुनो", "सुनिए", "हेलो", "हैलो",
}  # fmt: skip
_WORD = re.compile(r"[\w'\u0900-\u0dff]+")


def _words(text: str) -> list[str]:
    return [w.strip("'") for w in _WORD.findall(text.lower())]


class BackchannelAwareStartStrategy(MinWordsUserTurnStartStrategy):
    async def _handle_transcription(
        self, frame: TranscriptionFrame | InterimTranscriptionFrame
    ) -> None:
        words = _words(frame.text)
        if not self._bot_speaking:
            trigger = bool(words)
        elif any(w in STOP_WORDS for w in words):
            trigger = True
        else:
            trigger = len([w for w in words if w not in BACKCHANNELS]) >= self._min_words
        if trigger:
            await self.report_user_turn_started()
        else:
            await self.trigger_reset_aggregation()
