"""Preview languages (decision 85): tracker, translation checks, digits in any script, guard."""

import asyncio
import re
from pathlib import Path

import httpx
import pytest
import yaml
from pydantic import SecretStr

from aus_agent.clarity import asks_to_repeat
from aus_agent.config import AgentSettings
from aus_agent.language import (
    NOTES,
    PREVIEW,
    LanguageTracker,
    ReplyLanguage,
    asks_to_wait,
    detect,
    from_preference,
    has_more_to_say,
    heard_language,
    requested,
    says_goodbye,
    sounds_hindi,
    speech_code,
    voice_code,
    written_language,
)
from aus_agent.pace import SLOW, pace_request
from aus_agent.promises import promises_verification
from aus_agent.safety.grounding import FALLBACK_EN, Grounding, normalise
from aus_agent.safety.numbers import ascii_digits, figures
from aus_agent.safety.redaction import redact
from aus_agent.translate import Translator, keeps_figures
from aus_agent.voice.processors import fallback_sentence

R = ReplyLanguage
TAMIL = "஀-௿"


# --- tracker -------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("said", "lang"),
    [
        ("Tamil mein baat karo", R.TAMIL),
        ("तमिल में बात करो", R.TAMIL),  # how the Hindi speech model writes it
        ("தமிழில் பேசுங்கள்", R.TAMIL),  # in Tamil: "please speak in Tamil"
        ("can you speak Punjabi?", R.PUNJABI),
        ("मराठीत बोला", R.MARATHI),
        ("Kannada", R.KANNADA),
        ("English please", R.ENGLISH),
        ("ஆங்கிலத்தில் பேசுங்கள்", R.ENGLISH),  # back to English, said in Tamil
    ],
)
def test_a_language_asked_for_by_name(said, lang):
    assert requested(said) is lang


@pytest.mark.parametrize(
    "said",
    [
        "mujhe english nahi aati",  # names English, does not ask for it
        "Tamil Nadu mein mera branch hai",  # a place, not a language
        "तमिलनाडु में branch",
        "Malayalam please",  # not offered
    ],
)
def test_not_a_language_request(said):
    assert requested(said) is None


def test_a_preview_language_is_left_only_on_request():
    t = LanguageTracker()
    assert t.observe("Tamil mein baat karo") and t.current is R.TAMIL
    # Tamil or English words alone never switch away: only a request does.
    assert not t.observe("என் account balance என்ன?") and t.current is R.TAMIL
    assert not t.observe("what is my balance please tell me") and t.current is R.TAMIL
    assert t.observe("Hindi mein baat karo") and t.current is R.HINDI
    assert {"ta-IN", "hi-IN"} <= t.seen


def test_core_languages_still_follow_the_caller():
    t = LanguageTracker()
    assert t.observe("What is my account balance?") and t.current is R.ENGLISH
    assert t.observe("mera balance kitna hai batao") and t.current is R.HINGLISH
    # A preview language is never detected from the words alone, only asked for.
    t.observe("என் account balance என்ன சொல்லுங்கள்")
    assert t.current is not R.TAMIL


def test_preferred_language_from_the_bank_record():
    assert from_preference("ta-IN") is R.TAMIL
    assert from_preference("pa") is R.PUNJABI
    assert from_preference("Gujarati") is R.GUJARATI
    # Core preferences keep today's Hinglish start; unknown values are ignored.
    assert from_preference("hinglish") is None
    assert from_preference("en-IN") is None
    assert from_preference("malayalam") is None
    assert from_preference(None) is None
    t = LanguageTracker(R.KANNADA)
    assert t.current is R.KANNADA and "kn-IN" in t.seen


def test_speech_code_keeps_core_languages_on_the_hindi_model():
    assert speech_code(R.ENGLISH) == speech_code(R.HINGLISH) == "hi-IN"
    assert speech_code(R.TELUGU) == "te-IN"


def test_numbers_are_spoken_in_the_language_of_the_call():
    """Live call, 26 Dec 2026: "₹20,000" in an English reply was read "bees hazaar"."""
    assert voice_code(R.ENGLISH) == "en-IN"
    assert voice_code(R.HINDI) == voice_code(R.HINGLISH) == "hi-IN"
    assert voice_code(R.TAMIL) == "ta-IN"


# --- digits in any script --------------------------------------------------------------
def test_every_indian_digit_set_reads_as_0_to_9():
    assert ascii_digits("४७६१ ੪੭੬੧ ௪௭௬௧ ౪౭౬౧ ৪৭৬১ ૪૭૬૧ ೪೭೬೧") == " ".join(["4761"] * 7)


@pytest.mark.parametrize(
    "said",
    ["OTP ੧੨੩੪੫੬ hai", "my OTP is ௧௨௩௪௫௬", "ஓடிபி ௧௨௩௪௫௬", "ఓటీపీ 123456", "pin ৪৩২১"],
)
def test_codes_are_redacted_in_any_script(said):
    red = redact(said)
    assert red.secrets == 1 and "[redacted]" in red.text
    assert not any(ch.isdigit() for ch in red.text.replace("[redacted]", ""))


def test_long_numbers_in_tamil_digits_keep_only_the_ending():
    red = redact("card ௪௩௨௧ ௦௯௮௭ ௬௫௪௩ ௨௧௦௯")
    assert red.text == "card [number ending 2109]"


def test_figures_in_tamil_digits_are_found():
    nums, _ = figures("உங்கள் balance ₹௨,௦௫,௦௨௩.௫௦")
    assert "205023.5" in nums


# --- pre-speech checks -----------------------------------------------------------------
def test_a_preview_script_is_allowed_only_for_its_language():
    g = Grounding()
    tamil = "உங்கள் account சரி."
    assert "wrong_script" in g.problems(tamil)
    g.use_language(TAMIL, preview=True)
    assert "wrong_script" not in g.problems(tamil)
    assert "wrong_script" in g.problems("మీ account సరే.")  # Telugu, while Tamil is in use


def test_in_a_preview_language_an_action_statement_waits_for_success():
    g = Grounding()
    g.use_language(TAMIL, preview=True)
    assert "unearned_success" in g.problems("உங்கள் debit card block செய்யப்பட்டது.")
    assert "unearned_success" not in g.problems("உங்கள் debit card-ஐ block செய்யவா?")
    g.successful_actions = 1
    assert "unearned_success" not in g.problems("உங்கள் debit card block செய்யப்பட்டது.")


def test_normalise_keeps_vowel_signs_of_every_indian_script():
    assert normalise("தமிழில் பேசுங்கள்!") == "தமிழில் பேசுங்கள்"


def test_fallback_is_translated_from_english_for_preview_languages():
    assert fallback_sentence(R.TAMIL) == FALLBACK_EN
    assert fallback_sentence(R.HINGLISH) != FALLBACK_EN
    out = Grounding().check("Your balance is ₹99,999.", fallback="ஒரு நிமிடம்.")
    assert out.text == "ஒரு நிமிடம்."


# --- translation -------------------------------------------------------------------------
def test_figures_must_survive_translation():
    src = "Your debit card ending 4 7 6 1 is blocked. Reference AU-20261215-0042."
    good = "4 7 6 1 இல் முடியும் உங்கள் debit card block. Reference AU-20261215-0042."
    joined = "4761 இல் முடியும் உங்கள் debit card block. Reference AU-20261215-0042."
    native = "௪ ௭ ௬ ௧ இல் முடியும் debit card block. Reference AU-20261215-0042."
    assert keeps_figures(src, good) and keeps_figures(src, joined) and keeps_figures(src, native)
    assert not keeps_figures(src, "4 7 6 2 இல் முடியும். Reference AU-20261215-0042.")
    assert not keeps_figures(src, "4 7 6 1 இல் முடியும்.")  # reference lost


def _translator(reply, delay: float = 0.0, timeout: float = 1.0) -> tuple[Translator, list]:
    seen: list[dict] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.read().decode())
        if delay:
            await asyncio.sleep(delay)
        return httpx.Response(200, json={"translated_text": reply})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return Translator("key", timeout=timeout, client=client), seen


async def test_translation_is_used_and_cached():
    t, seen = _translator("உங்கள் balance ₹௫,௦௦௦.")
    assert await t.to("Your balance is ₹5,000.", R.TAMIL) == "உங்கள் balance ₹5,000."
    assert await t.to("Your balance is ₹5,000.", R.TAMIL) == "உங்கள் balance ₹5,000."
    assert len(seen) == 1 and t.fallbacks == 0


async def test_a_translation_that_changes_a_figure_is_not_spoken():
    t, _ = _translator("உங்கள் balance ₹50,000.")
    assert await t.to("Your balance is ₹5,000.", R.TAMIL) == "Your balance is ₹5,000."
    assert t.fallbacks == 1


async def test_a_slow_translation_falls_back_to_english():
    t, _ = _translator("ஏதோ ஒன்று.", delay=0.3, timeout=0.05)
    assert await t.to("I can help with that.", R.TAMIL) == "I can help with that."
    assert t.fallbacks == 1


async def test_core_languages_are_never_translated():
    t, seen = _translator("x")
    assert await t.to("One moment.", R.HINGLISH) == "One moment."
    assert await t.to("One moment.", R.ENGLISH) == "One moment."
    assert seen == []


# --- voice call: a switch moves speech-to-text and the voice ----------------------------
class _Bank:
    async def event(self, *args, **kwargs) -> None:
        pass

    async def turn(self, *args, **kwargs) -> None:
        pass


async def test_a_language_request_moves_speech_settings():
    from aus_agent.voice.call import VoiceCall
    from aus_shared.events import CallChannel

    settings = AgentSettings(_env_file=None, sarvam_api_key=SecretStr(""))
    call = VoiceCall(_Bank(), settings, "c1", None, CallChannel.BROWSER)
    note = await call.on_caller_words(redact("Tamil mein baat karo"))
    assert note and "Tamil" in note
    stt, tts = call.take_speech_switch()
    assert str(stt.language) == "ta-IN"
    # Same voice, new language: the caller never hears a different person.
    assert str(tts.language) == "ta-IN" and tts.voice == settings.sarvam_voice
    assert call.take_speech_switch() is None  # sent once
    assert call.guard.preview and call.guard.extra_script == TAMIL
    # Back to Hinglish: the Hindi model, same voice.
    await call.on_caller_words(redact("Hindi mein baat karo"))
    stt, tts = call.take_speech_switch()
    assert str(stt.language) == "hi-IN" and tts.voice == settings.sarvam_voice
    assert not call.guard.preview
    # English after Hindi: heard by the same model, so only the voice is told (for numbers).
    await call.on_caller_words(redact("English please"))
    stt, tts = call.take_speech_switch()
    assert stt is None and str(tts.language) == "en-IN" and tts.voice == settings.sarvam_voice
    await call._close_transcript()


async def test_keypad_sentences_stay_in_english():
    """Measured 15 Dec: a Punjabi translation said 'press 1' for no. Keys are never translated."""
    t, seen = _translator("சரி, பார்க்கலாம்.")
    out = await t.to("Let's see. Say yes or no, or press 1 for yes and 2 for no.", R.TAMIL)
    assert out == "சரி, பார்க்கலாம். Say yes or no, or press 1 for yes and 2 for no."
    assert len(seen) == 1 and "press" not in seen[0]


def test_read_backs_are_never_translated():
    from aus_agent.brain.agent import is_readback
    from aus_shared.envelope import ResultStatus, ToolResult
    from aus_shared.tools import ToolName

    ok = ToolResult(status=ResultStatus.OK, say="To confirm: block your debit card?")
    assert is_readback(ToolName.PREPARE_CARD_ACTION, ok)
    assert not is_readback(ToolName.CONFIRM_CARD_ACTION, ok)


def test_card_endings_are_reworded_before_translation():
    from aus_agent.translate import for_translation

    assert for_translation("Your debit card ending 4 7 6 1 is blocked.") == (
        "Your debit card with last digits 4 7 6 1 is blocked."
    )
    assert for_translation("Savings account ending in 0193.") == (
        "Savings account with last digits 0193."
    )
    assert for_translation("Thank you for calling, ending the call now.") == (
        "Thank you for calling, ending the call now."
    )


async def test_the_reworded_sentence_is_what_gets_translated():
    t, seen = _translator("4 7 6 1 ...")
    await t.to("Your debit card ending 4 7 6 1 is blocked.", R.TAMIL)
    assert "with last digits 4 7 6 1" in seen[0] and "ending" not in seen[0]


@pytest.mark.parametrize(
    "said",
    [
        "मेरा debit card temporarily block कर दो।",
        "Total amount due, minimum due और payment की last date बता दीजिए।",
        "मुझे ₹3 लाख का personal loan चाहिए। Interest rate, processing fee और required documents "
        "क्या होंगे?",
    ],
)
def test_hindi_with_many_english_words_is_not_english(said):
    """Rehearsal, 24 Dec 2026: these callers were answered in English."""
    assert detect(said) is not R.ENGLISH


@pytest.mark.parametrize(
    "said",
    ["Zenith का foreign charge?", "Vetta की fee?", "FD का rate?", "NEFT का charge?",
     "credit card का late payment charge please", "Locker का rent?"],
)  # fmt: skip
def test_one_hindi_word_between_product_names_is_not_english(said):
    """26 Dec 2026: "Zenith का foreign charge?" was answered in English."""
    assert detect(said) is R.HINGLISH
    call = LanguageTracker()
    call.observe(said)
    assert call.current is not R.ENGLISH


@pytest.mark.parametrize(
    "said",
    ["एका वर्षाच्या FD वर किती व्याज मिळतं?", "Locker साठी किती पैसे लागतात?",
     "Vetta card ची annual fee किती असते?", "माझ्या debit card ची fee किती आहे?"],
)  # fmt: skip
def test_typed_marathi_is_told_from_hindi(said):
    """n01, 26 Dec 2026: it was read as Hindi, and the caller was asked to say it again."""
    assert written_language(said) == R.MARATHI.value


@pytest.mark.parametrize(
    "said", ["My name is राहुल शर्मा, please check my balance", "What is the rate on a रुपे card?",
             "What is the fee of the card की?"]
)  # fmt: skip
def test_an_english_line_with_a_hindi_name_stays_english(said):
    assert detect(said) is R.ENGLISH


@pytest.mark.parametrize(
    "said", ["లేదు లేదు మీరు హిందీలో బోలియే.", "హిందీలో బోలియేనా?", "இல்ல இல்ல ஹிந்தியில பேசுங்க ப்ளீஸ்"]
)
def test_hindi_asked_for_in_another_script(said):
    """Live call AU-20261224-002593: a Hindi speaker was kept in Telugu for five turns."""
    assert requested(said) is R.HINDI


# --- live call, 24 Dec 2026: Hindi after a switch to Telugu -----------------------------


@pytest.mark.parametrize(
    ("said", "lang"),
    [
        ("Hindi, Telugu mein baat kariye", R.TELUGU),  # the one named last
        ("Hindi nahi Tamil mein bolo", R.TAMIL),
        ("Telugu nahi, Hindi mein baat kariye", R.HINDI),
        ("Hindi mein bolo, Telugu nahi", R.HINDI),
    ],
)
def test_two_languages_named(said, lang):
    assert requested(said) is lang


def test_the_whole_exchange_from_the_call():
    t = LanguageTracker()
    t.observe("Telugu mein baat kariye")
    assert t.current is R.TELUGU
    said = "నహీ, ఆప్ హిందీ మే హీ బాత్ కరియే"
    t.observe(said)
    assert t.current is R.HINDI
    shown = t.in_reply_script(said)
    assert "हिंदी" in shown and not re.search("[\u0c00-\u0c7f]", shown)


@pytest.mark.parametrize(
    "said", ["ముజే మేరా బ్యాలెన్స్ బతాయియే", "క్యా ఆప్ FD కే బారే మే బతా సకతే హైం?", "ಮುಝೇ balance ಬತಾಇಏ"]
)
def test_a_hindi_question_in_another_script_brings_the_call_back(said):
    t = LanguageTracker(R.KANNADA if "ಮ" in said else R.TELUGU)
    assert t.observe(said) and t.current is R.HINDI


def test_real_speakers_of_the_preview_languages_are_never_moved_to_hindi():
    path = Path(__file__).resolve().parents[3] / "evals/cases/speech/stt_languages.yaml"
    lines = [c for c in yaml.safe_load(path.read_text(encoding="utf-8"))]
    names = {lang.value[:2] for lang in PREVIEW}
    checked = 0
    for case in lines:
        code = str(case.get("lang", ""))[:2]
        if code in names:
            text = next(v for k, v in case.items() if k in ("text", "say", "said", "ref"))
            assert not sounds_hindi(text), (code, text)
            checked += 1
    assert checked >= 11


@pytest.mark.parametrize(
    "said",
    [
        "నా ఖాతాలో బ్యాలెన్స్ ఎంత ఉంది?",
        "ನನ್ನ ಖಾತೆಯಲ್ಲಿ balance ಎಷ್ಟಿದೆ?",
        "என் கணக்கில் balance எவ்வளவு?",
        "আমার account এ কত balance আছে?",
        "મારા account માં કેટલું balance છે?",
        "ਮੇਰੇ account ਵਿੱਚ ਕਿੰਨਾ balance ਹੈ? ਮੈਨੂੰ ਦੱਸੋ",
        "माझ्या account मध्ये किती balance आहे?",
    ],
)
def test_a_balance_question_in_each_preview_language_is_not_hindi(said):
    assert not sounds_hindi(said)


def test_words_stay_in_their_own_script_while_the_call_is_in_that_language():
    assert LanguageTracker(R.TELUGU).in_reply_script("నా balance ఎంత?") == "నా balance ఎంత?"


# --- live call, 25 Dec 2026 (AU-20261225-004280): English asked for in Tamil -------------
# The other lines are what Sarvam saaras:v4 wrote on 25 Dec for the same Hindi sentence, "No, no,
# please talk in English", with speech-to-text set to each preview language.
_ASKED_ENGLISH = [
    (R.TAMIL, "இல்லை இல்லை, நீங்க ஹிந்தில, நீங்க English-ல பேசிட்டு பண்ணிக்கோங்க."),
    (R.TAMIL, "Nahi nahi, Aap English-இல் baat kijiye."),
    (R.TELUGU, "లేదు లేదు, మీరు English-లో మాట్లాడండి."),
    (R.KANNADA, "ಇಲ್ಲ ಇಲ್ಲ, ನೀವು English-ನಲ್ಲಿ ಮಾತಾಡಿ."),
    (R.BENGALI, "নইনেই আপনি English-এ কথা কিজিয়ে?"),
    (R.GUJARATI, "નહીં નહીં આપ English મેં બાત કીજીયે."),
    (R.MARATHI, "नाही नाही, आप English में बात कीजिए."),
    (R.PUNJABI, "ਨਹੀਂ ਨਹੀਂ, ਆਪ English ਵਿੱਚ ਬਾਤ ਕੀਜੇ।"),
    (R.TAMIL, "No no, please talk in English."),
    (R.TELUGU, "ఇంగ్లీషులో చెప్పండి"),
    (R.TAMIL, "எனக்கு English-ல தான் வேணும், அதுல சொன்னா நல்லா இருக்கும்"),  # no request word we know
]


@pytest.mark.parametrize(("spoken", "said"), _ASKED_ENGLISH)
def test_english_asked_for_in_each_preview_language(spoken, said):
    t = LanguageTracker(spoken)
    assert t.observe(said) and t.current is R.ENGLISH


@pytest.mark.parametrize(
    ("spoken", "said"),
    [
        (R.TAMIL, "Nahi, Aap Hindi-இல் பேசிக்குங்க."),
        (R.TELUGU, "లేదు, మీరు హిందీలో మాట్లాడండి."),
        (R.KANNADA, "ಇಲ್ಲ, ನೀವು ಹಿಂದಿಯಲ್ಲಿ ಮಾತಾಡಿ."),
        (R.BENGALI, "নেই, আপ হিন্দি মে বাত করিye।"),
        (R.GUJARATI, "નહીં, આપ હિન્દીમાં બાત કરીએ."),
        (R.MARATHI, "नाही, आप हिंदी में बात करिए."),
        (R.PUNJABI, "ਨਹੀਂ, ਆਪ ਹਿੰਦੀ ਮੇਂ ਬਾਤ ਕਰੀਏ।"),
    ],
)
def test_hindi_asked_for_in_each_preview_language(spoken, said):
    t = LanguageTracker(spoken)
    assert t.observe(said) and t.current is R.HINDI


@pytest.mark.parametrize(
    ("spoken", "said"),
    [
        (R.TAMIL, "எனக்கு English தெரியாது."),
        (R.TELUGU, "నాకు English రాదు."),
        (R.KANNADA, "ನನಗೆ English ಗೊತ್ತಿಲ್ಲ."),
        (R.BENGALI, "আমাকে English নেই আতি।"),
        (R.GUJARATI, "મને English નથી આવતી."),
        (R.MARATHI, "मला English येत नाही."),
        (R.PUNJABI, "ਮੈਨੂੰ English ਨਹੀਂ ਆਉਂਦੀ।"),
        (R.TAMIL, "I don't speak Hindi"),
        (R.TAMIL, "இந்திய ரூபாய் account இருக்கா?"),  # Indian rupee, not Hindi
        (R.MARATHI, "मला बंगला घ्यायचा आहे, home loan मिळेल का?"),  # a bungalow, not Bengali
        (R.TELUGU, "తమిళనాడులో branch ఉందా?"),  # Tamil Nadu
    ],
)
def test_naming_a_language_without_wanting_it_changes_nothing(spoken, said):
    t = LanguageTracker(spoken)
    assert not t.observe(said) and t.current is spoken


def test_from_one_preview_language_to_another():
    t = LanguageTracker(R.TAMIL)
    assert t.observe("தெலுங்கு-ல பேசுங்க") and t.current is R.TELUGU
    assert t.observe("తమిళంలో మాట్లాడండి") and t.current is R.TAMIL


@pytest.mark.parametrize(
    "said",
    ["No Hindi please.", "I can't speak Hindi", "Hindi mat bolo", "हिंदी मत बोलो",
     "Why are you speaking Hindi?", "I don't know Hindi"],
)  # fmt: skip
def test_turning_hindi_down_moves_the_call_to_english(said):
    """Review, 26 Dec 2026: "No Hindi please" moved the call to Hindi."""
    for start in (R.HINDI, R.HINGLISH, R.ENGLISH):
        t = LanguageTracker(start)
        t.observe(said)
        assert t.current is R.ENGLISH


@pytest.mark.parametrize(
    "said", ["Punjabi Bagh mein branch hai kya?", "Bengali Market mein ATM hai?",
             "पंजाबी बाग में branch है?", "My wife speaks Tamil"]
)  # fmt: skip
def test_a_place_or_another_person_is_not_a_language_request(said):
    assert requested(said) is None


@pytest.mark.parametrize(
    "said", ["last five transactions", "senior citizen FD rate", "credit card statement"]
)
def test_banking_words_in_english_do_not_move_a_hindi_call(said):
    """Review, 26 Dec 2026: a Hindi speaker's short answer flipped the call to English."""
    t = LanguageTracker()
    t.observe("मेरा balance बताओ")
    t.observe(said)
    assert t.current is R.HINDI
    t.observe("please tell me my account balance")
    assert t.current is R.ENGLISH


def test_the_voice_follows_the_caller_line_by_line():
    """Live call AU-20261226-005037: asked for in English, "₹199" was still read in Hindi."""
    call = LanguageTracker()
    spoken = []
    for said in (
        "क्या आप धीरे बोल सकते हैं?",
        "अ क्या आप मुझे Altura के बारे में बताएंगे?",
        "Can you tell in English?",
        "Okay, thank you.",
        "Can you tell me क्या आप मुझे Vetta एवं Finance के बारे में बताएंगे?",
        "अह जीत, bye bye, thank you.",  # a Hindi goodbye, half misheard: still a Hindi call
    ):
        call.observe(said)
        spoken.append(voice_code(call.current))
    assert spoken == ["hi-IN", "hi-IN", "en-IN", "en-IN", "hi-IN", "hi-IN"]


def test_can_you_not_speak_tamil_is_a_request():
    assert requested("Kya aap Tamil nahi bolte?") is R.TAMIL
    assert requested("मुझे English में बात नहीं करनी") is None


def test_a_reply_in_another_language_is_noticed():
    t = LanguageTracker(R.TAMIL)
    assert t.check_reply("எந்த FD பற்றி தெரிய வேண்டும்?") == "fits"
    assert t.check_reply("Regular FD, senior citizen FD, non-callable FD.") == "fits"  # names
    assert t.check_reply("Which FD tenure would you like to know the rate for?") == "strayed"
    assert t.check_reply("आप कौनसा FD चाहते हैं?") == "strayed"
    assert t.current is R.TAMIL
    assert t.check_reply("Yes, I can continue in English.") == "moved"
    assert t.current is R.ENGLISH
    assert LanguageTracker(R.ENGLISH).check_reply("Which FD would you like?") == "fits"


async def _voice_call(monkeypatch):
    from aus_agent.voice.call import VoiceCall
    from aus_shared.events import CallChannel

    settings = AgentSettings(_env_file=None, sarvam_api_key=SecretStr(""))
    call = VoiceCall(_Bank(), settings, "c1", None, CallChannel.BROWSER)
    notes: list[str] = []

    async def note(text, run_llm=False):
        notes.append(text)

    async def translate(text, lang):
        return f"<{lang.value}> {text}"

    monkeypatch.setattr(call, "append_system", note)
    monkeypatch.setattr(call.translator, "to", translate)
    await call.on_caller_words(redact("Tamil mein baat karo"))
    call.take_speech_switch()
    return call, notes


async def test_the_voice_call_keeps_to_one_language(monkeypatch):
    call, notes = await _voice_call(monkeypatch)
    stray = "Which FD tenure would you like to know the rate for?"
    assert await call.in_call_language(stray) == f"<ta-IN> {stray}"
    assert call.take_speech_switch() is None and not notes
    # The LLM caught a request that we missed: the whole call follows it.
    said = "Yes, I can continue in English."
    assert await call.in_call_language(said) == said
    stt, tts = call.take_speech_switch()
    # English is heard by the Hindi model, and spoken with English numbers.
    assert (str(stt.language), str(tts.language)) == ("hi-IN", "en-IN")
    assert notes == [call.lang.note] and call.state.detected_language == "en-IN"
    assert not call.guard.preview
    assert await call.in_call_language(stray) == stray
    await call._close_transcript()


# --- our own words in the preview languages (decision 135) --------------------------------
def _fixed_lines() -> list[str]:
    from aus_agent.brain.agent import GREETING
    from aus_agent.clarity import NOT_HEARD
    from aus_agent.voice import call

    tables = [GREETING, NOT_HEARD, call.STILL_THERE, call.STILL_THERE_KEYPAD, call.SAY_YES_OR_NO,
              call.CANNOT_ANSWER, call.RATING_THANKS, call.IDLE_GOODBYE, call.KEYPAD_LOST,
              call.LINE_FAILED]  # fmt: skip
    return [t[R.ENGLISH] for t in tables] + [*call.FILLERS[R.ENGLISH], FALLBACK_EN]


@pytest.mark.parametrize("lang", list(PREVIEW))
async def test_every_fixed_line_is_written_in_every_language(lang):
    t, seen = _translator("x")
    for line in _fixed_lines():
        ours = await t.to(line, lang)
        assert ours != line and re.search(f"[{PREVIEW[lang].chars or 'ऀ-ॿ'}]", ours), line
        assert re.findall(r"\d", ours) == re.findall(r"\d", line), line
        assert await t.to(ours, lang) == ours  # already in it: left alone
    assert seen == []  # nothing waited for a translation


# --- a language heard, not asked for (decision 136) ---------------------------------------
@pytest.mark.parametrize(
    ("code", "said", "language"),
    [
        ("ta-IN", "என் account balance எவ்வளவு?", R.TAMIL),
        ("te-IN", "నా balance check చేయండి please.", R.TELUGU),
        ("kn-IN", "ನನ್ನ balance ಎಷ್ಟು?", R.KANNADA),
        ("bn-IN", "আমার balance check করুন please.", R.BENGALI),
        ("gu-IN", "મારું balance check કરો please.", R.GUJARATI),
        ("mr-IN", "माझा balance check करा please.", R.MARATHI),
        ("pa-IN", "ਮੈਨੂੰ ਆਪਣਾ balance ਦੱਸੋ।", R.PUNJABI),
        # One word; Hindi in a neighbour's script; nothing in it that is only Punjabi; no gain.
        ("ta-IN", "ஆமாம்.", None),
        ("gu-IN", "મુઝે આપ બતાઇએ balance કિતના હૈ", None),
        ("pa-IN", "ਮੇਰਾ card block ਕਰੋ।", None),
        ("mr-IN", "मेरा balance check करो", None),
        ("hi-IN", "मुझे अपना balance जानना है।", None),
        ("ml-IN", "എന്റെ balance എത്രയാണ്?", None),
    ],
)
def test_a_preview_language_is_heard_from_a_core_call(code, said, language):
    assert heard_language(code, 0.97, said, R.HINGLISH) is language
    assert heard_language(code, 0.85, said, R.HINGLISH) is None  # not sure enough


@pytest.mark.parametrize(
    ("now", "code", "said", "language"),
    [
        (R.TAMIL, "en-IN", "I want to know my account balance.", R.ENGLISH),
        (R.TAMIL, "hi-IN", "मुझे अपना balance जानना है।", R.HINDI),
        (R.TAMIL, "te-IN", "నా balance ఎంత ఉంది?", R.TELUGU),
        (R.PUNJABI, "hi-IN", "मुझे आप बताइए balance कितना है", R.HINDI),
        # A Tamil caller's English, and a Punjabi line that was taken for Hindi (measured).
        (R.TAMIL, "en-IN", "Debit card block.", None),
        (R.TAMIL, "en-IN", "Okay, thank you.", None),
        (R.TAMIL, "ta-IN", "என் balance எவ்வளவு?", None),
        (R.PUNJABI, "hi-IN", "मेरा debit card गुम हो गया है", None),
    ],
)
def test_a_preview_call_is_left_for_a_whole_sentence_only(now, code, said, language):
    assert heard_language(code, 0.97, said, now) is language


def test_a_heard_language_moves_the_call_and_a_named_one_comes_first():
    t = LanguageTracker()
    assert t.observe("என் balance எவ்வளவு?", R.TAMIL) and t.current is R.TAMIL
    t = LanguageTracker()
    assert t.observe("Telugu mein baat karo", R.TAMIL) and t.current is R.TELUGU


def test_the_note_speaks_as_a_woman_where_the_verb_shows_it():
    assert "ਸਕਦੀ" in NOTES[R.PUNJABI] and "शकते" in NOTES[R.MARATHI]
    assert "woman" not in NOTES[R.TAMIL]


# --- everyday words in the preview languages ----------------------------------------------
@pytest.mark.parametrize(
    "said",
    ["ஒரு நிமிடம் இருங்க.", "ఒక్క నిమిషం.", "এক মিনিট দাঁড়ান।", "એક મિનિટ.", "ಒಂದು ನಿಮಿಷ.",
     "ਇੱਕ ਮਿੰਟ ਰੁਕੋ।", "एक मिनिट थांबा."],
)  # fmt: skip
def test_wait_a_minute(said):
    assert asks_to_wait(said)


@pytest.mark.parametrize(
    ("said", "waits"),
    [
        # AU-20261227-011198 and -009311: answered "जी, बताइए", then "are you there?"
        ("जी 1 second मैं कुछ 1 second आप wait करना।", True),
        ("अ एक second अब जरा थोड़ा wait करना मैं एक बार check कर रहा हूँ इस चीज़।", True),
        ("करके पूछता हूँ 1 second.", True),
        ("Hold on, let me check my card number, it is in the other room.", True),
        ("रुकिए, मैं अपना card देखता हूँ।", True),
        ("How long do I have to wait for the new card?", False),
        ("कितना wait करना पड़ेगा?", False),
        ("रुकिए, कौन सा card block कर रहे हैं?", False),
        ("1 second मुझे आप अपनी team से बात करवा सकते हैं?", False),
        ("मेरा balance check करके बताइए।", False),
        ("मेरा account check करना है", False),
    ],
)
def test_a_request_to_wait_in_a_line_of_any_length(said, waits):
    assert asks_to_wait(said) is waits


@pytest.mark.parametrize(
    "said",
    ["மெதுவாக பேசுங்க.", "నెమ్మదిగా మాట్లాడండి.", "আস্তে বলুন।", "ધીમે બોલો.", "ನಿಧಾನವಾಗಿ ಮಾತಾಡಿ.",
     "ਹੌਲੀ ਬੋਲੋ।", "हळू बोला."],
)  # fmt: skip
def test_speak_slowly(said):
    assert pace_request(said) == SLOW


@pytest.mark.parametrize(
    "said",
    ["சரி, ரொம்ப நன்றி, பை.", "సరే, ధన్యవాదాలు, బై.", "ঠিক আছে, অনেক ধন্যবাদ।", "ઠીક છે, આભાર, આવજો.",
     "ಸರಿ, ತುಂಬಾ ಧನ್ಯವಾದಗಳು.",
     "ਠੀਕ ਹੈ, ਧੰਨਵਾਦ ਜੀ।", "ठीक आहे, धन्यवाद."],
)  # fmt: skip
def test_a_native_goodbye_does_not_reopen_the_call(said):
    assert says_goodbye(said) and not has_more_to_say(said)


def test_a_native_question_over_the_goodbye_does():
    assert has_more_to_say("இன்னொரு கேள்வி, என் FD எப்போ முடியும்?")


def test_the_agent_asking_again_is_noticed():
    assert asks_to_repeat("மன்னிக்கவும், இன்னொரு முறை சொல்ல முடியுமா?")
    assert asks_to_repeat("ಕ್ಷಮಿಸಿ, ಮತ್ತೆ ಹೇಳುತ್ತೀರಾ?")
    assert not asks_to_repeat("உங்கள் balance ₹5,000.")


def test_keys_asked_for_in_a_preview_language_start_the_verification():
    assert promises_verification("உங்கள் பிறந்த தேதியை keypad-ல் அழுத்துங்கள்.")
    assert not promises_verification("உங்கள் balance சொல்ல முதலில் சரிபார்க்க வேண்டும், சரியா?")


@pytest.mark.parametrize(
    "said",
    ["என் பிறந்த தேதி 23 ஏப்ரல் 1987", "నా పుట్టిన తేదీ 23 ఏప్రిల్ 1987", "আমার জন্ম তারিখ 23 এপ্রিল 1987",
     "મારી જન્મ તારીખ 23 એપ્રિલ 1987", "ನನ್ನ ಹುಟ್ಟಿದ ದಿನ 23 ಏಪ್ರಿಲ್ 1987", "ਮੇਰੀ ਜਨਮ ਤਾਰੀਖ 23 ਅਪ੍ਰੈਲ 1987",
     "माझी जन्मतारीख 23 एप्रिल 1987", "பிறந்த தேதி 1987 ஏப்ரல் 23"],
)  # fmt: skip
def test_a_birth_date_is_hidden_in_every_language(said):
    out = redact(said)
    assert out.changed and "1987" not in out.text and "23" not in out.text


@pytest.mark.parametrize(
    "said", ["என் OTP நாலு எட்டு இரண்டு ஒன்பது", "నా OTP నాలుగు ఎనిమిది రెండు ఒకటి", "আমার OTP চার আট দুই নয়"]
)
def test_a_code_said_in_words_is_hidden_in_every_language(said):
    assert redact(said).text.endswith("[redacted]")


def test_a_date_with_a_native_month_must_match_the_bank():
    g = Grounding()
    g.add_facts(["2027-06-14"])
    g.use_language(TAMIL, True)
    assert g.problems("உங்கள் FD 14 ஜூன் 2027 அன்று முடியும்.") == []
    assert g.problems("உங்கள் FD 14 ஜூலை 2027 அன்று முடியும்.") == ["ungrounded_date"]


@pytest.mark.parametrize(
    ("written", "spoken"),
    [
        ("सबसे ज़्यादा rate ₹6.75% प्रति वर्ष है।", "सबसे ज़्यादा rate 6.75% प्रति वर्ष है।"),
        ("The fee is ₹ 1% of the amount.", "The fee is 1% of the amount."),
        ("Fee ₹99 और GST 18% है।", "Fee ₹99 और GST 18% है।"),
        ("₹1,00,000 पर 7.25% मिलता है।", "₹1,00,000 पर 7.25% मिलता है।"),
        ("देखना चाहिए।_rates या Green FD?", "देखना चाहिए। rates या Green FD?"),
        ("उपलब्ध नहीं है। I can connect you to the loans team.",
         "उपलब्ध नहीं है। मैं आपको loans team से जोड़ सकती हूँ।"),
        ("I can connect you to an accounts colleague.",
         "मैं आपको accounts team से जोड़ सकती हूँ।"),
        ("I can connect you to a colleague.", "मैं आपको किसी colleague से जोड़ सकती हूँ।"),
        ("जानकारी नहीं है। bete, मैं आपको connect कर सकती हूँ।",
         "जानकारी नहीं है। मैं आपको connect कर सकती हूँ।"),
        ("बेटा, FD का rate 6.35% है।", "FD का rate 6.35% है।"),
        ("आपके भाई, जो NRI हैं, NRE account खोल सकते हैं।",
         "आपके भाई, जो NRI हैं, NRE account खोल सकते हैं।"),
    ],
)  # fmt: skip
def test_the_llm_s_slips_of_the_pen_are_not_spoken(written, spoken):
    """p12 and p9, 26 Dec 2026."""
    assert LanguageTracker(R.HINGLISH).reply_text(written) == spoken


def test_a_lone_foreign_note_after_the_answer_is_left_out():
    """U4, 26 Dec 2026: "Vikaas account में maximum monthly credit ₹1 लाख है। नोंध"."""
    lang = LanguageTracker(ReplyLanguage.HINDI)
    assert lang.reply_text("Maximum monthly credit ₹1 लाख है। नोंध").strip().endswith("है।")
    assert not lang.reply_text("नोंध").strip()
    assert "नोंदणी" in lang.reply_text("यह नोंदणी है।")


def test_an_english_call_keeps_its_english_offer():
    said = "I don't have that. I can connect you to the loans team."
    assert LanguageTracker(R.ENGLISH).reply_text(said) == said


def test_a_typed_english_question_leaves_a_preview_language_as_a_spoken_one_does():
    """n8: on a phone call the ear names English; a typed line had no such label."""
    line = "What is the interest rate on a one year FD?"
    assert heard_language(written_language(line), 1.0, line, R.PUNJABI) is R.ENGLISH
    for stays in ("okay, thank you", "debit card block", "Digital account"):
        code = written_language(stays)
        assert code is None or heard_language(code, 1.0, stays, R.PUNJABI) is None
