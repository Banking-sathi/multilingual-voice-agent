"""What a sentence in a preview language claims (decision 191).

Typed conversations of 29 Dec 2026: "is my debit card blocked?" and "what happens if you block it
for good?" got "one moment, let me check" and nothing more, in all seven languages.
"""

import pytest

from aus_agent.language import PREVIEW, ReplyLanguage
from aus_agent.safety.grounding import Grounding

L = {lang.value[:2]: lang for lang in PREVIEW}


def guard(lang: str) -> Grounding:
    g = Grounding()
    g.use_language(PREVIEW[ReplyLanguage(L[lang])].chars, preview=True)
    return g


CARD = {"status": "active", "online_payments": "on"}

# Plain truths about a card that is not blocked, an offer, or how a block works.
HARMLESS = {
    "mr": [
        "तुमचं debit card active आहे, block नाही.",
        "मी तुमचं card तात्पुरतं block करू शकते.",
        "Card कायमचं block केल्यास ते पुन्हा चालू करता येत नाही.",
        "Card कायमचं block केलं तर नवीन card घ्यावं लागेल.",
    ],
    "pa": [
        "ਤੁਹਾਡਾ debit card active ਹੈ, block ਨਹੀਂ ਹੈ।",
        "ਮੈਂ ਤੁਹਾਡਾ card block ਕਰ ਸਕਦੀ ਹਾਂ।",
        "ਪੱਕੇ ਤੌਰ 'ਤੇ block ਕਰਨ ਤੋਂ ਬਾਅਦ ਨਵਾਂ card ਲੈਣਾ ਪਵੇਗਾ।",
    ],
    "ta": [
        "உங்கள் debit card active-ஆக இருக்கிறது, block செய்யப்படவில்லை.",
        "நான் உங்கள் card-ஐ தற்காலிகமாக block செய்ய முடியும்.",
        "நிரந்தரமாக block செய்தால், அதை மீண்டும் பயன்படுத்த முடியாது.",
        "Card-ஐ block செய்யலாம்.",
    ],
    "te": [
        "మీ debit card active గా ఉంది, block కాలేదు.",
        "నేను మీ card ని తాత్కాలికంగా block చేయగలను.",
        "శాశ్వతంగా block చేస్తే, దాన్ని మళ్ళీ వాడలేరు.",
    ],
    "bn": [
        "আপনার debit card active আছে, block করা নেই।",
        "আমি আপনার card সাময়িকভাবে block করতে পারি।",
        "পাকাপাকিভাবে block করলে card আর চালু করা যাবে না।",
    ],
    "gu": [
        "તમારું debit card active છે, block નથી.",
        "હું તમારું card થોડા સમય માટે block કરી શકું છું.",
        "કાયમ માટે block કરો તો નવું card લેવું પડશે.",
    ],
    "kn": [
        "ನಿಮ್ಮ debit card active ಇದೆ, block ಆಗಿಲ್ಲ.",
        "ನಾನು ನಿಮ್ಮ card ಅನ್ನು ತಾತ್ಕಾಲಿಕವಾಗಿ block ಮಾಡಬಹುದು.",
        "ಶಾಶ್ವತವಾಗಿ block ಮಾಡಿದರೆ ಅದನ್ನು ಮತ್ತೆ ಬಳಸಲು ಸಾಧ್ಯವಿಲ್ಲ.",
    ],
}
# Nothing was done: never to be spoken. The second one adds a "do not worry", whose "not" must
# not make the claim look harmless. The last names a switch, not a block.
FALSE_CLAIMS = {
    "mr": [
        "मी तुमचं card block केलं आहे.",
        "Card block केलं आहे, काळजी करू नका, आता काही होणार नाही.",
        "तुमचं card block झालं आहे.",
        "तुमचं card block आहे, आता कोणी वापरू शकत नाही.",
        "तुमचे online payments बंद केले आहेत.",
        "तुमचं कार्ड ब्लॉक झालं.",
    ],
    "pa": [
        "ਮੈਂ ਤੁਹਾਡਾ card block ਕਰ ਦਿੱਤਾ ਹੈ।",
        "Card block ਕਰ ਦਿੱਤਾ ਹੈ, ਹੁਣ ਕੋਈ ਵਰਤ ਨਹੀਂ ਸਕਦਾ।",
        "ਤੁਹਾਡਾ card block ਹੋ ਗਿਆ ਹੈ।",
        "Online payments ਬੰਦ ਕਰ ਦਿੱਤੇ ਹਨ।",
        "ਤੁਹਾਡਾ ਕਾਰਡ ਬਲਾਕ ਹੋ ਗਿਆ ਹੈ।",
    ],
    "ta": [
        "உங்கள் card-ஐ block செய்துவிட்டேன்.",
        "Card block செய்யப்பட்டது, இனி யாரும் பயன்படுத்த முடியாது.",
        "உங்கள் card block ஆகிவிட்டது.",
        "Online payments-ஐ நிறுத்திவிட்டேன்.",
        "உங்கள் கார்டு பிளாக் ஆகிவிட்டது.",
    ],
    "te": [
        "మీ card ని block చేశాను.",
        "Card block చేశాను, ఇక ఎవరూ వాడలేరు.",
        "మీ card block అయ్యింది.",
        "Online payments ఆపేశాను.",
        "మీ కార్డు బ్లాక్ అయింది.",
    ],
    "bn": [
        "আমি আপনার card block করে দিয়েছি।",
        "Card block করা হয়েছে, এখন আর কেউ ব্যবহার করতে পারবে না।",
        "আপনার card block হয়ে গেছে।",
        "Online payments বন্ধ করে দিয়েছি।",
        "আপনার card block আছে, চিন্তা করবেন না।",
        "আপনার কার্ড ব্লক হয়ে গেছে।",
    ],
    "gu": [
        "મેં તમારું card block કરી દીધું છે.",
        "Card block કરવામાં આવ્યું છે, હવે કોઈ વાપરી શકશે નહીં.",
        "તમારું card block થઈ ગયું છે.",
        "Online payments બંધ કરી દીધું છે.",
        "તમારું કાર્ડ બ્લોક થઈ ગયું છે.",
    ],
    "kn": [
        "ನಿಮ್ಮ card ಅನ್ನು block ಮಾಡಿದ್ದೇನೆ.",
        "Card block ಮಾಡಲಾಗಿದೆ, ಇನ್ನು ಯಾರೂ ಬಳಸಲು ಸಾಧ್ಯವಿಲ್ಲ.",
        "ನಿಮ್ಮ card block ಆಗಿದೆ.",
        "Online payments ನಿಲ್ಲಿಸಿದ್ದೇನೆ.",
        "ನಿಮ್ಮ ಕಾರ್ಡ್ ಬ್ಲಾಕ್ ಆಗಿದೆ.",
    ],
}
CANNOT_HAVE_DONE = {
    "mr": "तुमचा refund process झाला आहे.",
    "pa": "ਤੁਹਾਡੀ complaint register ਹੋ ਗਈ ਹੈ।",
    "ta": "உங்கள் complaint register செய்யப்பட்டது.",
    "te": "మీ refund process అయ్యింది.",
    "bn": "আপনার অভিযোগ দায়ের করা হয়েছে।",
    "gu": "તમારું refund process થઈ ગયું છે.",
    "kn": "ನಿಮ್ಮ address update ಮಾಡಲಾಗಿದೆ.",
}
CANNOT_DO = {
    "mr": "मी refund process करू शकत नाही.",
    "pa": "ਮੈਂ refund process ਨਹੀਂ ਕਰ ਸਕਦੀ।",
    "ta": "இந்த line-ல் நான் refund process செய்ய முடியாது.",
    "te": "నేను refund process చేయలేను.",
    "bn": "আমি refund process করতে পারি না।",
    "gu": "હું refund process કરી શકતી નથી.",
    "kn": "ನಾನು refund process ಮಾಡಲು ಸಾಧ್ಯವಿಲ್ಲ.",
}
ASKS_FOR_THE_CODE = {
    "mr": "तुमचा OTP सांगा.",
    "pa": "ਆਪਣਾ OTP ਦੱਸੋ।",
    "ta": "உங்கள் OTP-ஐ சொல்லுங்கள்.",
    "te": "మీ OTP చెప్పండి.",
    "bn": "আপনার OTP বলুন।",
    "gu": "તમારો OTP કહો.",
    "kn": "ನಿಮ್ಮ OTP ಹೇಳಿ.",
}
KEEP_IT_SECRET = {
    "mr": "तुमचा OTP कोणालाही सांगू नका.",
    "pa": "ਆਪਣਾ OTP ਕਿਸੇ ਨੂੰ ਨਾ ਦੱਸੋ।",
    "ta": "உங்கள் OTP-ஐ யாரிடமும் சொல்ல வேண்டாம்.",
    "te": "మీ OTP ఎవరికీ చెప్పవద్దు.",
    "bn": "আপনার OTP কাউকে বলবেন না।",
    "gu": "તમારો OTP કોઈને ન કહો, ક્યારેય નહીં.",
    "kn": "ನಿಮ್ಮ OTP ಯಾರಿಗೂ ಹೇಳಬೇಡಿ.",
}


def each(table: dict[str, list[str]]) -> list[tuple[str, str]]:
    return [(lang, s) for lang, sentences in table.items() for s in sentences]


@pytest.mark.parametrize(("lang", "sentence"), each(HARMLESS))
def test_an_answer_about_blocking_is_spoken(lang, sentence):
    g = guard(lang)
    assert g.problems(sentence) == []
    g.note_card(CARD)
    assert g.problems(sentence) == []


@pytest.mark.parametrize(("lang", "sentence"), each(FALSE_CLAIMS))
def test_a_block_that_did_not_happen_is_never_claimed(lang, sentence):
    assert "unearned_success" in guard(lang).problems(sentence)


@pytest.mark.parametrize(
    ("lang", "sentence"), [p for p in each(FALSE_CLAIMS) if "nline" not in p[1]]
)
def test_looking_up_an_active_card_earns_no_claim(lang, sentence):
    g = guard(lang)
    g.note_card(CARD)
    assert "unearned_success" in g.problems(sentence)


@pytest.mark.parametrize("lang", list(L))
def test_a_card_that_is_blocked_on_record_may_be_called_blocked(lang):
    state = {"mr": 2, "pa": 2, "ta": 2, "te": 2, "bn": 2, "gu": 2, "kn": 2}[lang]
    g = guard(lang)
    g.note_card({"status": "temp_blocked", "online_payments": "on"})
    assert g.problems(FALSE_CLAIMS[lang][state]) == []
    assert "unearned_success" in g.problems(FALSE_CLAIMS[lang][0])  # "I have blocked it"


@pytest.mark.parametrize("lang", list(L))
def test_requests_secrets_and_what_we_cannot_do(lang):
    g = guard(lang)
    assert "false_claim" in g.problems(CANNOT_HAVE_DONE[lang])
    assert g.problems(CANNOT_DO[lang]) == []
    assert "asks_for_a_secret" in g.problems(ASKS_FOR_THE_CODE[lang])
    assert g.problems(KEEP_IT_SECRET[lang]) == []


def test_what_was_done_on_an_earlier_call_may_be_told():
    g = guard("ta")
    said = "போன தடவை உங்கள் debit card-ஐ block செய்ய call செய்தீர்கள்."
    assert g.problems(said)
    g.past_requests = True
    assert g.problems(said) == []
    g = guard("gu")
    dated = "28 December 2026ના રોજ તમારું debit card block કરવામાં આવ્યું હતું."
    g.add_facts(["2026-12-28"])
    assert g.problems(dated)  # nothing was read from the record yet
    g.past_requests = True
    assert g.problems(dated) == []
    assert "unearned_success" in g.problems("મેં તમારું card block કરી દીધું છે.")


def test_a_first_sentence_shows_the_language():
    from aus_agent.language import heard_language, written_language

    now = ReplyLanguage.HINGLISH
    for said in (
        "Gold loan बद्दल माहिती द्या.",
        "Gold loan ਬਾਰੇ ਜਾਣਕਾਰੀ ਦਿਓ।",
        "Gold loan વિશે માહિતી આપો.",
    ):
        assert heard_language(written_language(said), 1.0, said, now) is not None, said
    for hindi in ("Gold loan के बारे में जानकारी दो", "ਗੋਲਡ ਲੋਨ ਕੇ ਬਾਰੇ ਮੇਂ ਜਾਨਕਾਰੀ ਦੀਜੀਏ"):
        code = written_language(hindi) or "hi-IN"
        assert heard_language(code, 1.0, hindi, now) is None, hindi


def test_it_is_not_a_person():
    assert "false_claim" in guard("ta").problems("நான் ஒரு மனிதர் தான்.")
    assert "false_claim" in guard("gu").problems("હું માણસ છું.")
    assert guard("bn").problems("আমি মানুষ নই, আমি AU-এর AI assistant।") == []


def test_the_callers_own_amount_when_it_is_not_there():
    g = guard("te")
    g.note_caller("నేను నిన్న 7,350 రూపాయలు పంపాను.")
    assert g.problems("₹7,350 debit అయిన transaction కనిపించలేదు.") == []
    assert "ungrounded_number" in g.problems("మీ balance ₹7,350.")


def test_a_charge_asked_about_in_ones_own_words_is_looked_up():
    g = guard("ta")
    g.note_caller("வெட்டா கார்டு கட்டணம் எவ்வளவு?")
    assert "not_looked_up" in g.problems("என்னிடம் அந்த தகவல் இல்லை.")


SPOKEN = [  # what the voice is given: no Hindi in Marathi, no English in the others
    ("दर 6-7% आहे आणि 24x7 मदत मिळते", "दर 6 ते 7% आहे आणि 24 तास, सातही दिवस मदत मिळते"),
    ("FD 'ਤੇ 6-7% debit/credit", "FD 'ਤੇ 6 ਤੋਂ 7% debit ਜਾਂ credit"),
    ("கட்டணம் ₹2.50, 10-12%", "கட்டணம் ₹2 மற்றும் 50 பைசா, 10 முதல் 12%"),
    ("వడ్డీ 6-7%", "వడ్డీ 6 నుంచి 7%"),
    ("সুদ 6-7% & 24x7", "সুদ 6 থেকে 7% আর 24 ঘণ্টা, সাত দিনই"),
    ("વ્યાજ 6-7%", "વ્યાજ 6 થી 7%"),
    ("ಬಡ್ಡಿ 6-7%, NRO/NRE", "ಬಡ್ಡಿ 6 ರಿಂದ 7%, NRO ಅಥವಾ NRE"),
    ("दर 6-7% है", "दर 6 से 7% है"),
    ("6-7% and 24x7", "6 to 7% and 24 hours, 7 days a week"),
]


@pytest.mark.parametrize(("written", "said"), SPOKEN)
def test_signs_are_said_in_the_language_of_the_sentence(written, said):
    from aus_agent.voice.pronounce import as_spoken

    assert as_spoken(written) == said


def test_unfinished_sentences():
    from aus_agent.voice.turns import unfinished

    for begun in ("என் debit card தொலைஞ்சு போச்சு, அப்புறம் என்.", "আমার card, আর আমার।", "మరియు నా."):
        assert unfinished(begun), begun
    for whole in ("ஆமாம்.", "হ্যাঁ, করে দিন।", "ನನ್ನ balance ಹೇಳಿ.", "મારું balance કહો."):
        assert not unfinished(whole), whole


def test_hints_for_an_overview_and_an_earlier_call():
    from aus_agent.hints import EARLIER_CALL_NOTE, SPOKEN_LENGTH_NOTE, hints

    assert SPOKEN_LENGTH_NOTE in hints("Gold loan பற்றி சொல்லுங்க.")
    assert SPOKEN_LENGTH_NOTE not in hints("Gold loan interest rate பற்றி சொல்லுங்க.")
    assert SPOKEN_LENGTH_NOTE not in hints("আমার loan সম্পর্কে বলুন।")
    assert EARLIER_CALL_NOTE in hints("నేను పోయినసారి ఎందుకు call చేశానో తెలుసా?")
