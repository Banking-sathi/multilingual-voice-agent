"""Yes, no and "do it" in the seven preview languages, for the consent check (decision 135).

An allow list, like the Hindi and English ones in `confirmation.py`: a reply is agreement only
when every word in it is known here or there. A word we do not know is asked about again, so a
gap in these lists costs one more question and never runs an action.

A list counts only while the call is in its language. "हो" is "yes" in Marathi and part of
"हो गया" in Hindi, and speech-to-text can only write a language's own words once it listens in it.
"""

import re
import unicodedata
from dataclasses import dataclass


def nfc(text: str) -> str:
    """One spelling for letters Unicode writes two ways ("য়", "ਖ਼")."""
    return unicodedata.normalize("NFC", text)


def _set(text: str) -> frozenset[str]:
    return frozenset(nfc(text).split())


@dataclass(frozen=True)
class Words:
    clear: frozenset[str]  # a yes by itself
    soft: frozenset[str]  # "okay", "fine": a yes only with nothing else beside it
    do_it: frozenset[str]  # "do it", "go ahead"
    no: frozenset[str]
    neutral: frozenset[str]  # adds nothing to a yes and takes nothing from it
    person: str  # a pattern for someone to talk to: "person", "officer", "connect"


WORDS: dict[str, Words] = {
    "mr": Words(
        clear=_set("हो होय हं होना नक्की"),
        soft=_set("ठीक बरोबर चालेल बरं बर ओके"),
        do_it=_set("करा करून द्या टाका करूया"),
        no=_set("नाही नको नका नाय नकोय नाहीये राहू सोडा सोडून"),
        neutral=_set(
            "आहे ते ती तो हे ही हा माझे माझं माझा माझी कार्ड कार्डला कृपया प्लीज लगेच आता मला पाहिजे "
            "हवं हवे साठी धन्यवाद पुढे जा चला मॅडम सर ताई"
        ),
        person=r"टीम|माणूस|माणसा|व्यक्ती|कोणाशी|सहकार|जोडून",
    ),
    "pa": Words(
        clear=_set("ਹਾਂ ਹਾਂਜੀ ਹਾਂਜ਼ੀ ਬਿਲਕੁਲ ਜ਼ਰੂਰ ਪੱਕਾ ਆਹੋ"),
        soft=_set("ਠੀਕ ਸਹੀ ਜੀ ਓਕੇ"),
        do_it=_set("ਕਰੋ ਦਿਓ ਦਿਉ ਦੇਵੋ ਵਧੋ"),
        no=_set("ਨਹੀਂ ਨਹੀ ਨਾ ਮਤ ਨਾਹ ਰਹਿਣ ਛੱਡੋ ਛੱਡ"),
        neutral=_set("ਹੈ ਕਰ ਇਹ ਇਸ ਇਸਨੂੰ ਉਸਨੂੰ ਨੂੰ ਮੇਰਾ ਮੇਰੇ ਮੇਰੀ ਕਾਰਡ ਕਿਰਪਾ ਕਰਕੇ ਪਲੀਜ਼ ਹੁਣੇ ਜਲਦੀ ਅੱਗੇ ਸਰ ਮੈਡਮ ਧੰਨਵਾਦ"),
        person=r"ਟੀਮ|ਬੰਦੇ|ਬੰਦਾ|ਇਨਸਾਨ|ਅਫ਼ਸਰ|ਅਫਸਰ|ਕਿਸੇ ਨਾਲ|ਜੋੜ|ਸਾਥੀ",
    ),
    "ta": Words(
        clear=_set("ஆம் ஆமாம் ஆமா ஆமாங்க ஆமாம்ங்க நிச்சயமாக கண்டிப்பாக கண்டிப்பா"),
        soft=_set("சரி சரிங்க ஓகே சரிதான்"),
        do_it=_set(
            "செய்யுங்கள் செய்யுங்க செய்ங்க செய்யவும் பண்ணுங்கள் பண்ணுங்க பண்ணிடுங்க பண்ணிருங்க "
            "செய்துவிடுங்கள் செஞ்சிடுங்க தொடருங்கள் தொடருங்க தொடரலாம் தொடரவும்"
        ),
        no=_set("இல்லை இல்ல வேண்டாம் வேணாம் வேண்டா வேண்டாங்க வேணாங்க கூடாது செய்யாதீர்கள் செய்யாதீங்க பண்ணாதீங்க பண்ணாதீர்கள்"),
        neutral=_set(
            "இதை அதை என் என்னுடைய எனது எனக்கு கார்டு கார்டை கார்ட் ஐ தயவுசெய்து தயவு செய்து ப்ளீஸ் உடனே "
            "உடனடியாக இப்போ இப்போது சார் மேடம் நன்றி வேண்டும் வேணும் நீங்கள் நீங்க"
        ),
        person=r"டீம்|மனித|அதிகாரி|யாரிடமாவது|யாராவது|ஆள்|ஆளிடம்|ஊழிய|இணைக்க|இணையுங்|கனெக்ட்",
    ),
    "te": Words(
        clear=_set("అవును అవునండి అవునండీ ఔను ఔనండి తప్పకుండా ఖచ్చితంగా"),
        soft=_set("సరే సరేనండి సరేనండీ సరి ఓకే"),
        do_it=_set("చేయండి చెయ్యండి చేసేయండి చేసెయ్యండి చెయ్యి కొనసాగించండి కొనసాగండి కానివ్వండి వెళ్ళండి వెళ్లండి"),
        no=_set(
            "వద్దు వద్దండి వద్దండీ కాదు కాదండి లేదు లేదండి చేయకండి చెయ్యకండి చేయవద్దు చేయొద్దు చెయ్యొద్దు అక్కర్లేదు వదిలేయండి"
        ),
        neutral=_set(
            "దాన్ని దీన్ని అది ఇది నా నాకు కార్డు కార్డ్ కార్డుని కార్డును ని ను దయచేసి ప్లీజ్ వెంటనే ఇప్పుడు "
            "ఇప్పుడే ముందుకు అండి సార్ సర్ మేడం ధన్యవాదాలు కావాలి మీరు"
        ),
        person=r"టీమ్|టీం|మనిషి|అధికారి|ఎవరితో|ఎవరైనా|ఉద్యోగి|కలప|కనెక్ట్",
    ),
    "bn": Words(
        clear=_set("হ্যাঁ হ্যা হাঁ হা হ্যাঁহ্যাঁ অবশ্যই নিশ্চয়ই নিশ্চয়"),
        soft=_set("ঠিক জি জ্বি ওকে"),
        do_it=_set("করুন করো দিন দাও এগোন এগিয়ে করবেন"),
        no=_set("না নাহ নয় নেই থাক নাই বারণ ছেড়ে"),
        neutral=_set(
            "আছে করে এটা ওটা এটাকে সেটা আমার কার্ড কার্ডটা টা দয়া প্লিজ প্লীজ এখনই এখুনি এখন যান স্যার "
            "ম্যাডাম ধন্যবাদ আমি চাই আপনি"
        ),
        person=r"টিম|মানুষ|লোকের|কারো|কারও|অফিসার|সহকর্মী|যুক্ত কর|কানেক্ট",
    ),
    "gu": Words(
        clear=_set("હા હાજી હાં ચોક્કસ જરૂર બિલકુલ"),
        soft=_set("ઠીક બરાબર સારું જી ઓકે"),
        do_it=_set("કરો દો આપો નાખો વધો કરજો"),
        no=_set("ના નહીં નહિ નથી નહી રહેવા છોડો"),
        neutral=_set(
            "છે કરી એ આ એને આને મારું મારો મારા મારી કાર્ડ કાર્ડને ને કૃપા કરીને પ્લીઝ હમણાં તરત અત્યારે "
            "જલ્દી આગળ સર મેડમ આભાર મારે જોઈએ તમે"
        ),
        person=r"ટીમ|માણસ|અધિકારી|કોઈની સાથે|કોઈ સાથે|સહકર્મી|જોડી|કનેક્ટ",
    ),
    "kn": Words(
        clear=_set("ಹೌದು ಹೂಂ ಹೌದ್ರಿ ಖಂಡಿತ ಖಂಡಿತವಾಗಿ"),
        soft=_set("ಸರಿ ಓಕೆ ಆಯ್ತು ಆಯಿತು"),
        do_it=_set("ಮಾಡಿ ಮಾಡಿರಿ ಮಾಡು ಮಾಡಿಬಿಡಿ ಮುಂದುವರಿಸಿ ಮುಂದುವರೆಸಿ ಮುಂದುವರಿಯಿರಿ ಮುಂದುವರೆಯಿರಿ"),
        no=_set("ಬೇಡ ಬೇಡಿ ಬ್ಯಾಡ ಇಲ್ಲ ಅಲ್ಲ ಮಾಡಬೇಡಿ ಮಾಡಬೇಡ ಬೇಡವೇ"),
        neutral=_set(
            "ಅದನ್ನು ಇದನ್ನು ಅದು ಇದು ನನ್ನ ನನಗೆ ಕಾರ್ಡ್ ಕಾರ್ಡು ಅನ್ನು ನ ದಯವಿಟ್ಟು ಪ್ಲೀಸ್ ಈಗ ಈಗಲೇ ತಕ್ಷಣ ಬೇಗ ಸರ್ "
            "ಮೇಡಂ ಧನ್ಯವಾದ ಧನ್ಯವಾದಗಳು ಬೇಕು ನೀವು"
        ),
        person=r"ಟೀಮ್|ಮನುಷ್ಯ|ವ್ಯಕ್ತಿ|ಅಧಿಕಾರಿ|ಯಾರಾದರೂ|ಯಾರ ಜೊತೆ|ಸಹೋದ್ಯೋಗಿ|ಸಂಪರ್ಕಿಸಿ|ಕನೆಕ್ಟ್",
    ),
}

# Banking words written in a language's own script, given back in the form the card rules read:
# "yes, unblock it" to a block must be seen as another action, whatever the script. The words for
# "off" and "on" too. Order matters: "unblock" contains "block".
_LOANS = [
    (r"अनब्लॉक|ਅਨਬਲੌਕ|ਅਨਬਲਾਕ|ਅਨਬਲੋਕ|அன்பிளாக்|அன்ப்ளாக்|அன்லாக்|అన్‌?బ్లాక్|ఆన్‌?బ్లాక్"
     r"|আনব্লক|અનબ્લોક|ಅನ್‌?ಬ್ಲಾಕ್", " unblock "),
    (r"ब्लॉक|ਬਲੌਕ|ਬਲਾਕ|ਬਲੋਕ|பிளாக்|ப்ளாக்|பிளாக|బ్లాక్|ব্লক|બ્લોક|બ્લૉક|ಬ್ಲಾಕ್", " block "),
    (r"डेबिट|ਡੈਬਿਟ|ਡੇਬਿਟ|டெபிட்|డెబిట్|ডেবিট|ડેબિટ|ಡೆಬಿಟ್", " debit "),
    (r"क्रेडिट|ਕ੍ਰੈਡਿਟ|ਕਰੈਡਿਟ|கிரெடிட்|க்ரெடிட்|క్రెడిట్|ক্রেডিট|ક્રેડિટ|ಕ್ರೆಡಿಟ್", " credit "),
    (r"ऑनलाइन|ਔਨਲਾਈਨ|ਆਨਲਾਈਨ|ஆன்லைன்|ఆన్‌?లైన్|অনলাইন|ઓનલાઇન|ઓનલાઈન|ಆನ್‌?ಲೈನ್", " online "),
    (r"एटीएम|ਏਟੀਐਮ|ਏ ਟੀ ਐਮ|ஏடிஎம்|ఏటీఎం|এটিএম|એટીએમ|ಎಟಿಎಂ", " atm "),
    (r"कायमच\S*|ਹਮੇਸ਼ਾ|ਪੱਕੇ ਤੌਰ|நிரந்தர\S*|శాశ్వత\S*|চিরতরে|স্থায়ী\S*|পাকাপাকি\S*|કાયમ\S*|ಶಾಶ್ವತ\S*",
     " permanent "),
    (r"तात्पुरत\S*|ਥੋੜ੍ਹੇ ਸਮੇਂ|ਆਰਜ਼ੀ|தற்காலிக\S*|తాత్కాలిక\S*|সাময়িক\S*|થોડા સમય|હંગામી|ತಾತ್ಕಾಲಿಕ\S*",
     " temporary "),
    (r"बंद|ਬੰਦ|நிறுத்து\S*|ஆஃப்|ఆపేయండి|ఆపండి|ఆఫ్|বন্ধ|બંધ|ನಿಲ್ಲಿಸಿ|ಬಂದ್|ಆಫ್", " band "),
    (r"चालू|सुरू|ਚਾਲੂ|ਸ਼ੁਰੂ|இயக்கு\S*|ஆன்(?!லை)|ఆన్(?!‌?లై)|চালু|ચાલુ|ಚಾಲು|ಆನ್(?!‌?ಲೈ)",
     " chalu "),
]  # fmt: skip
_LOAN_PATTERNS = [(re.compile(nfc(p)), word) for p, word in _LOANS]


def language_words(lang: str) -> Words | None:
    return WORDS.get(lang)


def in_latin(text: str) -> str:
    """The banking words of a reply in the form the card rules read."""
    text = nfc(text)
    for pattern, word in _LOAN_PATTERNS:
        text = pattern.sub(word, text)
    return text


# For the leaning checks (closing a call, offering a colleague), where the language of the call
# does not matter: every script but Devanagari belongs to one language here.
ANY_YES = frozenset().union(*(w.clear | w.soft for lang, w in WORDS.items() if lang != "mr"))
ANY_NO = frozenset().union(*(w.no for lang, w in WORDS.items() if lang != "mr"))
