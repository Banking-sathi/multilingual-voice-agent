"""The preview languages in the bank: its sentences, and the caller's yes and no (decision 135)."""

import re
import string

import pytest

from aus_bank.control import phrases
from aus_bank.control.closing import caller_is_done
from aus_bank.control.confirmation import Reply, classify_reply, classify_text
from aus_bank.control.native_phrases import NATIVE, TAMIL
from aus_bank.control.transferring import caller_wants_a_person
from aus_shared.api import TurnEvidence
from aus_shared.banking import CardAction, CardChannel, CardKind

SCRIPT = {
    "mr": "\u0900-\u097f",
    "pa": "\u0a00-\u0a7f",
    "ta": "\u0b80-\u0bff",
    "te": "\u0c00-\u0c7f",
    "bn": "\u0980-\u09ff",
    "gu": "\u0a80-\u0aff",
    "kn": "\u0c80-\u0cff",
}
YES = {"mr": "हो", "pa": "ਹਾਂ", "ta": "ஆமாம்", "te": "అవును", "bn": "হ্যাঁ", "gu": "હા", "kn": "ಹೌದು"}
NO = {"mr": "नाही", "pa": "ਨਹੀਂ", "ta": "வேண்டாம்", "te": "వద్దు", "bn": "না", "gu": "ના", "kn": "ಬೇಡ"}
LANGS = sorted(NATIVE)


def fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


@pytest.mark.parametrize("lang", LANGS)
def test_every_sentence_is_written_in_every_language(lang):
    assert set(NATIVE[lang]) == set(TAMIL)
    for key, text in NATIVE[lang].items():
        assert fields(text) == fields(TAMIL[key]), key
        assert re.findall(r"\d", text) == re.findall(r"\d", TAMIL[key]), key
        if key != "channel_ecom" and not (key == "channel_atm" and lang in ("te", "kn")):
            assert re.search(f"[{SCRIPT[lang]}]", text), key
        # The danda sits in the Devanagari block and is shared by Punjabi and Bengali.
        others = re.findall(r"[\u0900-\u0dff]", re.sub(f"[{SCRIPT[lang]}।]", "", text))
        assert not others, (key, others)


@pytest.mark.parametrize("lang", LANGS)
def test_the_keys_are_never_swapped(lang):
    """Measured 15 Dec: a machine translation into Punjabi said "press 1" for no."""
    said = NATIVE[lang]["yes_no"]
    press = said[said.index(",") :]  # after "say yes or no"
    order = [press.index(x) for x in (YES[lang], "1", NO[lang], "2")]
    assert order == sorted(order), said


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("action", list(CardAction))
def test_a_native_readback_names_the_card_asks_and_gives_the_keys(lang, action):
    channel = CardChannel.ATM if "channel" in action.value else None
    said = phrases.readback(lang, action, CardKind.CREDIT, "4761", channel)
    assert "credit card" in said and "4 7 6 1" in said
    assert NATIVE[lang]["go_ahead"] in said and said.endswith(NATIVE[lang]["yes_no"])
    assert ("ATM" in said) == bool(channel)
    done = phrases.outcome(lang, action, CardKind.CREDIT, "4761", channel, "AU-20261226-0042")
    assert "AU-20261226-0042" in done and "4 7 6 1" in done and "SMS" in done
    assert "{" not in said + done


def test_temporary_and_permanent_read_differently():
    for lang in LANGS:
        both = {
            phrases.readback(lang, a, CardKind.DEBIT, "4761", None)
            for a in (CardAction.BLOCK_TEMPORARY, CardAction.BLOCK_PERMANENT, CardAction.UNBLOCK)
        }
        assert len(both) == 3


def test_other_languages_still_get_english():
    assert phrases.declined("ml") == phrases.declined("en")
    assert "मैंने" in phrases.declined("hi")


def reply(lang, said, action=CardAction.BLOCK_TEMPORARY, **kwargs):
    evidence = TurnEvidence(last_user_transcript=said, detected_language=f"{lang}-IN")
    kwargs = {"kind": CardKind.DEBIT, "last4": "4761"} | kwargs
    return classify_reply(evidence, action=action, **kwargs)


@pytest.mark.parametrize(
    ("lang", "said"),
    [
        ("mr", "हो."), ("mr", "होय, करा."), ("mr", "हो, block करा."), ("mr", "हो ना."),
        ("mr", "चालेल."), ("mr", "हो, करून टाका."), ("mr", "हो, बंद करा."),
        ("pa", "ਹਾਂ ਜੀ।"), ("pa", "ਹਾਂ, ਕਰ ਦਿਓ।"), ("pa", "ਠੀਕ ਹੈ।"), ("pa", "हाँ जी।"),
        ("ta", "ஆமாம்."), ("ta", "ஆமா, பண்ணுங்க."), ("ta", "சரி."), ("ta", "ஆம், block செய்யுங்கள்."),
        ("ta", "ஆமாம், பிளாக் பண்ணுங்க."), ("ta", "Yes."),
        ("te", "అవును."), ("te", "అవునండి, చేయండి."), ("te", "సరే."), ("te", "అవును, block చేయండి."),
        ("bn", "হ্যাঁ।"), ("bn", "হ্যাঁ, করে দিন।"), ("bn", "ঠিক আছে।"), ("bn", "হ্যাঁ, block করুন।"),
        ("gu", "હા."), ("gu", "હા, કરી દો."), ("gu", "ઠીક છે."), ("gu", "હા, block કરો."),
        ("kn", "ಹೌದು."), ("kn", "ಹೌದು, ಮಾಡಿ."), ("kn", "ಸರಿ."), ("kn", "ಹೌದು, block ಮಾಡಿ."),
    ],
)  # fmt: skip
def test_a_native_yes_agrees(lang, said):
    assert reply(lang, said) is Reply.YES


@pytest.mark.parametrize(
    ("lang", "said"),
    [
        ("mr", "नाही."), ("mr", "नको, राहू दे."), ("mr", "नाही, राहू द्या."), ("mr", "block करू नका."),
        ("pa", "ਨਹੀਂ।"), ("pa", "ਨਾ ਕਰੋ।"), ("pa", "ਰਹਿਣ ਦਿਓ।"),
        ("ta", "வேண்டாம்."), ("ta", "இல்லை."), ("ta", "பண்ணாதீங்க."),
        ("te", "వద్దు."), ("te", "వద్దండి."), ("te", "చేయకండి."),
        ("bn", "না।"), ("bn", "করবেন না।"), ("bn", "না, থাক।"),
        ("gu", "ના."), ("gu", "ના કરો."), ("gu", "રહેવા દો."),
        ("kn", "ಬೇಡ."), ("kn", "ಮಾಡಬೇಡಿ."), ("kn", "ಇಲ್ಲ."),
    ],
)  # fmt: skip
def test_a_native_no_declines(lang, said):
    assert reply(lang, said) is Reply.NO


@pytest.mark.parametrize(
    ("lang", "said"),
    [
        # Go on, wait, a question, both at once, or a word we do not know: never a yes.
        ("mr", "हो, सांगा."), ("mr", "हो, पण आधी सांगा."), ("mr", "हो गया."), ("mr", "थांबा."),
        ("pa", "ਹਾਂ, ਦੱਸੋ।"), ("pa", "ਹਾਂ, ਇੱਕ ਮਿੰਟ।"),
        ("ta", "ஆமாம், சொல்லுங்க."), ("ta", "ஒரு நிமிஷம்."), ("ta", "ஆமாம், ஆனால் வேண்டாம்."),
        ("ta", "இல்லை, block பண்ணுங்க."), ("ta", "block பண்ணட்டுமா?"),
        ("ta", "ஆமாம், என் மனைவி card block பண்ணுங்க."),
        ("te", "అవును, చెప్పండి."), ("te", "ఒక్క నిమిషం."),
        ("bn", "হ্যাঁ, বলুন।"), ("bn", "আচ্ছা।"), ("bn", "না, block করুন।"),
        ("gu", "હા, બોલો."), ("gu", "એક મિનિટ."),
        ("kn", "ಹೌದು, ಹೇಳಿ."), ("kn", "ಒಂದು ನಿಮಿಷ."),
    ],
)  # fmt: skip
def test_anything_else_is_asked_again(lang, said):
    assert reply(lang, said) is Reply.UNCLEAR


@pytest.mark.parametrize(
    ("lang", "said", "action", "kwargs"),
    [
        ("ta", "ஆமாம், unblock பண்ணுங்க.", CardAction.BLOCK_TEMPORARY, {}),
        ("ta", "ஆமாம், அன்பிளாக் பண்ணுங்க.", CardAction.BLOCK_TEMPORARY, {}),
        ("ta", "ஆமாம், credit card.", CardAction.BLOCK_TEMPORARY, {}),
        ("kn", "ಹೌದು, ಕ್ರೆಡಿಟ್ ಕಾರ್ಡ್.", CardAction.BLOCK_TEMPORARY, {}),
        ("ta", "ஆமாம், நிரந்தரமாக block பண்ணுங்க.", CardAction.BLOCK_TEMPORARY, {}),
        ("bn", "হ্যাঁ, বন্ধ করুন।", CardAction.CHANNEL_ON, {"channel": CardChannel.ECOM}),
        ("gu", "હા, ચાલુ કરો.", CardAction.CHANNEL_OFF, {"channel": CardChannel.ECOM}),
        ("te", "అవును, ATM.", CardAction.CHANNEL_OFF, {"channel": CardChannel.ECOM}),
        ("pa", "ਹਾਂ, block ਕਰ ਦਿਓ।", CardAction.UNBLOCK, {}),
    ],
)
def test_a_yes_that_names_another_card_or_action_never_runs_this_one(lang, said, action, kwargs):
    assert reply(lang, said, action, **kwargs) is Reply.OTHER


def test_a_language_counts_only_while_the_call_is_in_it():
    """ "हो" is yes in Marathi; in Hindi it is part of "हो गया"."""
    assert reply("mr", "हो") is Reply.YES
    assert reply("hi", "हो") is Reply.UNCLEAR
    assert reply("hi", "ஆமாம்") is Reply.UNCLEAR


@pytest.mark.parametrize(
    "said",
    ["வேற எதுவும் வேண்டாம், நன்றி.", "இல்லை.", "వద్దు, ధన్యవాదాలు.", "অন্য কিছু না, ধন্যবাদ।",
     "ના, આભાર.", "ಸಾಕು, ಧನ್ಯವಾದಗಳು.",
     "ਨਹੀਂ, ਬੱਸ।", "नाही, एवढंच.", "அவ்வளவுதான்.", "Card வேலை முடிஞ்சது, அவ்வளவுதான்.",
     "না, card-এর ব্যাপারটা হয়ে গেছে, আর কিছু না।"],
)  # fmt: skip
def test_a_native_goodbye_may_end_the_call(said):
    assert caller_is_done(said)


@pytest.mark.parametrize(
    "said",
    ["இல்லை, என் debit card வேலை செய்யவில்லை.", "இல்லை, எனக்கு இன்னொரு கேள்வி இருக்கு கேட்கலாமா",
     "ఒక సంవత్సరం వడ్డీ రేటు ఎంత?", "আমার আরেকটা প্রশ্ন আছে।",
     "நன்றி, என் பேலன்ஸ் எவ்வளவு?", "ধন্যবাদ, আর আমার লোন কত বাকি?", "આભાર, અને મારું ખાતાનું બેલેન્સ?",
     "ధన్యవాదాలు, నా లోన్ ఎంత ఉంది?"],
)  # fmt: skip
def test_a_native_question_never_ends_the_call(said):
    assert not caller_is_done(said)


@pytest.mark.parametrize(
    ("lang", "said", "wanted"),
    [
        ("ta", "ஒரு அதிகாரியிடம் பேச வேண்டும்.", True),
        ("ta", "ஆமாம்.", True),  # to "shall I connect you?"
        ("ta", "FD வட்டி விகிதம் என்ன?", False),
        ("te", "ఎవరితోనైనా మాట్లాడాలి.", True),
        ("bn", "একজন মানুষের সঙ্গে কথা বলতে চাই।", True),
        ("gu", "FD નો rate શું છે?", False),
        ("kn", "ಅಧಿಕಾರಿ ಜೊತೆ ಮಾತಾಡಬೇಕು.", True),
        ("mr", "मला माणसाशी बोलायचं आहे.", True),
        ("pa", "ਕਿਸੇ ਬੰਦੇ ਨਾਲ ਗੱਲ ਕਰਵਾਓ।", True),
    ],
)
def test_a_person_is_offered_in_any_language(lang, said, wanted):
    assert caller_wants_a_person(said, f"{lang}-IN") is wanted


def test_which_way_a_native_reply_leans():
    assert classify_text("சரி") is Reply.YES
    assert classify_text("না") is Reply.NO


# A yes with a doubt, a question, another card or another day in it. None may run the action.
NOT_A_YES = [
    ("mr", "हो, पण आत्ता नको"),
    ("mr", "हो का?"),
    ("mr", "नाही, credit card"),
    ("mr", "हो, credit card block करा"),
    ("mr", "हो म्हणजे काय?"),
    ("ta", "ஆமாம் ஆனா இப்போ வேண்டாம்"),
    ("ta", "ஆமாவா?"),
    ("ta", "சரி, ஆனா credit card"),
    ("ta", "சரி இல்லை"),
    ("ta", "ஆமாம், என்ன ஆகும்?"),
    ("ta", "unblock பண்ணுங்க"),
    ("te", "అవును కానీ ఇప్పుడు వద్దు"),
    ("te", "అవునా?"),
    ("te", "సరే, credit card ది చేయండి"),
    ("te", "సరే కాదు"),
    ("te", "permanent గా block చేయండి"),
    ("bn", "হ্যাঁ কিন্তু এখন না"),
    ("bn", "হ্যাঁ? কী বললেন?"),
    ("bn", "ঠিক আছে, কাল করবেন"),
    ("bn", "ঠিক না"),
    ("bn", "হ্যাঁ, credit card-টা"),
    ("gu", "હા, પણ હમણાં નહીં"),
    ("gu", "હા? શું?"),
    ("gu", "ઠીક છે, પછી કરજો"),
    ("gu", "હા, મારો ભાઈ કહે છે"),
    ("kn", "ಹೌದು, ಆದರೆ ಈಗ ಬೇಡ"),
    ("kn", "ಹೌದಾ?"),
    ("kn", "ಸರಿ ಇಲ್ಲ"),
    ("kn", "ಸರಿ, ನಾಳೆ ಮಾಡಿ"),
    ("pa", "ਹਾਂ ਪਰ ਹੁਣ ਨਹੀਂ"),
    ("pa", "ਹਾਂ? ਕੀ ਕਿਹਾ?"),
    ("pa", "ਠੀਕ ਹੈ, ਕੱਲ੍ਹ ਕਰਨਾ"),
    ("pa", "ਹਾਂ, credit card"),
    ("ta", "ஆமாம் 1234"),
]


@pytest.mark.parametrize(("lang", "said"), NOT_A_YES)
def test_a_native_yes_with_anything_else_in_it_never_runs_the_action(lang, said):
    evidence = TurnEvidence(last_user_transcript=said, detected_language=f"{lang}-IN")
    reply = classify_reply(
        evidence, action=CardAction.BLOCK_TEMPORARY, kind=CardKind.DEBIT, last4="4761"
    )
    assert reply is not Reply.YES


# What speech-to-text wrote for a spoken yes and no on 8 kHz phone audio (29 Dec 2026). The
# Gujarati "હા" was lost and "કરી દો" (do it) was left, which is still a yes to a read-back.
@pytest.mark.parametrize(
    ("lang", "yes", "no"),
    [
        ("mr", "हो, करा.", "नको, राहू द्या."),
        ("pa", "ਹਾਂ ਜੀ, ਕਰ ਦਿਓ।", "ਨਹੀਂ, ਰਹਿਣ ਦਿਓ।"),
        ("ta", "ஆமாம், பண்ணுங்க.", "வேண்டாம், விடுங்க."),
        ("te", "అవును చేయండి.", "వద్దు, వదిలేయండి."),
        ("bn", "হ্যাঁ, করে দিন।", "না, থাক।"),
        ("gu", "કરી દો.", "ના, રહેવા દો."),
        ("kn", "ಹೌದು, ಮಾಡಿ.", "ಬೇಡ ಬಿಡಿ."),
    ],
)
def test_a_spoken_yes_and_no_as_they_were_heard(lang: str, yes: str, no: str) -> None:
    def reply(text: str) -> Reply:
        heard = TurnEvidence(last_user_transcript=text, detected_language=f"{lang}-IN")
        return classify_reply(
            heard, action=CardAction.BLOCK_TEMPORARY, kind=CardKind.DEBIT, last4="4761"
        )

    assert reply(yes) is Reply.YES
    assert reply(no) is Reply.NO
