"""The small sounds a person makes while working out an answer: "hmm", "अच्छा", "एक second".

An answer starts two to three seconds after the caller stops. Until 26 Dec 2026 that was silence,
and it sounded like a machine (the owner's words). Now, on about two turns in three, code plays
one short sound as soon as the caller's turn is over, while the LLM works. The answer never waits
for it.

The sounds are recordings of the agent's own voice, kept in `sounds/<voice>/` and made with
`scripts/thinking_sounds.py`. They cost nothing, do not wait for the voice service, and work even
when it is slow. To drop a sound, delete its file. Only the line hears them: read-backs, the
goodbye, the silence timer, the measured reply time and the LLM's context do not see them.

A wrong sound is worse than silence, so the caller's words decide what may be said:

- a question that could be answered yes or no never gets "हाँ", "जी" or "okay"
- a card request gets only "one second": "okay" could be taken for "done"
- a worried caller gets "जी", never "hmm"
- hello, thanks, bye, "wait", "say that again" or asking for a person gets nothing, and neither
  does a sentence the caller has not finished: the answer to it is only "yes, go on"
"""

import random
import re
import time
import wave
from dataclasses import dataclass
from enum import Enum, auto
from functools import lru_cache
from pathlib import Path

from aus_agent.language import (
    ReplyLanguage,
    asks_to_wait,
    content_words,
    requested,
    says_goodbye,
)
from aus_agent.pace import pace_request
from aus_agent.voice.turns import BACKCHANNELS, breaks_off, words_of

FOLDER = Path(__file__).parent / "sounds"
RATE = 8000  # 16-bit mono
SKIP = 0.5  # chance of silence on the turn after a sound; never silent two turns in a row
ECHO_SECONDS = 1.5  # our sound may come back from a loudspeaker, as words, this long after it


class Said(Enum):
    """What the caller's words leave room for."""

    NOTHING = auto()  # answer at once
    WORRY = auto()  # a lost card, money gone
    ACTION = auto()  # block, switch off
    YES = auto()  # "yes, please" to something we offered
    UNSURE = auto()  # a yes-or-no question, or we cannot tell
    OPEN = auto()  # "how much", "tell me about": no answer to it is a yes or a no


@dataclass(frozen=True)
class Sound:
    name: str
    text: str
    audio: bytes

    @property
    def seconds(self) -> float:
        return len(self.audio) / 2 / RATE


_EN = {ReplyLanguage.ENGLISH}
_HI = {ReplyLanguage.HINDI, ReplyLanguage.HINGLISH}
_ANY = set(ReplyLanguage)
# name: (the console's transcript shows, languages, what it may follow, how often)
SOUNDS: dict[str, tuple[str, set[ReplyLanguage], set[Said], int]] = {
    "hmm": ("Hmm…", _ANY, {Said.UNSURE, Said.OPEN}, 3),
    "achha": ("अच्छा…", _HI, {Said.UNSURE, Said.OPEN}, 2),
    "okay": ("Okay…", _HI | _EN, {Said.YES, Said.OPEN}, 2),
    "haan": ("हाँ…", _HI, {Said.OPEN}, 1),
    "ji": ("जी…", _HI, {Said.WORRY, Said.YES, Said.OPEN}, 1),
    "let-me-see": ("Let me see…", _EN, {Said.UNSURE, Said.OPEN}, 2),
    "ek-second": ("एक second…", _HI, {Said.ACTION, Said.YES, Said.UNSURE, Said.OPEN}, 1),
    "one-second": ("One second…", _EN, {Said.ACTION, Said.YES, Said.UNSURE, Said.OPEN}, 1),
}
WAITS = {"ek-second", "one-second"}  # "one moment" too often was the complaint of 25 Dec 2026
WAITS_APART = 3  # sounds

# Thanks, are you there, say it again, who are you, get me a person: a hum is out of place.
_AT_ONCE = re.compile(
    r"\b(?:bye|thank\w*|shukriya|dhanyavaa?d|hear me|are you there|you there|repeat|pardon|louder"
    r"|(?:say|tell me) (?:it |that )?again"
    r"|who are you|your name|how are you|robot|bot|ai|machine|human|real person|agent|manager"
    r"|representative|officer|someone|connect|transfer|colleague|insaan|insan|phir se|dobara"
    r"|dubara|awaa?z|sun rah[ei]|kaise h[oa]|kaun bol|aap kaun|kisi se baat)\b"
    r"|धन्यवाद|शुक्रिया|सुन (?:रह|पा)|सुनाई|आवाज़|आवाज|फिर से|दोबारा|दुबारा|वापस बोल|ज़ोर से"
    r"|आपका नाम|कौन (?:बोल|हैं आप)|आप कौन|कैसे हो|कैसी हो|कैसे हैं आप|कैसी हैं आप"
    r"|रोबोट|मशीन|इंसान|इन्सान|मैनेजर|अधिकारी"
    r"|किसी से बात|से बात कर(?:नी|ना|वा)|connect कर|transfer कर",
    re.I,
)
_WORRY = re.compile(
    r"\b(?:lost|lose|losing|stolen|stole|steal|theft|fraud\w*|scam\w*|cheat\w*|hack\w*|unauthori\w+"
    r"|not me|wrong\w*|deducted|debited|missing|complain\w*|problem|issue|urgent|emergency"
    r"|hospital|accident|died|death|passed away|worried|did(?:n't| not) (?:make|do)|useless|worst"
    r"|kho (?:gaya|gayi|diya)|chori|gum (?:ho|gaya)|galat|dhokha|shikayat|pareshan|maine nahi"
    r"|kat ga(?:ya|ye|yi)|nikal ga(?:ya|ye|yi)|bekar|bakwas)\b"
    r"|खो (?:गया|गई|गयी|दिया)|चोरी|गुम|फ्रॉड|धोखा|ठग|ग़लत|गलत|कट गए|कट गया|कट गये|निकल गए|निकल गया"
    r"|शिकायत|समस्या|दिक्कत|परेशान|मृत्यु|देहांत|अस्पताल|मैंने नहीं|बेकार|बकवास|घटिया"
    r"|हरवल|चोरीला|ਗੁਆਚ|ਗੁੰਮ|ਖੋ ਗ|ਚੋਰੀ|ખોવા|ચોરી|হারি|চুরি"
    r"|தொலை|திருட|పోయింది|పోగొట్ట|దొంగ|ಕಳೆದ|ಕಳವ",
    re.I,
)
_ACTION = re.compile(
    r"\b(?:un)?block\w*\b|\bfr[eo]e?z\w*\b|\bhotlist\w*\b|\b(?:de)?activat\w*\b|\b(?:dis|en)abl\w*\b"
    r"|\b(?:switch|turn)(?:ed|ing)?\b|\bo(?:n|ff) kar\w*\b|\bband kar\w*\b|\bcha+lu\b|\bcancel\w*\b"
    r"|\bclose\b|\breplace\w*\b|\b(?:increase|change|set|reduce)\b|\btransfer\b|\bsend\b"
    r"|ब्लॉक|ब्लाक|बंद|बन्द|चालू|रोक|बदल|बढ़ा|घटा|\b(?:on|off) कर",
    re.I,
)
_HELLO = frozenset({"hello", "hi", "hey", "हेलो", "हैलो", "नमस्ते", "namaste"})
_YES = frozenset({"yes", "yeah", "yep", "yup", "sure", "haan", "han", "haa", "हाँ", "हां", "हा"})
_NO = frozenset({"no", "nope", "nahi", "nahin", "mat", "नहीं", "नही", "ना", "मत", "don't", "dont"})
# Asks for a thing, a number, a place, a reason or an account of something.
_OPEN = re.compile(
    r"\b(?:what|which|when|where|why|how|tell me|know about|details?|information|explain"
    r"|kitn[aei]|kaun ?s[aei]|kab|kahan|kaise|kyon?|batao|bata\w*|jaankari|jankari|jaan?na)\b"
    r"|कितन|कौन ?स|कब|कहाँ|कहां|कैसे|क्यों|बताइ|बताओ|बता द|बताएं|बताएँ|जानकारी|जानना|के बारे में",
    re.I,
)
# A question whose answer could be a yes or a no, whatever else is in it.
_YES_NO = re.compile(
    r"^\W*(?:(?:and|so|but|okay|ok|hello|hi|please)\W+)*(?:is|are|was|were|am|do|does|did|can"
    r"|could|will|would|should|has|have|had|may|any)\b"
    r"|\b(?:kya|is there|are there|right\?|correct\?)|क्या|\d|\bna\?|है ना|हैं ना",
    re.I,
)


def reads_as(said: str) -> Said:
    """What kind of line the caller's turn was. In doubt: UNSURE, which allows the least that
    can be misheard."""
    if (
        "[" in said  # something was hidden: they are reading out a number or a secret
        or _AT_ONCE.search(said)
        or asks_to_wait(said)
        or says_goodbye(said)
        or pace_request(said)
        or requested(said)
        or breaks_off(said)
    ):
        return Said.NOTHING
    words = words_of(said)
    if not words or words[0] in _NO:
        return Said.NOTHING
    if _WORRY.search(said):
        return Said.WORRY
    if _ACTION.search(said):
        return Said.ACTION
    if _YES & set(words[:2]) and len(words) <= 4 and not _HELLO & set(words):
        return Said.YES
    if len(content_words(said)) < 2:  # "hello", "okay", "what?"
        return Said.NOTHING
    if _OPEN.search(said) and not _YES_NO.search(said):
        return Said.OPEN
    return Said.UNSURE


@lru_cache
def recordings(voice: str) -> dict[str, tuple[bytes, ...]]:
    """Every take of every sound in this voice: `hmm-1.wav` and `hmm-2.wav` are two of "hmm"."""
    found: dict[str, list[bytes]] = {}
    for path in sorted((FOLDER / voice).glob("*.wav")) if voice else ():
        with wave.open(str(path)) as clip:
            name = path.stem.rpartition("-")[0]
            found.setdefault(name, []).append(clip.readframes(clip.getnframes()))
    return {name: tuple(takes) for name, takes in found.items()}


_OURS = BACKCHANNELS | {w for text, *_ in SOUNDS.values() for w in words_of(text)}
_OURS |= {"1", "sec", "ek", "सेकंड", "सेकेंड", "uhm", "उम्म", "हूँ", "हूं"}  # as speech-to-text has them


class Thinking:
    """Chooses the sounds of one call. An empty `voice` means none are played."""

    def __init__(self, voice: str, chance: random.Random | None = None) -> None:
        self._takes = recordings(voice)
        self._chance = chance or random.Random()
        self._played: list[str] = []
        self._silent_last = False
        self._echo_until = 0.0
        self._just_played = False  # and nothing has been said since

    def sound_for(self, said: str, lang: ReplyLanguage) -> Sound | None:
        """The sound to play after these words, or None. The first question of a call always
        gets one: its answer takes longest."""
        self._just_played = False
        kind = reads_as(said)
        if kind is Said.NOTHING or not self._takes:
            return None
        if self._played and not self._silent_last and self._chance.random() < SKIP:
            self._silent_last = True
            return None
        names = [
            name
            for name, (_, languages, follows, _) in SOUNDS.items()
            if name in self._takes and lang in languages and kind in follows and self._fresh(name)
        ]
        if not names:
            return None
        name = self._chance.choices(names, [SOUNDS[n][3] for n in names])[0]
        takes = self._takes[name]
        audio = takes[self._played.count(name) % len(takes)]
        self._played.append(name)
        self._silent_last, self._just_played = False, True
        sound = Sound(name, SOUNDS[name][0], audio)
        self._echo_until = time.monotonic() + sound.seconds + ECHO_SECONDS
        return sound

    def said_twice(self, sentence: str) -> str:
        """The answer without the word our sound has just said: "जी…" and then "जी, मैं सुन रही हूँ"
        is one "जी" too many (AU-20261227-009311)."""
        if not self._played or not self._just_played:
            return sentence
        self._just_played = False
        word = re.escape(SOUNDS[self._played[-1]][0].rstrip("…"))
        rest = re.sub(rf"^\s*{word}\s*[,।.…]+\s*", "", sentence, flags=re.I)
        return rest[:1].upper() + rest[1:] if rest.strip() else sentence

    def _fresh(self, name: str) -> bool:
        if name in WAITS:
            return not WAITS & set(self._played[-WAITS_APART:])
        return self._played[-1:] != [name]

    def echo(self, heard: str) -> bool:
        """Our own sound coming back through the caller's loudspeaker, or a "haan" said to it.
        Taken as the caller's words, it would start a new turn and cut off the answer."""
        words = words_of(heard)
        return bool(words) and time.monotonic() < self._echo_until and _OURS.issuperset(words)
