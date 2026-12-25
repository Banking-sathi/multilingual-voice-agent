"""The agent's own fixed lines in the seven preview languages (decision 135).

Keyed by the English line, so every place that speaks one stays as it was: `Translator.to` looks
here first and calls the translation service only for a sentence that has no version here. The
bank's sentences arrive already written (`aus_bank.control.native_phrases`).

Written by us and **not yet checked by a native speaker**. A test keeps every fixed line of the
agent in every language.
"""

from aus_agent.language import ReplyLanguage

_LANGS = (
    ReplyLanguage.MARATHI,
    ReplyLanguage.PUNJABI,
    ReplyLanguage.TAMIL,
    ReplyLanguage.TELUGU,
    ReplyLanguage.BENGALI,
    ReplyLanguage.GUJARATI,
    ReplyLanguage.KANNADA,
)

# In the order of _LANGS.
_LINES: dict[str, tuple[str, str, str, str, str, str, str]] = {
    "Hello, welcome to AU Small Finance Bank's demo line. I'm AU Saathi, the bank's AI "
    "assistant. A record of this call is kept for quality and training. How may I help you "
    "today?": (
        "नमस्कार, AU Small Finance Bank च्या demo line वर तुमचं स्वागत आहे. मी AU Saathi, bank ची AI assistant. "
        "Quality आणि training साठी या call ची नोंद ठेवली जाते. सांगा, मी तुम्हाला कशी मदत करू?",
        "ਸਤ ਸ੍ਰੀ ਅਕਾਲ, AU Small Finance Bank ਦੀ demo line 'ਤੇ ਤੁਹਾਡਾ ਸੁਆਗਤ ਹੈ। ਮੈਂ AU Saathi ਹਾਂ, bank ਦੀ AI "
        "assistant। Quality ਅਤੇ training ਲਈ ਇਸ call ਦਾ record ਰੱਖਿਆ ਜਾਂਦਾ ਹੈ। ਦੱਸੋ, ਮੈਂ ਤੁਹਾਡੀ ਕੀ ਮਦਦ ਕਰਾਂ?",
        "வணக்கம், AU Small Finance Bank-ன் demo line-க்கு உங்களை வரவேற்கிறோம். நான் AU Saathi, bank-ன் AI "
        "assistant. Quality மற்றும் training-க்காக இந்த call-ன் பதிவு வைக்கப்படுகிறது. சொல்லுங்கள், நான் "
        "எப்படி உதவலாம்?",
        "నమస్కారం, AU Small Finance Bank demo line కి స్వాగతం. నేను AU Saathi, bank యొక్క AI assistant ని. "
        "Quality, training కోసం ఈ call record ఉంచబడుతుంది. చెప్పండి, నేను ఎలా సహాయం చేయగలను?",
        "নমস্কার, AU Small Finance Bank-এর demo line-এ আপনাকে স্বাগত। আমি AU Saathi, bank-এর AI assistant। "
        "Quality আর training-এর জন্য এই call-এর record রাখা হয়। বলুন, আমি কীভাবে সাহায্য করতে পারি?",
        "નમસ્તે, AU Small Finance Bank ની demo line પર તમારું સ્વાગત છે. હું AU Saathi છું, bank ની AI assistant. "
        "Quality અને training માટે આ call નો record રાખવામાં આવે છે. કહો, હું તમારી શું મદદ કરું?",
        "ನಮಸ್ಕಾರ, AU Small Finance Bank ನ demo line ಗೆ ಸ್ವಾಗತ. ನಾನು AU Saathi, bank ನ AI assistant. Quality "
        "ಮತ್ತು training ಗಾಗಿ ಈ call ನ ದಾಖಲೆ ಇಡಲಾಗುತ್ತದೆ. ಹೇಳಿ, ನಾನು ಹೇಗೆ ಸಹಾಯ ಮಾಡಲಿ?",
    ),
    "One moment.": (
        "एक क्षण.",
        "ਜੀ, ਇੱਕ ਮਿੰਟ।",
        "ஒரு நிமிடம்.",
        "ఒక్క క్షణం.",
        "এক মুহূর্ত।",
        "એક ક્ષણ.",
        "ಒಂದು ಕ್ಷಣ.",
    ),
    "Let me check.": (
        "मी बघते.",
        "ਮੈਂ ਹੁਣੇ ਦੇਖਦੀ ਹਾਂ।",
        "இதோ பார்க்கிறேன்.",
        "ఇప్పుడే చూస్తాను.",
        "আমি দেখছি।",
        "હું જોઈ લઉં.",
        "ಈಗಲೇ ನೋಡುತ್ತೇನೆ.",
    ),
    "Just a second.": (
        "एक सेकंद हं.",
        "ਬੱਸ ਇੱਕ ਸਕਿੰਟ।",
        "ஒரு நொடி.",
        "ఒక్క సెకను.",
        "এক সেকেন্ড।",
        "બસ એક સેકન્ડ.",
        "ಒಂದೇ ಸೆಕೆಂಡ್.",
    ),
    "Are you still there? I'm listening.": (
        "तुम्ही line वर आहात का? मी ऐकते आहे.",
        "ਕੀ ਤੁਸੀਂ line 'ਤੇ ਹੋ? ਮੈਂ ਸੁਣ ਰਹੀ ਹਾਂ।",
        "நீங்கள் line-ல் இருக்கிறீர்களா? நான் கேட்டுக்கொண்டிருக்கிறேன்.",
        "మీరు line లో ఉన్నారా? నేను వింటున్నాను.",
        "আপনি কি line-এ আছেন? আমি শুনছি।",
        "તમે line પર છો? હું સાંભળી રહી છું.",
        "ನೀವು line ನಲ್ಲಿ ಇದ್ದೀರಾ? ನಾನು ಕೇಳುತ್ತಿದ್ದೇನೆ.",
    ),
    "Please type the digits on your keypad, then press hash.": (
        "कृपया अंक keypad वर टाका, आणि मग hash दाबा.",
        "ਕਿਰਪਾ ਕਰਕੇ ਅੰਕ keypad 'ਤੇ ਪਾਓ, ਫਿਰ hash ਦਬਾਓ।",
        "எண்களை keypad-ல் அழுத்தி, பிறகு hash அழுத்துங்கள்.",
        "దయచేసి అంకెలు keypad మీద నొక్కి, తర్వాత hash నొక్కండి.",
        "দয়া করে সংখ্যাগুলো keypad-এ টিপুন, তারপর hash টিপুন।",
        "કૃપા કરીને અંક keypad પર નાખો, પછી hash દબાવો.",
        "ದಯವಿಟ್ಟು ಅಂಕೆಗಳನ್ನು keypad ನಲ್ಲಿ ಒತ್ತಿ, ನಂತರ hash ಒತ್ತಿ.",
    ),
    "Please say yes or no now, or press 1 for yes and 2 for no.": (
        "आता हो किंवा नाही म्हणा, किंवा हो साठी 1 आणि नाही साठी 2 दाबा.",
        "ਹੁਣ ਹਾਂ ਜਾਂ ਨਹੀਂ ਬੋਲੋ, ਜਾਂ ਹਾਂ ਲਈ 1 ਅਤੇ ਨਹੀਂ ਲਈ 2 ਦਬਾਓ।",
        "இப்போது ஆமாம் அல்லது வேண்டாம் என்று சொல்லுங்கள், அல்லது ஆமாம் என்றால் 1, வேண்டாம் என்றால் 2 அழுத்துங்கள்.",
        "ఇప్పుడు అవును లేదా వద్దు అని చెప్పండి, లేదా అవును అయితే 1, వద్దు అయితే 2 నొక్కండి.",
        "এখন হ্যাঁ বা না বলুন, অথবা হ্যাঁ হলে 1 আর না হলে 2 টিপুন।",
        "હવે હા કે ના બોલો, અથવા હા માટે 1 અને ના માટે 2 દબાવો.",
        "ಈಗ ಹೌದು ಅಥವಾ ಬೇಡ ಎಂದು ಹೇಳಿ, ಅಥವಾ ಹೌದು ಎಂದರೆ 1, ಬೇಡ ಎಂದರೆ 2 ಒತ್ತಿ.",
    ),
    "Sorry, I couldn't get that answer just now. You can ask me again, or I can connect you to a "
    "colleague.": (
        "माफ करा, मला आत्ता त्याचं उत्तर देता आलं नाही. तुम्ही पुन्हा विचारू शकता, किंवा मी तुम्हाला आमच्या सहकाऱ्यांशी जोडून "
        "देऊ शकते.",
        "ਮਾਫ਼ ਕਰਨਾ, ਮੈਂ ਹੁਣੇ ਇਸ ਦਾ ਜਵਾਬ ਨਹੀਂ ਦੇ ਸਕੀ। ਤੁਸੀਂ ਦੁਬਾਰਾ ਪੁੱਛ ਸਕਦੇ ਹੋ, ਜਾਂ ਮੈਂ ਤੁਹਾਨੂੰ ਸਾਡੇ ਇੱਕ ਸਾਥੀ ਨਾਲ ਜੋੜ ਸਕਦੀ ਹਾਂ।",
        "மன்னிக்கவும், இப்போது அந்தப் பதிலைப் பெற முடியவில்லை. நீங்கள் மீண்டும் கேட்கலாம், அல்லது உங்களை எங்கள் சக "
        "ஊழியருடன் இணைக்கலாம்.",
        "క్షమించండి, ఇప్పుడు ఆ సమాధానం చెప్పలేకపోయాను. మీరు మళ్ళీ అడగవచ్చు, లేదా మిమ్మల్ని మా సహోద్యోగితో కలపగలను.",
        "মাফ করবেন, এই মুহূর্তে উত্তরটা দিতে পারলাম না। আপনি আবার জিজ্ঞাসা করতে পারেন, অথবা আমি আপনাকে আমাদের "
        "একজন সহকর্মীর সঙ্গে যুক্ত করতে পারি।",
        "માફ કરશો, હું અત્યારે એ જણાવી શકી નથી. તમે ફરી પૂછી શકો છો, અથવા હું તમને અમારા સહકર્મી સાથે જોડી શકું છું.",
        "ಕ್ಷಮಿಸಿ, ಈಗ ಆ ಉತ್ತರ ಹೇಳಲು ಆಗಲಿಲ್ಲ. ನೀವು ಮತ್ತೆ ಕೇಳಬಹುದು, ಅಥವಾ ನಿಮ್ಮನ್ನು ನಮ್ಮ ಸಹೋದ್ಯೋಗಿಯ ಜೊತೆ ಸಂಪರ್ಕಿಸಬಹುದು.",
    ),
    "Thank you for your rating. Have a good day!": (
        "Rating दिल्याबद्दल धन्यवाद. तुमचा दिवस शुभ जावो!",
        "Rating ਦੇਣ ਲਈ ਧੰਨਵਾਦ। ਤੁਹਾਡਾ ਦਿਨ ਸ਼ੁਭ ਰਹੇ!",
        "உங்கள் rating-க்கு நன்றி. இந்த நாள் உங்களுக்கு இனிய நாளாக அமையட்டும்!",
        "Rating ఇచ్చినందుకు ధన్యవాదాలు. మీ రోజు శుభంగా గడవాలి!",
        "Rating দেওয়ার জন্য ধন্যবাদ। আপনার দিন শুভ হোক!",
        "Rating આપવા બદલ આભાર. તમારો દિવસ શુભ રહે!",
        "Rating ಕೊಟ್ಟಿದ್ದಕ್ಕೆ ಧನ್ಯವಾದಗಳು. ನಿಮ್ಮ ದಿನ ಶುಭವಾಗಿರಲಿ!",
    ),
    "I can't hear anything, so I'll end this call now. Please call again any time. Have a good "
    "day!": (
        "मला काहीच ऐकू येत नाही, म्हणून मी हा call आता बंद करते. तुम्ही कधीही पुन्हा call करू शकता. तुमचा दिवस शुभ जावो!",
        "ਮੈਨੂੰ ਤੁਹਾਡੀ ਆਵਾਜ਼ ਨਹੀਂ ਆ ਰਹੀ, ਇਸ ਲਈ ਮੈਂ ਇਹ call ਹੁਣ ਖਤਮ ਕਰ ਰਹੀ ਹਾਂ। ਤੁਸੀਂ ਕਦੇ ਵੀ ਫਿਰ call ਕਰ ਸਕਦੇ ਹੋ। ਤੁਹਾਡਾ ਦਿਨ ਸ਼ੁਭ ਰਹੇ!",
        "எனக்கு எதுவும் கேட்கவில்லை, அதனால் இந்த call-ஐ இப்போது முடிக்கிறேன். நீங்கள் எப்போது வேண்டுமானாலும் மீண்டும் "
        "call செய்யலாம். இந்த நாள் உங்களுக்கு இனிய நாளாக அமையட்டும்!",
        "నాకు ఏమీ వినిపించడం లేదు, అందుకే ఈ call ని ఇప్పుడు ముగిస్తున్నాను. మీరు ఎప్పుడైనా మళ్ళీ call చేయవచ్చు. మీ రోజు "
        "శుభంగా గడవాలి!",
        "আমি কিছু শুনতে পাচ্ছি না, তাই এই call এখন শেষ করছি। আপনি যেকোনো সময় আবার call করতে পারেন। আপনার দিন শুভ হোক!",
        "મને કંઈ સંભળાતું નથી, એટલે હું આ call હવે પૂરો કરું છું. તમે ગમે ત્યારે ફરી call કરી શકો છો. તમારો દિવસ શુભ રહે!",
        "ನನಗೆ ಏನೂ ಕೇಳಿಸುತ್ತಿಲ್ಲ, ಆದ್ದರಿಂದ ಈ call ಅನ್ನು ಈಗ ಮುಗಿಸುತ್ತೇನೆ. ನೀವು ಯಾವಾಗ ಬೇಕಾದರೂ ಮತ್ತೆ call ಮಾಡಬಹುದು. ನಿಮ್ಮ ದಿನ "
        "ಶುಭವಾಗಿರಲಿ!",
    ),
    "Sorry, that didn't reach me. Please type it once more.": (
        "माफ करा, ते माझ्यापर्यंत पोहोचलं नाही. कृपया पुन्हा एकदा type करा.",
        "ਮਾਫ਼ ਕਰਨਾ, ਉਹ ਮੈਨੂੰ ਨਹੀਂ ਮਿਲਿਆ। ਕਿਰਪਾ ਕਰਕੇ ਇੱਕ ਵਾਰ ਫਿਰ type ਕਰੋ।",
        "மன்னிக்கவும், அது எனக்கு வந்து சேரவில்லை. தயவுசெய்து இன்னொரு முறை type செய்யுங்கள்.",
        "క్షమించండి, అది నాకు అందలేదు. దయచేసి మరోసారి type చేయండి.",
        "মাফ করবেন, ওটা আমার কাছে পৌঁছায়নি। দয়া করে আরেকবার type করুন।",
        "માફ કરશો, એ મને મળ્યું નહીં. કૃપા કરીને ફરી એક વાર type કરો.",
        "ಕ್ಷಮಿಸಿ, ಅದು ನನಗೆ ತಲುಪಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಇನ್ನೊಮ್ಮೆ type ಮಾಡಿ.",
    ),
    "I'm sorry, this line has a technical problem, so I have to end the call. Please call again "
    "in a few minutes.": (
        "माफ करा, या line वर technical अडचण आली आहे, त्यामुळे मला हा call बंद करावा लागेल. कृपया काही मिनिटांनी पुन्हा "
        "call करा.",
        "ਮਾਫ਼ ਕਰਨਾ, ਇਸ line 'ਤੇ technical ਸਮੱਸਿਆ ਆ ਗਈ ਹੈ, ਇਸ ਲਈ ਮੈਨੂੰ ਇਹ call ਖਤਮ ਕਰਨੀ ਪਵੇਗੀ। ਕਿਰਪਾ ਕਰਕੇ ਕੁਝ ਮਿੰਟ "
        "ਬਾਅਦ ਫਿਰ call ਕਰੋ।",
        "மன்னிக்கவும், இந்த line-ல் ஒரு technical பிரச்சனை உள்ளது, அதனால் இந்த call-ஐ முடிக்க வேண்டியுள்ளது. சில "
        "நிமிடங்களுக்குப் பிறகு மீண்டும் call செய்யுங்கள்.",
        "క్షమించండి, ఈ line లో ఒక technical సమస్య వచ్చింది, అందుకే ఈ call ని ముగించాల్సి వస్తోంది. దయచేసి కొన్ని నిమిషాల "
        "తర్వాత మళ్ళీ call చేయండి.",
        "মাফ করবেন, এই line-এ একটা technical সমস্যা হয়েছে, তাই আমাকে call-টা শেষ করতে হচ্ছে। দয়া করে কয়েক মিনিট পরে "
        "আবার call করুন।",
        "માફ કરશો, આ line પર technical સમસ્યા આવી છે, એટલે મારે આ call પૂરો કરવો પડશે. કૃપા કરીને થોડી મિનિટ પછી ફરી "
        "call કરો.",
        "ಕ್ಷಮಿಸಿ, ಈ line ನಲ್ಲಿ technical ಸಮಸ್ಯೆ ಇದೆ, ಆದ್ದರಿಂದ ಈ call ಅನ್ನು ಮುಗಿಸಬೇಕಾಗಿದೆ. ದಯವಿಟ್ಟು ಕೆಲವು ನಿಮಿಷಗಳ ನಂತರ ಮತ್ತೆ "
        "call ಮಾಡಿ.",
    ),
    "Sorry, I couldn't hear that properly. Could you say it once more?": (
        "माफ करा, आवाज नीट आला नाही. पुन्हा एकदा सांगाल का?",
        "ਮਾਫ਼ ਕਰਨਾ, ਆਵਾਜ਼ ਠੀਕ ਤਰ੍ਹਾਂ ਨਹੀਂ ਆਈ। ਇੱਕ ਵਾਰ ਫਿਰ ਦੱਸੋਗੇ?",
        "மன்னிக்கவும், சரியாகக் கேட்கவில்லை. இன்னொரு முறை சொல்ல முடியுமா?",
        "క్షమించండి, సరిగ్గా వినిపించలేదు. మరోసారి చెప్పగలరా?",
        "মাফ করবেন, ঠিকমতো শুনতে পাইনি। আরেকবার বলবেন?",
        "માફ કરશો, અવાજ બરાબર આવ્યો નહીં. ફરી એક વાર કહેશો?",
        "ಕ್ಷಮಿಸಿ, ಸರಿಯಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ. ಇನ್ನೊಮ್ಮೆ ಹೇಳುತ್ತೀರಾ?",
    ),
    "Let me check that for you once more.": (
        "मी हे पुन्हा एकदा तपासते.",
        "ਮੈਂ ਇਹ ਇੱਕ ਵਾਰ ਫਿਰ ਦੇਖਦੀ ਹਾਂ।",
        "இதை இன்னொரு முறை சரிபார்க்கிறேன்.",
        "దీన్ని మరోసారి చూస్తాను.",
        "আমি এটা আরেকবার দেখে নিচ্ছি।",
        "હું આ ફરી એક વાર જોઈ લઉં.",
        "ಇದನ್ನು ಇನ್ನೊಮ್ಮೆ ನೋಡುತ್ತೇನೆ.",
    ),
}


def native_line(english: str, lang: ReplyLanguage) -> str | None:
    """A fixed line in a preview language, or None when we have not written it."""
    written = _LINES.get(english)
    return written[_LANGS.index(lang)] if written and lang in _LANGS else None


def native_lines() -> list[str]:
    """The English originals, for the sheet a native speaker checks."""
    return list(_LINES)
