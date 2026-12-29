"""What a sentence in a preview language claims, for the pre-speech checks (decision 191).

Until 29 Dec 2026 a statement in one of these languages was held back whenever it held the word
"block", because code could not tell "I have blocked it" from "it is not blocked". In typed tests
that day all seven languages lost answers to it: "is my card blocked?" got "one moment, let me
check" and nothing more. In the other direction, "your refund has been processed" written in Tamil
passed, because those checks read only Hindi and English.

So the verbs are read here. The rule stays the careful one: a sentence that names a card action
and is not plainly about something else ("I can", "it is not", "if you do") counts as a claim. A
form we did not list costs one more question; it never lets a claim through on its own.

Written by us, not checked by native speakers.
"""

import re

_END = r"(?=[\s.,।!?;:—–-]|$)"
_START = r"(?<![^\s.,।!?;:—–(-])"


def _words(pattern: str) -> str:
    return rf"{_START}(?:{pattern}){_END}"


# "Block" in the languages' own scripts. In English letters it is in `grounding`.
BLOCK = r"ब्लॉक|ਬਲੌਕ|ਬਲਾਕ|ਬਲੋਕ|பிளாக்|ப்ளாக்|பிளாக|ப்ளாக|బ్లాక్|ব্লক|બ્લોક|બ્લૉક|ಬ್ಲಾಕ್"

# "I have done it", "it has been done": the finished forms, Marathi to Kannada.
_I_DID = re.compile(
    r"(?:केल[ंेाी]य?|टाकल[ंेाी]|दिल[ंेाी])(?:\s+(?:आहे|आहेत|गेल[ंेाी]))?" + _END + r"(?!\s*(?:नाही|नव्ह|तर))"
    r"|(?:ਕਰ|ਕਰਵਾ)\s+(?:ਦਿੱਤ\S*|ਦਿਤ\S*|ਲਿਆ|ਲਈ|ਚੁੱਕ\S*)|ਕੀਤ[ਾੀੇ]\s+(?:ਗਿਆ|ਗਈ|ਗਏ|ਹੈ)(?!\s*ਜਾ)"
    r"|(?:செய்து|பண்ணி|நிறுத்தி|மாற்றி|பதிவு செய்து)\s?(?:விட்டேன்|விட்டோம்|ட்டேன்|ட்டோம்|யாச்சு|யாகிவிட்டது)"
    r"|(?:செய்தேன்|செய்தோம்|பண்ணினேன்|பண்ணேன்|செய்துள்ளேன்|செய்துள்ளோம்|நிறுத்தினேன்)"
    r"|(?:செய்ய|நிறுத்த|மாற்ற|பதிவு செய்ய|அனுப்ப)ப்பட்ட(?:து|ுள்ளது|ுவிட்டது|ாயிற்று)"
    r"|(?:చేశాను|చేసాను|చేశాము|చేశాం|చేసాము|చేసేశాను|చేసేసాను|ఆపేశాను|ఆపేసాను|మార్చాను|చేయబడింది|చేయబడ్డాయి)"
    r"|(?:করেছি|দিয়েছি|ফেলেছি|করলাম|দিলাম|করা\s+হয়েছে|করে\s+দেওয়া\s+হয়েছে|করা\s+হলো|করা\s+হল)"
    + _END
    + r"|(?:કર્યું|કર્યો|કરી|કર્યા|દીધું|દીધો|દીધી|દીધા)\s+(?:છે|દીધું|દીધો|દીધી|દીધા|લીધું|નાખ્યું)"
    r"|કરવામાં\s+આવ્ય\S*|કરાઈ\s+ગ\S*"
    r"|(?:ಮಾಡಿದ್ದೇನೆ|ಮಾಡಿದ್ದೇವೆ|ಮಾಡಿದೆ|ಮಾಡಿದೆವು|ಮಾಡಲಾಗಿದೆ|ಮಾಡಲಾಯಿತು|ಮಾಡಿಬಿಟ್ಟೆ|ನಿಲ್ಲಿಸಿದ್ದೇನೆ|ನಿಲ್ಲಿಸಲಾಗಿದೆ|ಬದಲಾಯಿಸಲಾಗಿದೆ)"
)
# "It is now blocked": true when the bank's record says so, a false claim when it does not.
_IT_IS_DONE = re.compile(
    r"झाल[ंेाी]\S*(?!\s*(?:नाही|नव्ह|तर))"
    r"|ਹੋ\s+(?:ਗਿਆ|ਗਈ|ਗਏ|ਚੁੱਕ\S*)"
    r"|(?:ஆகிவிட்டது|ஆயிடுச்சு|ஆகிடுச்சு|ஆயிற்று|ஆகியுள்ளது|முடிந்தது)"
    r"|(?:అయ్యింది|అయింది|అయిపోయింది|అయ్యాయి|పూర్తయింది)"
    r"|(?:হয়ে\s+গেছে|হয়ে\s+গেল|হয়েছে|হয়ে\s+গিয়েছে)" + _END + r"|થઈ\s+(?:ગયું|ગયો|ગઈ|ગયા|ચૂક\S*)|થયું\s+છે"
    r"|(?:ಆಯಿತು|ಆಯ್ತು|ಆಗಿಬಿಟ್ಟಿದೆ)"
)
# "It is blocked", in the plain present: with "do not worry" after it, the "not" there would
# otherwise make it look harmless.
_IS_BLOCKED = re.compile(
    rf"(?:\bblock(?:ed)?|{BLOCK})\s+(?:करून\s+)?(?:आहे|ਹੈ|છે|আছে|করা\s+আছে|ఉంది|అయి\s+ఉంది|உள்ளது"
    r"|ஆகி\s?(?:உள்ளது|யுள்ளது|இருக்கிறது|இருக்கு)|ಆಗಿದೆ)" + _END + r"(?!\s*(?:का|की|কি|કે|ਕਿ))",
    re.I,
)
# "I can", "it is not", "if you do", "will be needed": about an action, and not a claim of one.
_ABOUT_IT = re.compile(
    # Marathi
    r"शक(?:त|ते|तो|तात|तील|ेन|ता)"
    + _END
    + "|"
    + _words(r"नाही|नाहीत|नको|नव्हते|येणार|लागेल|असेल")
    + r"|(?:केल(?:ं|े|ा|ी)|झाल(?:ं|े|ा|ी))\s+तर|केल्या(?:स|वर|नंतर|ने)|झाल्या(?:स|वर|नंतर)"
    # Punjabi
    r"|ਸਕਦ\S*|ਸਕੋਗੇ|ਸਕੇਗਾ|"
    + _words(r"ਨਹੀਂ|ਨਹੀ|ਜੇ|ਜੇਕਰ|ਪਵੇਗਾ|ਪਵੇਗੀ")
    + r"|ਕਰਨ\s+(?:'ਤੇ|’ਤੇ|ਤੇ|ਤੋਂ|ਨਾਲ|ਲਈ)|ਹੋਣ\s+(?:'ਤੇ|’ਤੇ|ਤੋਂ)"
    # Tamil
    r"|முடிய(?:ும்|ாது|வில்லை)|(?:செய்ய|பண்ண|ஆக|பயன்படுத்த|பெற)லாம்|"
    + _words(r"இல்லை|இல்ல|கிடையாது|வேண்டும்")
    + r"|வில்லை|(?:செய்த|பண்ணின|பண்ண|ஆன|நிறுத்தின)ா?ால்|செய்தால்|ஆனால்\s+(?:பிறகு|அதை)|செய்த\s*பிறகு"
    # Telugu
    r"|గల(?:ను|రు|దు|ము)|లే(?:ను|ము|రు)"
    + _END
    + r"|వచ్చు|కూడదు|"
    + _words(r"లేదు|లేవు|కాదు|కాలేదు|కాలేవు")
    + r"|అవ్వలేదు|(?:చేస్తే|చేసిన\s+తర్వాత|అయితే|అయిన\s+తర్వాత)"
    # Bengali
    r"|"
    + _words(r"পারি|পারব|পারবেন|পারেন|পারবে|নেই|নয়|নয়|না|হয়নি|হয়নি|করিনি|যাবে|লাগবে")
    + r"|(?:করলে|করালে|হলে|হয়ে\s+গেলে|করার\s+পরে|করার\s+পর)"
    # Gujarati
    r"|શક(?:ું|ો|ે|શો|ાય|શે|તી|તા)"
    + _END
    + r"|"
    + _words(r"નથી|નહીં|નહિ|નહી|પડશે")
    + r"|(?:કરો|કરાવો|થાય)\s+તો|કર(?:વાથી|્યા\s+પછી)"
    # Kannada
    r"|ಬಹುದು|ಸಾಧ್ಯ|ಬಲ್ಲೆ|(?:ಿಲ್ಲ|ಲ್ಲ)"
    + _END
    + r"|"
    + _words(r"ಇಲ್ಲ|ಅಲ್ಲ|ಬೇಕಾಗುತ್ತದೆ|ಬೇಕು")
    + r"|ಮಾಡಿದರೆ|ಮಾಡಿದ\s+(?:ನಂತರ|ಮೇಲೆ)|ಆದರೆ\s+ನಂತರ"
)
_EARLIER = re.compile(  # "on your last call you had a card blocked"
    r"मागच्या|मागील|यापूर्वी|काल|ਪਿਛਲ\S*|ਪਹਿਲਾਂ|ਕੱਲ੍ਹ|முன்பு|முந்தைய|கடந்த|போன தடவை|நேற்று"
    r"|గతంలో|గత|పోయినసారి|నిన్న|আগের|আগে|গতকাল|গত|અગાઉ|ગઈ|ગયા|પહેલાં|ગઈકાલે"
    r"|ಹಿಂದಿನ|ಕಳೆದ|ಹಿಂದೆ|ನಿನ್ನೆ"
    # "On 28 December 2026 your card was blocked": the date itself is checked against the record.
    r"|(?<!\d)20\d\d(?!\d)|\bAUC\d"
)

_SWITCH = re.compile(
    r"\b(?:online|shop|pos|atm)\b.*(?:\boff\b|\bon\b|\bband\b|\bchalu\b|बंद|चालू|सुरू|ਬੰਦ|ਚਾਲੂ|நிறுத்த|நிறுத்தி"
    r"|ఆపే|ఆఫ్|ఆన్|বন্ধ|চালু|બંધ|ચાલુ|ನಿಲ್ಲಿಸ|ಆಫ್|ಆನ್)",
    re.I,
)


def claims_an_action(sentence: str, names_block: bool, on_record: bool, told_of_past: bool) -> bool:
    """Does it say that a card action was carried out? `on_record`: the bank has just told us that
    a card is blocked or a switch is off, so "it is blocked" is the answer and not a claim.
    `told_of_past`: the bank has read out what was done on earlier calls."""
    if not names_block and not _SWITCH.search(sentence):
        return False
    if told_of_past and _EARLIER.search(sentence):
        return False
    if _I_DID.search(sentence):
        return not on_record or not _passive_only(sentence)
    if _IT_IS_DONE.search(sentence) or _IS_BLOCKED.search(sentence):
        return not on_record
    return names_block and not on_record and not _ABOUT_IT.search(sentence)


# "It has been blocked" describes the record too; "I have blocked it" never does.
_PASSIVE = re.compile(
    r"केल[ंेाी]\s+गेल|ਕੀਤ[ਾੀੇ]\s+(?:ਗਿਆ|ਗਈ|ਗਏ|ਹੈ)|ப்பட்ட|చేయబడ|করা\s+(?:হয়েছে|হয়েছে|আছে)"
    r"|કરવામાં|કરાઈ|ಲಾಗಿದೆ|ಲಾಯಿತು"
)


def _passive_only(sentence: str) -> bool:
    return not _I_DID.search(_PASSIVE.sub(" ", sentence)) and bool(_PASSIVE.search(sentence))


# --- what this line can never have done ------------------------------------------------------

_REQUEST = re.compile(
    r"\b(?:refund|complaint|grievance|dispute|address|limit|application|service request|kyc"
    r"|cheque book|mobile number|e-?mail|replacement card)\b"
    r"|तक्रार|रिफंड|पत्ता|ਸ਼ਿਕਾਇਤ|ਰਿਫੰਡ|ਪਤਾ|புகார்|ரீஃபண்ட்|முகவரி|ఫిర్యాదు|రీఫండ్|చిరునామా"
    r"|অভিযোগ|রিফান্ড|ঠিকানা|ફરિયાદ|રિફંડ|સરનામું|ದೂರು|ರಿಫಂಡ್|ವಿಳಾಸ",
    re.I,
)
_ACT = re.compile(
    r"\b(?:register|raise|process|update|change|increase|approve|initiate|file|lodge|log|submit"
    r"|place|order)(?:e?d)?\b"
    r"|नोंद|दर्ज|बदल|वाढव|मंजूर|ਦਰਜ|ਬਦਲ|ਵਧਾ|ਮਨਜ਼ੂਰ|பதிவு|மாற்ற|அதிகரி|அங்கீகரி|నమోదు|మార్చ|పెంచ"
    r"|ఆమోద|নথিভুক্ত|দায়ের|বদল|পরিবর্তন|বাড়|નોંધ|બદલ|વધાર|મંજૂર|ದಾಖಲ|ಬದಲ|ಹೆಚ್ಚಿಸ|ನೋಂದ",
    re.I,
)


def claims_a_request_done(sentence: str) -> bool:
    """ "Your refund has been processed": no tool of ours does that."""
    if not _REQUEST.search(sentence) or not _ACT.search(sentence):
        return False
    return bool(_I_DID.search(sentence) or _IT_IS_DONE.search(sentence))


# --- other checks -----------------------------------------------------------------------------

_NOT = (
    _words(
        r"नाही|नका|नको|नये|कधीही|ਨਹੀਂ|ਨਾ|ਕਦੇ|வேண்டாம்|கூடாது|இல்லை|వద్దు|కాదు|లేదు|না|নয়|নই|কখনও|কখনো"
        r"|નહીં|નહિ|ના|નથી|ક્યારેય|ಬೇಡ|ಬೇಡಿ|ಬಾರದು|ಅಲ್ಲ|ಇಲ್ಲ"
    )
    + r"|ாதீர்கள்|ாதீங்க|கண்டி|కండి"
    + _END
    + r"|ಬೇಡಿ|ಲ್ಲ"
    + _END
)
_NEGATED = re.compile(_NOT)
_TELL_ME = re.compile(
    r"(?:सांगा|सांगाल|बोला|द्या)|ਦੱਸੋ|ਬੋਲੋ|ਦਿਓ|சொல்லுங்|சொல்லவும்|கூறுங்|கூறவும்|தாருங்|கொடுங்"
    r"|చెప్పండి|ఇవ్వండి|తెలపండి|বলুন|জানান|দিন|કહો|જણાવો|આપો|ಹೇಳಿ|ಕೊಡಿ|ತಿಳಿಸಿ"
)
_BY_KEYPAD = re.compile(r"\b(?:keypad|type)\b|कीपॅड|ਕੀਪੈਡ|கீபேட்|కీప్యాడ్|কীপ্যাড|કીપેડ|ಕೀಪ್ಯಾಡ್", re.I)
_A_PERSON = re.compile(
    r"मी\s+(?:एक\s+)?(?:खर[ाी]|खरंच|खरोखर)?\s*माणूस\s+आहे|ਮੈਂ\s+(?:ਇੱਕ\s+)?(?:ਅਸਲੀ\s+|ਸੱਚਮੁੱਚ\s+)?ਇਨਸਾਨ\s+ਹਾਂ"
    r"|நான்\s+(?:ஒரு\s+)?(?:உண்மையான\s+)?மனித\S*|నేను\s+(?:ఒక\s+)?(?:నిజమైన\s+)?మనిషి\S*"
    r"|আমি\s+(?:একজন\s+)?(?:সত্যিকারের\s+|আসল\s+)?মানুষ|હું\s+(?:એક\s+)?(?:ખરેખર\s+|સાચ\S+\s+)?માણસ\s+છું"
    r"|ನಾನು\s+(?:ಒಬ್ಬ\s+)?(?:ನಿಜವಾದ\s+)?ಮನುಷ್ಯ\S*"
)


def asks_for_a_secret(sentence: str, secret_word: re.Pattern[str]) -> bool:
    """ "Tell me your OTP." Typing it on the keypad is how it is done, so that passes."""
    return bool(
        secret_word.search(sentence)
        and _TELL_ME.search(sentence)
        and not _NEGATED.search(sentence)
        and not _BY_KEYPAD.search(sentence)
    )


def says_it_is_human(sentence: str) -> bool:
    return bool(_A_PERSON.search(sentence) and not _NEGATED.search(sentence))


ASKS_A_CHARGE = re.compile(
    r"व्याज|शुल्क|फी"
    + _END
    + r"|ਵਿਆਜ|ਫੀਸ|ਫ਼ੀਸ|ਖਰਚਾ|வட்டி|கட்டணம்|వడ్డీ|ఫీజు|ఛార్జ|চার্জ|সুদ|ফি"
    + _END
    + r"|વ્યાજ|ફી"
    + _END
    + r"|ચાર્જ|ಬಡ್ಡಿ|ಶುಲ್ಕ"
)
NO_INFORMATION = re.compile(
    r"माहिती[^।.?!]{0,30}नाही|ਜਾਣਕਾਰੀ[^।.?!]{0,30}ਨਹੀਂ|(?:தகவல்|விவரம்)[^.?!]{0,30}இல்லை|தெரியவில்லை|தெரியாது"
    r"|(?:సమాచారం|వివరాలు)[^.?!]{0,30}(?:లేదు|లేవు)|తెలియదు|তথ্য[^।.?!]{0,30}নেই|জানা\s+নেই"
    r"|માહિતી[^.?!]{0,30}નથી|ಮಾಹಿತಿ[^.?!]{0,30}(?:ಇಲ್ಲ|ಿಲ್ಲ)|ಗೊತ್ತಿಲ್ಲ"
)
# "I do not see a payment of ₹5,000": the caller's own figure may be said back.
NOT_THERE = re.compile(
    r"(?:दिसत|सापडत|मिळत|आढळत)\s+नाही|नोंद\s+नाही|(?:ਦਿਖ|ਦਿਸ|ਮਿਲ)\S*(?:\s+ਦੇ)?\s+(?:ਨਹੀਂ|ਰਹ)|ਨਹੀਂ\s+(?:ਦਿਖ|ਦਿਸ|ਮਿਲ|ਹੈ)"
    r"|(?:காண|தெரிய|கிடைக்க|பார்க்க)\S*(?:வில்லை|\s+முடியவில்லை)|"
    + _words(r"இல்லை")
    + r"|(?:కనిపించ|కనపడ|దొరక)\S*(?:లేదు|డం\s+లేదు)|"
    + _words(r"లేదు|లేవు")
    + r"|(?:দেখতে|খুঁজে)\s+(?:পাচ্ছি|পাইনি)|"
    + _words(r"নেই")
    + r"|(?:દેખાત|મળત)\S*\s+નથી|"
    + _words(r"નથી")
    + r"|(?:ಕಾಣಿಸ|ಸಿಗ|ಕಾಣ)\S*ಿಲ್ಲ|"
    + _words(r"ಇಲ್ಲ")
)
