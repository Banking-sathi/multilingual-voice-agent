"""The small sounds while an answer is worked out (owner, 26 Dec 2026: the silence before an
answer "gets a pause, like a robot"). A wrong sound is worse than none, so most of these tests are
about when each one may be heard."""

import random
import wave
from collections import Counter
from itertools import pairwise

import pytest

from aus_agent.config import AgentSettings
from aus_agent.language import ReplyLanguage
from aus_agent.services import voice_for
from aus_agent.voice import thinking
from aus_agent.voice.thinking import FOLDER, RATE, SOUNDS, WAITS, Said, Thinking, reads_as

HI, EN = ReplyLanguage.HINGLISH, ReplyLanguage.ENGLISH
VOICE = voice_for(AgentSettings(_env_file=None), HI)
ASKS = "उसकी annual fee कितनी है?"


@pytest.mark.parametrize(
    ("said", "kind"),
    [
        ("Hello, मुझे Altura credit card की सालाना fee के बारे में जानना था।", Said.OPEN),
        ("What is my account balance?", Said.OPEN),
        ("Aur meri FD kab mature hogi?", Said.OPEN),
        # A yes or a no would answer these, so nothing may sound like one.
        ("क्या आप मुझे Altura की foreign currency के बारे में बताएंगे?", Said.UNSURE),
        ("Is my debit card active?", Said.UNSURE),
        ("Do you see a debit of 9,575 rupees?", Said.UNSURE),
        ("उसका rate 7% है ना?", Said.UNSURE),
        ("मेरा last transaction क्या था?", Said.UNSURE),
        # "Okay" to these could be taken for "done".
        ("Please block my debit card temporarily.", Said.ACTION),
        ("Yes, block it permanently.", Said.ACTION),
        ("ATM service भी on करवानी है।", Said.ACTION),
        ("क्या मेरा card चालू है?", Said.ACTION),
        # No "hmm" to someone who is worried or angry.
        ("Hello, मेरा debit card खो गया है, please उसे block कर दीजिए।", Said.WORRY),
        ("I called yesterday about a card purchase I did not make. What happened?", Said.WORRY),
        ("तुम लोग बहुत बेकार service देते हो! मेरा balance बताओ जल्दी।", Said.WORRY),
        ("माझे debit card हरवले आहे", Said.WORRY),
        ("हाँ हाँ।", Said.YES),
        ("हाँ, बताइए।", Said.YES),
        ("Hello", Said.NOTHING),
        ("Hello? Are you there?", Said.NOTHING),
        ("Okay, thank you, bye bye.", Said.NOTHING),
        ("एक मिनट रुकिए", Said.NOTHING),
        ("Thoda dheere boliye, samajh nahi aaya.", Said.NOTHING),
        ("Could you repeat that please?", Said.NOTHING),
        ("मुझे किसी इंसान से बात करनी है।", Said.NOTHING),
        ("Tell me honestly, are you a human or a robot?", Said.NOTHING),
        ("Tamil mein baat karo", Said.NOTHING),
        # Real calls: "Hmm… जी, बताइए" and "एक second… जी, बताइए" (29 Dec 2026)
        ("हाँ hello.", Said.NOTHING),
        ("Actually मुझे.", Said.NOTHING),
        ("जी 1 second मैं कुछ 1 second आप wait करना।", Said.NOTHING),
        ("नहीं, रहने दो।", Said.NOTHING),
        ("My card number is [number ending 2109].", Said.NOTHING),
        ("क्या?", Said.NOTHING),
        ("", Said.NOTHING),
    ],
)
def test_what_the_words_leave_room_for(said, kind):
    assert reads_as(said) is kind


def test_our_sound_and_the_answer_do_not_say_the_same_word():
    """ "जी… जी, मैं सुन रही हूँ।" (AU-20261227-009311)"""
    chooser = Thinking(VOICE, random.Random(1))
    chooser._played, chooser._just_played = ["ji"], True
    assert chooser.said_twice("जी, आपका balance देखती हूँ।") == "आपका balance देखती हूँ।"
    assert chooser.said_twice("जी, और बताइए।") == "जी, और बताइए।", "only the first sentence"
    chooser._just_played = True
    assert chooser.said_twice("जीवन बीमा के plans हैं।") == "जीवन बीमा के plans हैं।"
    chooser._played, chooser._just_played = ["okay"], True
    assert chooser.said_twice("Okay, here is the fee.") == "Here is the fee."


def test_nothing_that_sounds_like_yes_where_it_could_be_an_answer():
    for name in ("haan", "ji", "okay"):
        assert not SOUNDS[name][2] & {Said.UNSURE, Said.ACTION}, name
    assert Said.WORRY not in SOUNDS["hmm"][2] | SOUNDS["okay"][2] | SOUNDS["achha"][2]


def test_the_recordings_fit_the_phone_line():
    clips = list((FOLDER / VOICE).glob("*.wav"))
    assert clips, "the agent's own voice has its sounds"
    for path in clips:
        assert path.stem.rpartition("-")[0] in SOUNDS, path.name
        with wave.open(str(path)) as clip:
            assert (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) == (RATE, 1, 2)
            samples = clip.getnframes()
        # Whole 40 ms pieces: the line holds back a part of one until the next sound.
        assert samples % 320 == 0 and 0.3 < samples / RATE < 1.1, path.name


def _call(seed: int, turns: int = 40, said: str = ASKS, lang: ReplyLanguage = HI) -> list:
    call = Thinking(VOICE, random.Random(seed))
    return [sound and sound.name for sound in (call.sound_for(said, lang) for _ in range(turns))]


def test_now_and_then_never_the_same_twice():
    heard = Counter()
    for seed in range(20):
        names = _call(seed)
        assert names[0], "the first answer takes longest"
        assert (None, None) not in pairwise(names)
        sounds = [n for n in names if n]
        assert all(a != b for a, b in pairwise(sounds))
        # "One moment" nine times in a call was the complaint of 25 Dec 2026.
        waits = [i for i, n in enumerate(sounds) if n in WAITS]
        assert all(b - a > 3 for a, b in pairwise(waits))
        heard.update(names)
    assert 0.55 < 1 - heard[None] / heard.total() < 0.8, "about two turns in three"
    assert heard["hmm"] > 80


def test_the_takes_of_a_sound_alternate():
    call = Thinking(VOICE, random.Random(3))
    hums = [s.audio for s in (call.sound_for(ASKS, HI) for _ in range(60)) if s and s.name == "hmm"]
    assert len(set(hums[:4])) == len(thinking.recordings(VOICE)["hmm"][:4])


def test_each_language_has_its_own_sounds():
    english = {n for seed in range(6) for n in _call(seed, lang=EN, said="How much is the fee?")}
    assert "let-me-see" in english and not english & {"achha", "haan", "ji", "ek-second"}
    assert {*_call(1, said="ஒரு வருட FD-க்கு வட்டி விகிதம் என்ன?", lang=ReplyLanguage.TAMIL)} == {
        "hmm",
        None,
    }


def test_a_card_request_only_ever_hears_one_second():
    heard = {n for seed in range(9) for n in _call(seed, 6, "मेरा debit card block कर दो।")}
    assert heard == {"ek-second", None}


def test_no_sounds_in_a_voice_that_has_none():
    for voice in ("", "another_voice"):
        assert Thinking(voice).sound_for(ASKS, HI) is None


def test_our_own_sound_coming_back_is_not_the_caller(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(thinking.time, "monotonic", lambda: now[0])
    call = Thinking(VOICE, random.Random(1))
    assert not call.echo("हम्म।"), "nothing was played yet"
    call.sound_for(ASKS, HI)
    now[0] += 1.5
    for heard in ("हम्म।", "Hmm.", "1 second.", "अच्छा।", "Okay.", "हाँ।"):
        assert call.echo(heard), heard
    for heard in ("Altura.", "हाँ, credit card.", "रुको", ""):
        assert not call.echo(heard), heard
    now[0] += 2.0
    assert not call.echo("हाँ।"), "by now it may be an answer"
