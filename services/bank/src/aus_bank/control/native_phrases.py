"""The bank's fixed sentences in the seven preview languages (decision 135).

Until 26 Dec 2026 these were machine-translated on the call, and the read-back and every keypad
instruction stayed in English: a caller who asked for Tamil agreed to a card block they had heard
in English. They are now written out here, so what the caller agrees to is still the bank's own
fixed text, and nothing waits for a translation.

Written by us, then checked line by line against the English by a language model, and the most
important ones by speaking them and transcribing them again (26 Dec 2026). **Not yet checked by a
native speaker.** `poe native-review` writes them side by side for that.

House style: polite form; a female speaker where the verb shows it; banking words the way people
say them, in English and in Latin script; numbers in digits. Every sentence with keys says yes
is 1 and no is 2 (a test holds all seven to it).

`{kind}` is debit or credit, `{digits}` the last four digits, spaced so each is read alone.
"""

MARATHI = {
    "verify_instructions": "तुमच्या सुरक्षेसाठी एक छोटी तपासणी. कृपया तुमची जन्मतारीख keypad वर दिवस, महिना, वर्ष या क्रमाने 8 अंकांत टाका, आणि मग hash दाबा. किंवा तुमच्या debit card चे शेवटचे 4 अंक टाका.",
    "verified": "धन्यवाद{name}, तुमची ओळख पटली आहे.",
    "verify_failed": "ही माहिती जुळली नाही. कृपया पुन्हा एकदा प्रयत्न करा.",
    "verify_incomplete": "सगळे अंक मिळाले नाहीत. कृपया जन्मतारखेचे 8 अंक, किंवा debit card चे शेवटचे 4 "
    "अंक, पुन्हा टाका आणि मग hash दाबा.",
    "step_up_incomplete": "Code चे सगळे 6 अंक मिळाले नाहीत. कृपया तो पुन्हा keypad वर टाका.",
    "verify_locked": "मी आत्ता तुमची ओळख पडताळू शकत नाही. मी तुम्हाला आमच्या सहकाऱ्यांशी जोडून देऊ शकते.",
    "not_registered": "वैयक्तिक माहितीसाठी कृपया तुमच्या registered mobile number वरून call करा. Products बद्दलच्या प्रश्नांसाठी मी आत्ताही मदत करू शकते, किंवा तुम्हाला आमच्या सहकाऱ्यांशी जोडून देऊ शकते.",
    "step_up_sent": "तुमच्या registered mobile वर एक one-time code पाठवला आहे. तो keypad वर टाका, "
    "बोलून सांगू नका.",
    "step_up_passed": "धन्यवाद, code बरोबर आहे.",
    "step_up_failed": "हा code बरोबर नाही.",
    "secret_refused": "कृपया OTP, PIN किंवा CVV कोणालाही सांगू नका. AU कधीही call वर ते विचारत नाही.",
    "channel_ecom": "online payment",
    "channel_pos": "दुकानातील (POS) payment",
    "channel_atm": "ATM मधून पैसे काढणे",
    "readback_block_temporary": "शेवटचे अंक {digits} असलेले तुमचे {kind} card मी तात्पुरते block करणार "
    "आहे. नंतर तुम्ही ते unblock करून घेऊ शकता.",
    "readback_block_permanent": "शेवटचे अंक {digits} असलेले तुमचे {kind} card मी कायमचे block करणार "
    "आहे. हे परत बदलता येणार नाही, आणि तुम्हाला नवीन card घ्यावे लागेल.",
    "readback_unblock": "शेवटचे अंक {digits} असलेले तुमचे {kind} card मी unblock करणार आहे, म्हणजे ते "
    "पुन्हा चालू होईल.",
    "readback_channel_off": "शेवटचे अंक {digits} असलेल्या तुमच्या {kind} card वर मी {channel} बंद करणार आहे.",
    "readback_channel_on": "शेवटचे अंक {digits} असलेल्या तुमच्या {kind} card वर मी {channel} चालू करणार आहे.",
    "go_ahead": "मी पुढे जाऊ का?",
    "yes_no": "हो किंवा नाही म्हणा, किंवा हो साठी 1 आणि नाही साठी 2 दाबा.",
    "outcome_block_temporary": "झालं. शेवटचे अंक {digits} असलेले तुमचे {kind} card तात्पुरते block झाले आहे.",
    "outcome_block_permanent": "झालं. शेवटचे अंक {digits} असलेले तुमचे {kind} card कायमचे block झाले "
    "आहे. नवीन card मागवण्यासाठी मी मदत करू शकते.",
    "outcome_unblock": "झालं. शेवटचे अंक {digits} असलेले तुमचे {kind} card unblock झाले आहे आणि आता चालू आहे.",
    "outcome_channel_off": "झालं. शेवटचे अंक {digits} असलेल्या तुमच्या {kind} card वर {channel} बंद झाले आहे.",
    "outcome_channel_on": "झालं. शेवटचे अंक {digits} असलेल्या तुमच्या {kind} card वर {channel} चालू झाले आहे.",
    "reference": "तुमचा reference number {reference} आहे. SMS सुद्धा पाठवला आहे.",
    "declined": "ठीक आहे, मी कोणताही बदल केलेला नाही.",
    "unclear": "माफ करा, मला नीट समजलं नाही.",
    "goodbye": "AU Small Finance Bank ला call केल्याबद्दल धन्यवाद. तुमचा दिवस शुभ जावो!",
    "rating": "AU Small Finance Bank ला call केल्याबद्दल धन्यवाद. जाण्याआधी, कृपया keypad वर 1 ते 5 "
    "पैकी एक अंक दाबून या call ला rating द्या; 5 म्हणजे सर्वात चांगले. तुमचा दिवस शुभ जावो!",
    "browser_handoff": "हा demo page वरून केलेला call आहे, त्यामुळे मी तुम्हाला सहकाऱ्यांशी phone वर जोडू शकत नाही. तुमची विनंती आणि या call चा सारांश आमच्या team कडे पोहोचला आहे.",
    "desk_unreachable": "माफ करा, मी आत्ता तुम्हाला team शी जोडू शकले नाही. तुमची विनंती नोंदवली आहे, "
    "कृपया थोड्या वेळाने पुन्हा call करा.",
    "readback_incomplete": "आधी मी पूर्ण माहिती पुन्हा सांगते, मग तुम्ही सांगा.",
    "action_failed": "माफ करा, bank system ने हे पूर्ण केले नाही, त्यामुळे काहीही बदललेले नाही. मी पुन्हा "
    "प्रयत्न करू शकते, किंवा तुम्हाला आमच्या सहकाऱ्यांशी जोडून देऊ शकते.",
    "connecting": "मी तुम्हाला आमच्या {team} team शी जोडत आहे. त्यांना तुमची माहिती आधीच मिळेल, त्यामुळे "
    "तुम्हाला पुन्हा सांगावे लागणार नाही.",
}

PUNJABI = {
    "verify_instructions": "ਤੁਹਾਡੀ ਸੁਰੱਖਿਆ ਲਈ ਇੱਕ ਛੋਟੀ ਜਿਹੀ ਜਾਂਚ। ਕਿਰਪਾ ਕਰਕੇ ਆਪਣੀ ਜਨਮ ਤਾਰੀਖ keypad "
    "'ਤੇ 8 ਅੰਕਾਂ ਵਿੱਚ ਪਾਓ, ਦਿਨ, ਮਹੀਨਾ, ਸਾਲ, ਫਿਰ hash ਦਬਾਓ। ਜਾਂ ਆਪਣੇ debit card ਦੇ ਆਖਰੀ 4 ਅੰਕ ਪਾਓ।",
    "verified": "ਧੰਨਵਾਦ{name} ਜੀ, ਤੁਹਾਡੀ ਪਛਾਣ ਹੋ ਗਈ ਹੈ।",
    "verify_failed": "ਇਹ ਜਾਣਕਾਰੀ ਮੇਲ ਨਹੀਂ ਖਾਂਦੀ। ਕਿਰਪਾ ਕਰਕੇ ਇੱਕ ਵਾਰ ਫਿਰ ਕੋਸ਼ਿਸ਼ ਕਰੋ।",
    "verify_incomplete": "ਪੂਰੇ ਅੰਕ ਨਹੀਂ ਮਿਲੇ। ਕਿਰਪਾ ਕਰਕੇ ਜਨਮ ਤਾਰੀਖ ਦੇ 8 ਅੰਕ, ਜਾਂ debit card ਦੇ ਆਖਰੀ 4 "
    "ਅੰਕ, ਫਿਰ ਤੋਂ ਪਾਓ ਅਤੇ hash ਦਬਾਓ।",
    "step_up_incomplete": "Code ਦੇ ਪੂਰੇ 6 ਅੰਕ ਨਹੀਂ ਮਿਲੇ। ਕਿਰਪਾ ਕਰਕੇ ਫਿਰ ਤੋਂ keypad 'ਤੇ ਪਾਓ।",
    "verify_locked": "ਮੈਂ ਹੁਣੇ ਤੁਹਾਡੀ ਪਛਾਣ ਨਹੀਂ ਕਰ ਪਾ ਰਹੀ। ਮੈਂ ਤੁਹਾਨੂੰ ਸਾਡੇ ਇੱਕ ਸਾਥੀ ਨਾਲ ਜੋੜ ਸਕਦੀ ਹਾਂ।",
    "not_registered": "ਨਿੱਜੀ ਜਾਣਕਾਰੀ ਲਈ ਕਿਰਪਾ ਕਰਕੇ ਆਪਣੇ registered mobile number ਤੋਂ call ਕਰੋ। Products ਬਾਰੇ ਸਵਾਲਾਂ ਲਈ ਮੈਂ ਹੁਣ ਵੀ ਮਦਦ ਕਰ ਸਕਦੀ ਹਾਂ, ਜਾਂ ਤੁਹਾਨੂੰ ਸਾਡੇ ਇੱਕ ਸਾਥੀ ਨਾਲ ਜੋੜ ਸਕਦੀ ਹਾਂ।",
    "step_up_sent": "ਤੁਹਾਡੇ registered mobile 'ਤੇ ਇੱਕ one-time code ਭੇਜਿਆ ਗਿਆ ਹੈ। ਉਸਨੂੰ keypad 'ਤੇ "
    "ਪਾਓ, ਬੋਲ ਕੇ ਨਾ ਦੱਸੋ।",
    "step_up_passed": "ਧੰਨਵਾਦ, code ਸਹੀ ਹੈ।",
    "step_up_failed": "ਇਹ code ਸਹੀ ਨਹੀਂ ਹੈ।",
    "secret_refused": "ਕਿਰਪਾ ਕਰਕੇ OTP, PIN ਜਾਂ CVV ਕਿਸੇ ਨੂੰ ਨਾ ਦੱਸੋ। AU ਕਦੇ ਵੀ call 'ਤੇ ਇਹ ਨਹੀਂ ਮੰਗਦਾ।",
    "channel_ecom": "online payment",
    "channel_pos": "ਦੁਕਾਨ 'ਤੇ (POS) payment",
    "channel_atm": "ATM ਤੋਂ ਪੈਸੇ ਕਢਵਾਉਣਾ",
    "readback_block_temporary": "ਮੈਂ ਤੁਹਾਡਾ {kind} card, ਜਿਸਦੇ ਆਖਰੀ ਅੰਕ {digits} ਹਨ, ਥੋੜ੍ਹੇ ਸਮੇਂ ਲਈ "
    "block ਕਰਨ ਜਾ ਰਹੀ ਹਾਂ। ਬਾਅਦ ਵਿੱਚ ਤੁਸੀਂ ਇਸਨੂੰ unblock ਕਰਵਾ ਸਕਦੇ ਹੋ।",
    "readback_block_permanent": "ਮੈਂ ਤੁਹਾਡਾ {kind} card, ਜਿਸਦੇ ਆਖਰੀ ਅੰਕ {digits} ਹਨ, ਹਮੇਸ਼ਾ ਲਈ block "
    "ਕਰਨ ਜਾ ਰਹੀ ਹਾਂ। ਇਹ ਵਾਪਸ ਨਹੀਂ ਹੋ ਸਕੇਗਾ, ਅਤੇ ਤੁਹਾਨੂੰ ਨਵਾਂ card ਲੈਣਾ ਪਵੇਗਾ।",
    "readback_unblock": "ਮੈਂ ਤੁਹਾਡਾ {kind} card, ਜਿਸਦੇ ਆਖਰੀ ਅੰਕ {digits} ਹਨ, unblock ਕਰਨ ਜਾ ਰਹੀ ਹਾਂ, "
    "ਤਾਂ ਜੋ ਇਹ ਫਿਰ ਤੋਂ ਚੱਲੇ।",
    "readback_channel_off": "ਮੈਂ ਤੁਹਾਡੇ {kind} card 'ਤੇ, ਜਿਸਦੇ ਆਖਰੀ ਅੰਕ {digits} ਹਨ, {channel} ਬੰਦ "
    "ਕਰਨ ਜਾ ਰਹੀ ਹਾਂ।",
    "readback_channel_on": "ਮੈਂ ਤੁਹਾਡੇ {kind} card 'ਤੇ, ਜਿਸਦੇ ਆਖਰੀ ਅੰਕ {digits} ਹਨ, {channel} ਚਾਲੂ "
    "ਕਰਨ ਜਾ ਰਹੀ ਹਾਂ।",
    "go_ahead": "ਕੀ ਮੈਂ ਅੱਗੇ ਵਧਾਂ?",
    "yes_no": "ਹਾਂ ਜਾਂ ਨਹੀਂ ਬੋਲੋ, ਜਾਂ ਹਾਂ ਲਈ 1 ਅਤੇ ਨਹੀਂ ਲਈ 2 ਦਬਾਓ।",
    "outcome_block_temporary": "ਹੋ ਗਿਆ। ਤੁਹਾਡਾ {kind} card, ਜਿਸਦੇ ਆਖਰੀ ਅੰਕ {digits} ਹਨ, ਥੋੜ੍ਹੇ ਸਮੇਂ "
    "ਲਈ block ਹੋ ਗਿਆ ਹੈ।",
    "outcome_block_permanent": "ਹੋ ਗਿਆ। ਤੁਹਾਡਾ {kind} card, ਜਿਸਦੇ ਆਖਰੀ ਅੰਕ {digits} ਹਨ, ਹਮੇਸ਼ਾ ਲਈ "
    "block ਹੋ ਗਿਆ ਹੈ। ਨਵਾਂ card ਮੰਗਵਾਉਣ ਲਈ ਮੈਂ ਮਦਦ ਕਰ ਸਕਦੀ ਹਾਂ।",
    "outcome_unblock": "ਹੋ ਗਿਆ। ਤੁਹਾਡਾ {kind} card, ਜਿਸਦੇ ਆਖਰੀ ਅੰਕ {digits} ਹਨ, unblock ਹੋ ਗਿਆ ਹੈ "
    "ਅਤੇ ਹੁਣ ਚੱਲ ਰਿਹਾ ਹੈ।",
    "outcome_channel_off": "ਹੋ ਗਿਆ। ਤੁਹਾਡੇ {kind} card 'ਤੇ, ਜਿਸਦੇ ਆਖਰੀ ਅੰਕ {digits} ਹਨ, {channel} "
    "ਬੰਦ ਹੋ ਗਿਆ ਹੈ।",
    "outcome_channel_on": "ਹੋ ਗਿਆ। ਤੁਹਾਡੇ {kind} card 'ਤੇ, ਜਿਸਦੇ ਆਖਰੀ ਅੰਕ {digits} ਹਨ, {channel} "
    "ਚਾਲੂ ਹੋ ਗਿਆ ਹੈ।",
    "reference": "ਤੁਹਾਡਾ reference number {reference} ਹੈ। SMS ਵੀ ਭੇਜ ਦਿੱਤਾ ਗਿਆ ਹੈ।",
    "declined": "ਠੀਕ ਹੈ, ਮੈਂ ਕੋਈ ਬਦਲਾਅ ਨਹੀਂ ਕੀਤਾ।",
    "unclear": "ਮਾਫ਼ ਕਰਨਾ, ਮੈਨੂੰ ਠੀਕ ਤਰ੍ਹਾਂ ਸਮਝ ਨਹੀਂ ਆਇਆ।",
    "goodbye": "AU Small Finance Bank ਨੂੰ call ਕਰਨ ਲਈ ਧੰਨਵਾਦ। ਤੁਹਾਡਾ ਦਿਨ ਸ਼ੁਭ ਰਹੇ!",
    "rating": "AU Small Finance Bank ਨੂੰ call ਕਰਨ ਲਈ ਧੰਨਵਾਦ। ਜਾਣ ਤੋਂ ਪਹਿਲਾਂ, ਕਿਰਪਾ ਕਰਕੇ keypad 'ਤੇ 1 "
    "ਤੋਂ 5 ਵਿੱਚੋਂ ਇੱਕ ਅੰਕ ਦਬਾ ਕੇ ਇਸ call ਨੂੰ rating ਦਿਓ; 5 ਸਭ ਤੋਂ ਵਧੀਆ ਹੈ। ਤੁਹਾਡਾ ਦਿਨ ਸ਼ੁਭ ਰਹੇ!",
    "browser_handoff": "ਇਹ demo page ਦੀ call ਹੈ, ਇਸ ਲਈ ਮੈਂ ਇਸਨੂੰ ਕਿਸੇ ਸਾਥੀ ਦੇ phone 'ਤੇ ਨਹੀਂ ਭੇਜ ਸਕਦੀ। "
    "ਤੁਹਾਡੀ ਗੱਲ ਅਤੇ ਇਸ call ਦਾ ਸਾਰ ਸਾਡੀ team ਕੋਲ ਪਹੁੰਚ ਗਿਆ ਹੈ।",
    "desk_unreachable": "ਮਾਫ਼ ਕਰਨਾ, ਮੈਂ ਹੁਣੇ ਤੁਹਾਨੂੰ team ਨਾਲ ਨਹੀਂ ਜੋੜ ਸਕੀ। ਤੁਹਾਡੀ ਗੱਲ ਨੋਟ ਕਰ ਲਈ ਗਈ ਹੈ, "
    "ਕਿਰਪਾ ਕਰਕੇ ਥੋੜ੍ਹੀ ਦੇਰ ਬਾਅਦ ਫਿਰ call ਕਰੋ।",
    "readback_incomplete": "ਪਹਿਲਾਂ ਮੈਂ ਪੂਰੀ ਗੱਲ ਦੁਹਰਾ ਦਿੰਦੀ ਹਾਂ, ਫਿਰ ਤੁਸੀਂ ਦੱਸੋ।",
    "action_failed": "ਮਾਫ਼ ਕਰਨਾ, bank system ਨੇ ਇਹ ਪੂਰਾ ਨਹੀਂ ਕੀਤਾ, ਇਸ ਲਈ ਕੁਝ ਨਹੀਂ ਬਦਲਿਆ। ਮੈਂ ਫਿਰ ਕੋਸ਼ਿਸ਼ ਕਰ "
    "ਸਕਦੀ ਹਾਂ, ਜਾਂ ਤੁਹਾਨੂੰ ਸਾਡੇ ਇੱਕ ਸਾਥੀ ਨਾਲ ਜੋੜ ਸਕਦੀ ਹਾਂ।",
    "connecting": "ਮੈਂ ਤੁਹਾਨੂੰ ਸਾਡੀ {team} team ਨਾਲ ਜੋੜ ਰਹੀ ਹਾਂ। ਉਨ੍ਹਾਂ ਨੂੰ ਤੁਹਾਡੀ ਗੱਲ ਪਹਿਲਾਂ ਤੋਂ ਪਤਾ ਹੋਵੇਗੀ, "
    "ਤੁਹਾਨੂੰ ਦੁਹਰਾਉਣਾ ਨਹੀਂ ਪਵੇਗਾ।",
}

TAMIL = {
    "verify_instructions": "உங்கள் பாதுகாப்புக்காக ஒரு சிறிய சரிபார்ப்பு. உங்கள் பிறந்த தேதியை நாள், மாதம், வருடம் என்ற வரிசையில் 8 எண்களாக keypad-ல் அழுத்தி, பிறகு hash அழுத்துங்கள். அல்லது உங்கள் debit card-ன் கடைசி 4 எண்களை அழுத்துங்கள்.",
    "verified": "நன்றி{name}, உங்கள் அடையாளம் சரிபார்க்கப்பட்டது.",
    "verify_failed": "அந்த விவரங்கள் பொருந்தவில்லை. தயவுசெய்து இன்னொரு முறை முயற்சி செய்யுங்கள்.",
    "verify_incomplete": "எல்லா எண்களும் கிடைக்கவில்லை. உங்கள் பிறந்த தேதியின் 8 எண்களை, அல்லது debit "
    "card-ன் கடைசி 4 எண்களை, மீண்டும் அழுத்தி, பிறகு hash அழுத்துங்கள்.",
    "step_up_incomplete": "Code-ன் 6 எண்களும் முழுமையாகக் கிடைக்கவில்லை. தயவுசெய்து அதை மீண்டும் "
    "keypad-ல் அழுத்துங்கள்.",
    "verify_locked": "இப்போது உங்கள் அடையாளத்தை என்னால் சரிபார்க்க முடியவில்லை. உங்களை எங்கள் சக "
    "ஊழியருடன் இணைக்க முடியும்.",
    "not_registered": "உங்கள் தனிப்பட்ட விவரங்களுக்கு, உங்கள் registered mobile number-லிருந்து call செய்யுங்கள். Products பற்றிய கேள்விகளுக்கு நான் இப்போதும் உதவ முடியும், அல்லது உங்களை எங்கள் சக ஊழியருடன் இணைக்க முடியும்.",
    "step_up_sent": "உங்கள் registered mobile-க்கு ஒரு one-time code அனுப்பப்பட்டுள்ளது. அதை keypad-ல் "
    "அழுத்துங்கள்; வாயால் சொல்ல வேண்டாம்.",
    "step_up_passed": "நன்றி, code சரியாக உள்ளது.",
    "step_up_failed": "அந்த code சரியாக இல்லை.",
    "secret_refused": "OTP, PIN அல்லது CVV-ஐ யாரிடமும் சொல்லாதீர்கள். AU ஒருபோதும் call-ல் இவற்றைக் கேட்காது.",
    "channel_ecom": "online payment",
    "channel_pos": "கடையில் (POS) payment",
    "channel_atm": "ATM-ல் பணம் எடுக்கும்",
    "readback_block_temporary": "கடைசி எண்கள் {digits} கொண்ட உங்கள் {kind} card-ஐ தற்காலிகமாக block "
    "செய்யப் போகிறேன். பிறகு நீங்கள் அதை unblock செய்து கொள்ளலாம்.",
    "readback_block_permanent": "கடைசி எண்கள் {digits} கொண்ட உங்கள் {kind} card-ஐ நிரந்தரமாக block "
    "செய்யப் போகிறேன். இதை மாற்ற முடியாது, நீங்கள் புதிய card வாங்க வேண்டும்.",
    "readback_unblock": "கடைசி எண்கள் {digits} கொண்ட உங்கள் {kind} card-ஐ unblock செய்யப் போகிறேன், அது "
    "மீண்டும் வேலை செய்யும்.",
    "readback_channel_off": "கடைசி எண்கள் {digits} கொண்ட உங்கள் {kind} card-ல் {channel} வசதியை switch "
    "off செய்யப் போகிறேன்.",
    "readback_channel_on": "கடைசி எண்கள் {digits} கொண்ட உங்கள் {kind} card-ல் {channel} வசதியை switch "
    "on செய்யப் போகிறேன்.",
    "go_ahead": "நான் தொடரலாமா?",
    "yes_no": "ஆமாம் அல்லது வேண்டாம் என்று சொல்லுங்கள், அல்லது ஆமாம் என்றால் 1, வேண்டாம் என்றால் 2 அழுத்துங்கள்.",
    "outcome_block_temporary": "முடிந்தது. கடைசி எண்கள் {digits} கொண்ட உங்கள் {kind} card தற்காலிகமாக "
    "block செய்யப்பட்டது.",
    "outcome_block_permanent": "முடிந்தது. கடைசி எண்கள் {digits} கொண்ட உங்கள் {kind} card நிரந்தரமாக "
    "block செய்யப்பட்டது. புதிய card வாங்க நான் உதவ முடியும்.",
    "outcome_unblock": "முடிந்தது. கடைசி எண்கள் {digits} கொண்ட உங்கள் {kind} card unblock செய்யப்பட்டது, "
    "இப்போது மீண்டும் வேலை செய்யும்.",
    "outcome_channel_off": "முடிந்தது. கடைசி எண்கள் {digits} கொண்ட உங்கள் {kind} card-ல் {channel} வசதி "
    "switch off செய்யப்பட்டது.",
    "outcome_channel_on": "முடிந்தது. கடைசி எண்கள் {digits} கொண்ட உங்கள் {kind} card-ல் {channel} வசதி "
    "switch on செய்யப்பட்டது.",
    "reference": "உங்கள் reference number {reference}. SMS-ம் அனுப்பப்பட்டுள்ளது.",
    "declined": "சரி, நான் எந்த மாற்றமும் செய்யவில்லை.",
    "unclear": "மன்னிக்கவும், எனக்குச் சரியாகப் புரியவில்லை.",
    "goodbye": "AU Small Finance Bank-ஐ அழைத்ததற்கு நன்றி. இந்த நாள் உங்களுக்கு இனிய நாளாக அமையட்டும்!",
    "rating": "AU Small Finance Bank-ஐ அழைத்ததற்கு நன்றி. போவதற்கு முன், keypad-ல் 1 முதல் 5 வரை ஒரு "
    "எண்ணை அழுத்தி இந்த call-க்கு rating கொடுங்கள்; 5 தான் மிகச் சிறந்தது. இந்த நாள் உங்களுக்கு இனிய "
    "நாளாக அமையட்டும்!",
    "browser_handoff": "இது demo page-லிருந்து வந்த call, அதனால் இதை எங்கள் சக ஊழியரின் phone-க்கு மாற்ற "
    "முடியாது. உங்கள் கோரிக்கையும் இந்த call-ன் சுருக்கமும் எங்கள் team-க்குச் சென்றுவிட்டன.",
    "desk_unreachable": "மன்னிக்கவும், இப்போது உங்களை team-உடன் இணைக்க முடியவில்லை. உங்கள் கோரிக்கை பதிவு "
    "செய்யப்பட்டுள்ளது, சிறிது நேரம் கழித்து மீண்டும் call செய்யுங்கள்.",
    "readback_incomplete": "முதலில் முழு விவரத்தையும் மீண்டும் சொல்கிறேன், பிறகு நீங்கள் சொல்லுங்கள்.",
    "action_failed": "மன்னிக்கவும், bank system இதை முடிக்கவில்லை, அதனால் எதுவும் மாறவில்லை. நான் மீண்டும் "
    "முயற்சி செய்யலாம், அல்லது உங்களை எங்கள் சக ஊழியருடன் இணைக்கலாம்.",
    "connecting": "உங்களை எங்கள் {team} team-உடன் இணைக்கிறேன். உங்கள் விவரங்கள் அவர்களிடம் இருக்கும், "
    "நீங்கள் மீண்டும் சொல்ல வேண்டியதில்லை.",
}

TELUGU = {
    "verify_instructions": "మీ భద్రత కోసం ఒక చిన్న తనిఖీ. దయచేసి మీ పుట్టిన తేదీని keypad మీద 8 అంకెల్లో, "
    "రోజు, నెల, సంవత్సరం నొక్కి, తర్వాత hash నొక్కండి. లేదా మీ debit card చివరి 4 అంకెలు నొక్కండి.",
    "verified": "ధన్యవాదాలు{name} గారు, మీ గుర్తింపు నిర్ధారణ అయ్యింది.",
    "verify_failed": "ఆ వివరాలు సరిపోలలేదు. దయచేసి మరోసారి ప్రయత్నించండి.",
    "verify_incomplete": "అన్ని అంకెలు అందలేదు. దయచేసి మీ పుట్టిన తేదీలోని 8 అంకెలను, లేదా మీ debit card లోని చివరి 4 అంకెలను, మరోసారి నొక్కి, తర్వాత hash నొక్కండి.",
    "step_up_incomplete": "Code లోని 6 అంకెలు పూర్తిగా అందలేదు. దయచేసి దాన్ని మళ్ళీ keypad మీద నొక్కండి.",
    "verify_locked": "ప్రస్తుతం మీ గుర్తింపును నిర్ధారించలేకపోతున్నాను. మిమ్మల్ని మా సహోద్యోగితో కలపగలను.",
    "not_registered": "మీ వ్యక్తిగత వివరాల కోసం, దయచేసి మీ registered mobile number నుండి call చేయండి. "
    "Products గురించిన ప్రశ్నలకు నేను ఇప్పుడు కూడా సహాయం చేయగలను, లేదా మిమ్మల్ని మా సహోద్యోగితో కలపగలను.",
    "step_up_sent": "మీ registered mobile కి ఒక one-time code పంపాము. దాన్ని keypad మీద నొక్కండి; "
    "నోటితో చెప్పకండి.",
    "step_up_passed": "ధన్యవాదాలు, code సరైనదే.",
    "step_up_failed": "ఆ code సరైనది కాదు.",
    "secret_refused": "దయచేసి OTP, PIN లేదా CVV ఎవరికీ చెప్పకండి. AU ఎప్పుడూ call లో వీటిని అడగదు.",
    "channel_ecom": "online payments",
    "channel_pos": "షాపులో (POS) payments",
    "channel_atm": "ATM withdrawals",
    "readback_block_temporary": "చివరి అంకెలు {digits} ఉన్న మీ {kind} card ని తాత్కాలికంగా block "
    "చేయబోతున్నాను. తర్వాత మీరు దాన్ని unblock చేయించుకోవచ్చు.",
    "readback_block_permanent": "చివరి అంకెలు {digits} ఉన్న మీ {kind} card ని శాశ్వతంగా block "
    "చేయబోతున్నాను. దీన్ని వెనక్కి మార్చలేము, మీరు కొత్త card తీసుకోవాలి.",
    "readback_unblock": "చివరి అంకెలు {digits} ఉన్న మీ {kind} card ని unblock చేయబోతున్నాను, అప్పుడు అది "
    "మళ్ళీ పనిచేస్తుంది.",
    "readback_channel_off": "చివరి అంకెలు {digits} ఉన్న మీ {kind} card లో {channel} switch off "
    "చేయబోతున్నాను.",
    "readback_channel_on": "చివరి అంకెలు {digits} ఉన్న మీ {kind} card లో {channel} switch on చేయబోతున్నాను.",
    "go_ahead": "నేను కొనసాగించనా?",
    "yes_no": "అవును లేదా వద్దు అని చెప్పండి, లేదా అవును అయితే 1, వద్దు అయితే 2 నొక్కండి.",
    "outcome_block_temporary": "పూర్తయింది. చివరి అంకెలు {digits} ఉన్న మీ {kind} card తాత్కాలికంగా block అయ్యింది.",
    "outcome_block_permanent": "పూర్తయింది. చివరి అంకెలు {digits} ఉన్న మీ {kind} card శాశ్వతంగా block "
    "అయ్యింది. కొత్త card తెప్పించుకోవడానికి నేను సహాయం చేయగలను.",
    "outcome_unblock": "పూర్తయింది. చివరి అంకెలు {digits} ఉన్న మీ {kind} card unblock అయ్యింది, ఇప్పుడు "
    "మళ్ళీ పనిచేస్తుంది.",
    "outcome_channel_off": "పూర్తయింది. చివరి అంకెలు {digits} ఉన్న మీ {kind} card లో {channel} switch "
    "off చేశాను.",
    "outcome_channel_on": "పూర్తయింది. చివరి అంకెలు {digits} ఉన్న మీ {kind} card లో {channel} switch on "
    "చేశాను.",
    "reference": "మీ reference number {reference}. SMS కూడా పంపాము.",
    "declined": "సరే, నేను ఏ మార్పూ చేయలేదు.",
    "unclear": "క్షమించండి, నాకు సరిగ్గా అర్థం కాలేదు.",
    "goodbye": "AU Small Finance Bank కి call చేసినందుకు ధన్యవాదాలు. మీ రోజు శుభంగా గడవాలి!",
    "rating": "AU Small Finance Bank కి call చేసినందుకు ధన్యవాదాలు. వెళ్ళే ముందు, దయచేసి keypad మీద 1 "
    "నుండి 5 వరకు ఒక అంకె నొక్కి ఈ call కి rating ఇవ్వండి; 5 అంటే చాలా బాగుంది. మీ రోజు శుభంగా గడవాలి!",
    "browser_handoff": "ఇది demo page నుండి వచ్చిన call, అందుకే దీన్ని మా సహోద్యోగి phone కి పంపలేను. మీ "
    "అభ్యర్థన, ఈ call సారాంశం మా team కి చేరాయి.",
    "desk_unreachable": "క్షమించండి, ఇప్పుడు మిమ్మల్ని team తో కలపలేకపోయాను. మీ అభ్యర్థన నమోదు అయ్యింది, "
    "దయచేసి కొద్దిసేపటి తర్వాత మళ్ళీ call చేయండి.",
    "readback_incomplete": "ముందుగా పూర్తి వివరాలు మళ్ళీ చెబుతాను, తర్వాత మీరు చెప్పండి.",
    "action_failed": "క్షమించండి, bank system దీన్ని పూర్తి చేయలేదు, అందుకే ఏమీ మారలేదు. నేను మళ్ళీ "
    "ప్రయత్నించగలను, లేదా మిమ్మల్ని మా సహోద్యోగితో కలపగలను.",
    "connecting": "మిమ్మల్ని మా {team} team తో కలుపుతున్నాను. మీ వివరాలు వారి దగ్గర ఉంటాయి, మీరు మళ్ళీ "
    "చెప్పాల్సిన అవసరం లేదు.",
}

BENGALI = {
    "verify_instructions": "আপনার সুরক্ষার জন্য একটা ছোট্ট যাচাই। দয়া করে keypad-এ আপনার জন্মতারিখ দিন, মাস, বছর, এই ক্রমে 8 সংখ্যায় টিপুন, তারপর hash টিপুন। অথবা আপনার debit card-এর শেষ 4 সংখ্যা টিপুন।",
    "verified": "ধন্যবাদ{name}, আপনার পরিচয় যাচাই হয়ে গেছে।",
    "verify_failed": "তথ্যগুলো মেলেনি। দয়া করে আরেকবার চেষ্টা করুন।",
    "verify_incomplete": "সব সংখ্যা পাওয়া যায়নি। দয়া করে জন্মতারিখের 8 সংখ্যা, অথবা debit card-এর শেষ 4 "
    "সংখ্যা, আবার টিপুন, তারপর hash টিপুন।",
    "step_up_incomplete": "Code-এর পুরো 6 সংখ্যা পাওয়া যায়নি। দয়া করে আবার keypad-এ টিপুন।",
    "verify_locked": "এই মুহূর্তে আমি আপনার পরিচয় যাচাই করতে পারছি না। আমি আপনাকে আমাদের একজন সহকর্মীর "
    "সঙ্গে যুক্ত করতে পারি।",
    "not_registered": "ব্যক্তিগত তথ্যের জন্য দয়া করে আপনার registered mobile number থেকে call করুন। Products নিয়ে প্রশ্ন থাকলে আমি এখনও সাহায্য করতে পারি, অথবা আপনাকে আমাদের একজন সহকর্মীর সঙ্গে যুক্ত করতে পারি।",
    "step_up_sent": "আপনার registered mobile-এ একটা one-time code পাঠানো হয়েছে। সেটা keypad-এ টিপুন, "
    "মুখে বলবেন না।",
    "step_up_passed": "ধন্যবাদ, code ঠিক আছে।",
    "step_up_failed": "এই code ঠিক নয়।",
    "secret_refused": "দয়া করে OTP, PIN বা CVV কাউকে বলবেন না। AU কখনও call-এ এগুলো চায় না।",
    "channel_ecom": "online payment",
    "channel_pos": "দোকানে (POS) payment",
    "channel_atm": "ATM থেকে টাকা তোলা",
    "readback_block_temporary": "আমি আপনার {kind} card, যার শেষ সংখ্যাগুলো {digits}, সাময়িকভাবে block "
    "করতে যাচ্ছি। পরে আপনি এটা unblock করাতে পারবেন।",
    "readback_block_permanent": "আমি আপনার {kind} card, যার শেষ সংখ্যাগুলো {digits}, চিরতরে block করতে "
    "যাচ্ছি। এটা আর ফেরানো যাবে না, আর আপনাকে নতুন card নিতে হবে।",
    "readback_unblock": "আমি আপনার {kind} card, যার শেষ সংখ্যাগুলো {digits}, unblock করতে যাচ্ছি, যাতে "
    "এটা আবার চলে।",
    "readback_channel_off": "আমি আপনার {kind} card-এ, যার শেষ সংখ্যাগুলো {digits}, {channel} বন্ধ করতে "
    "যাচ্ছি।",
    "readback_channel_on": "আমি আপনার {kind} card-এ, যার শেষ সংখ্যাগুলো {digits}, {channel} চালু করতে "
    "যাচ্ছি।",
    "go_ahead": "আমি কি এগোব?",
    "yes_no": "হ্যাঁ বা না বলুন, অথবা হ্যাঁ হলে 1 আর না হলে 2 টিপুন।",
    "outcome_block_temporary": "হয়ে গেছে। আপনার {kind} card, যার শেষ সংখ্যাগুলো {digits}, সাময়িকভাবে "
    "block হয়ে গেছে।",
    "outcome_block_permanent": "হয়ে গেছে। আপনার {kind} card, যার শেষ সংখ্যাগুলো {digits}, চিরতরে block "
    "হয়ে গেছে। নতুন card আনাতে আমি সাহায্য করতে পারি।",
    "outcome_unblock": "হয়ে গেছে। আপনার {kind} card, যার শেষ সংখ্যাগুলো {digits}, unblock হয়ে গেছে আর "
    "এখন চলছে।",
    "outcome_channel_off": "হয়ে গেছে। আপনার {kind} card-এ, যার শেষ সংখ্যাগুলো {digits}, {channel} বন্ধ "
    "হয়ে গেছে।",
    "outcome_channel_on": "হয়ে গেছে। আপনার {kind} card-এ, যার শেষ সংখ্যাগুলো {digits}, {channel} চালু "
    "হয়ে গেছে।",
    "reference": "আপনার reference number {reference}। একটা SMS-ও পাঠানো হয়েছে।",
    "declined": "ঠিক আছে, আমি কোনো পরিবর্তন করিনি।",
    "unclear": "মাফ করবেন, আমি ঠিক বুঝতে পারিনি।",
    "goodbye": "AU Small Finance Bank-এ call করার জন্য ধন্যবাদ। আপনার দিন শুভ হোক!",
    "rating": "AU Small Finance Bank-এ call করার জন্য ধন্যবাদ। যাওয়ার আগে, দয়া করে keypad-এ 1 থেকে 5-এর "
    "মধ্যে একটা সংখ্যা টিপে এই call-এর rating দিন; 5 সবচেয়ে ভালো। আপনার দিন শুভ হোক!",
    "browser_handoff": "এটা demo page-এর call, তাই আমি এটা কোনো সহকর্মীর phone-এ পাঠাতে পারছি না। আপনার অনুরোধ আর এই call-এর সারাংশ আমাদের team-এর কাছে পৌঁছে গেছে।",
    "desk_unreachable": "মাফ করবেন, এই মুহূর্তে আপনাকে team-এর সঙ্গে যুক্ত করতে পারলাম না। আপনার অনুরোধ লিখে রাখা হয়েছে, দয়া করে একটু পরে আবার call করুন।",
    "readback_incomplete": "আগে আমি পুরোটা আরেকবার বলে দিই, তারপর আপনি বলুন।",
    "action_failed": "মাফ করবেন, bank system এটা শেষ করেনি, তাই কিছুই বদলায়নি। আমি আবার চেষ্টা করতে পারি, "
    "অথবা আপনাকে আমাদের একজন সহকর্মীর সঙ্গে যুক্ত করতে পারি।",
    "connecting": "আমি আপনাকে আমাদের {team} team-এর সঙ্গে যুক্ত করছি। আপনার কথা ওঁদের আগে থেকেই জানা "
    "থাকবে, আপনাকে আবার বলতে হবে না।",
}

GUJARATI = {
    "verify_instructions": "તમારી સુરક્ષા માટે એક નાનકડી ચકાસણી. કૃપા કરીને તમારી જન્મ તારીખ keypad પર 8 "
    "અંકમાં નાખો, દિવસ, મહિનો, વર્ષ, પછી hash દબાવો. અથવા તમારા debit card ના છેલ્લા 4 અંક નાખો.",
    "verified": "આભાર{name}, તમારી ઓળખ થઈ ગઈ છે.",
    "verify_failed": "આ વિગતો મેળ ખાતી નથી. કૃપા કરીને ફરી એક વાર પ્રયત્ન કરો.",
    "verify_incomplete": "બધા અંક મળ્યા નથી. કૃપા કરીને જન્મ તારીખના 8 અંક, અથવા debit card ના છેલ્લા 4 "
    "અંક, ફરીથી નાખો અને પછી hash દબાવો.",
    "step_up_incomplete": "Code ના પૂરા 6 અંક મળ્યા નથી. કૃપા કરીને ફરીથી keypad પર નાખો.",
    "verify_locked": "હું અત્યારે તમારી ઓળખ કરી શકતી નથી. હું તમને અમારા સહકર્મી સાથે જોડી શકું છું.",
    "not_registered": "અંગત માહિતી માટે કૃપા કરીને તમારા registered mobile number પરથી call કરો. "
    "Products વિશેના સવાલોમાં હું અત્યારે પણ મદદ કરી શકું છું, અથવા તમને અમારા સહકર્મી સાથે જોડી શકું છું.",
    "step_up_sent": "તમારા registered mobile પર એક one-time code મોકલ્યો છે. એને keypad પર નાખો, "
    "બોલીને ન કહો.",
    "step_up_passed": "આભાર, code સાચો છે.",
    "step_up_failed": "આ code સાચો નથી.",
    "secret_refused": "કૃપા કરીને OTP, PIN કે CVV કોઈને ન કહો. AU ક્યારેય call પર એ માંગતું નથી.",
    "channel_ecom": "online payment",
    "channel_pos": "દુકાનમાં (POS) payment",
    "channel_atm": "ATM માંથી પૈસા ઉપાડવાનું",
    "readback_block_temporary": "હું તમારું {kind} card, જેના છેલ્લા અંક {digits} છે, થોડા સમય માટે block "
    "કરવા જઈ રહી છું. પછીથી તમે એને unblock કરાવી શકશો.",
    "readback_block_permanent": "હું તમારું {kind} card, જેના છેલ્લા અંક {digits} છે, કાયમ માટે block કરવા "
    "જઈ રહી છું. આ પાછું નહીં થઈ શકે, અને તમારે નવું card લેવું પડશે.",
    "readback_unblock": "હું તમારું {kind} card, જેના છેલ્લા અંક {digits} છે, unblock કરવા જઈ રહી છું, જેથી "
    "એ ફરીથી ચાલે.",
    "readback_channel_off": "હું તમારા {kind} card પર, જેના છેલ્લા અંક {digits} છે, {channel} બંધ કરવા જઈ "
    "રહી છું.",
    "readback_channel_on": "હું તમારા {kind} card પર, જેના છેલ્લા અંક {digits} છે, {channel} ચાલુ કરવા જઈ "
    "રહી છું.",
    "go_ahead": "શું હું આગળ વધું?",
    "yes_no": "હા કે ના બોલો, અથવા હા માટે 1 અને ના માટે 2 દબાવો.",
    "outcome_block_temporary": "થઈ ગયું. તમારું {kind} card, જેના છેલ્લા અંક {digits} છે, થોડા સમય માટે "
    "block થઈ ગયું છે.",
    "outcome_block_permanent": "થઈ ગયું. તમારું {kind} card, જેના છેલ્લા અંક {digits} છે, કાયમ માટે block "
    "થઈ ગયું છે. નવું card મંગાવવામાં હું મદદ કરી શકું છું.",
    "outcome_unblock": "થઈ ગયું. તમારું {kind} card, જેના છેલ્લા અંક {digits} છે, unblock થઈ ગયું છે અને હવે "
    "ચાલે છે.",
    "outcome_channel_off": "થઈ ગયું. તમારા {kind} card પર, જેના છેલ્લા અંક {digits} છે, {channel} બંધ થઈ "
    "ગયું છે.",
    "outcome_channel_on": "થઈ ગયું. તમારા {kind} card પર, જેના છેલ્લા અંક {digits} છે, {channel} ચાલુ થઈ "
    "ગયું છે.",
    "reference": "તમારો reference number {reference} છે. SMS પણ મોકલી દીધો છે.",
    "declined": "ઠીક છે, મેં કોઈ ફેરફાર કર્યો નથી.",
    "unclear": "માફ કરશો, મને બરાબર સમજાયું નહીં.",
    "goodbye": "AU Small Finance Bank ને call કરવા બદલ આભાર. તમારો દિવસ શુભ રહે!",
    "rating": "AU Small Finance Bank ને call કરવા બદલ આભાર. જતાં પહેલાં, કૃપા કરીને keypad પર 1 થી 5 વચ્ચેનો "
    "એક અંક દબાવીને આ call ને rating આપો; 5 સૌથી સારું છે. તમારો દિવસ શુભ રહે!",
    "browser_handoff": "આ demo page નો call છે, એટલે હું એને કોઈ સહકર્મીના phone પર મોકલી શકતી નથી. તમારી વાત "
    "અને આ call નો સારાંશ અમારી team પાસે પહોંચી ગયા છે.",
    "desk_unreachable": "માફ કરશો, હું અત્યારે તમને team સાથે જોડી શકી નથી. તમારી વાત નોંધી લીધી છે, કૃપા કરીને "
    "થોડી વાર પછી ફરી call કરો.",
    "readback_incomplete": "પહેલાં હું આખી વાત ફરીથી કહી દઉં, પછી તમે કહો.",
    "action_failed": "માફ કરશો, bank system એ આ પૂરું કર્યું નથી, એટલે કંઈ બદલાયું નથી. હું ફરી પ્રયત્ન કરી શકું "
    "છું, અથવા તમને અમારા સહકર્મી સાથે જોડી શકું છું.",
    "connecting": "હું તમને અમારી {team} team સાથે જોડી રહી છું. તમારી વાત એમને પહેલેથી ખબર હશે, તમારે ફરી "
    "કહેવું નહીં પડે.",
}

KANNADA = {
    "verify_instructions": "ನಿಮ್ಮ ಸುರಕ್ಷತೆಗಾಗಿ ಒಂದು ಚಿಕ್ಕ ಪರಿಶೀಲನೆ. ದಯವಿಟ್ಟು ನಿಮ್ಮ ಹುಟ್ಟಿದ ದಿನಾಂಕವನ್ನು ದಿನ, ತಿಂಗಳು, ವರ್ಷ ಎಂಬ ಕ್ರಮದಲ್ಲಿ 8 ಅಂಕೆಗಳಾಗಿ keypad ನಲ್ಲಿ ಒತ್ತಿ, ನಂತರ hash ಒತ್ತಿ. ಅಥವಾ ನಿಮ್ಮ debit card ನ ಕೊನೆಯ 4 ಅಂಕೆಗಳನ್ನು ಒತ್ತಿ.",
    "verified": "ಧನ್ಯವಾದಗಳು{name}, ನಿಮ್ಮ ಗುರುತು ದೃಢಪಟ್ಟಿದೆ.",
    "verify_failed": "ಆ ವಿವರಗಳು ಹೊಂದಿಕೆಯಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಇನ್ನೊಮ್ಮೆ ಪ್ರಯತ್ನಿಸಿ.",
    "verify_incomplete": "ಎಲ್ಲಾ ಅಂಕೆಗಳು ಸಿಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಹುಟ್ಟಿದ ದಿನಾಂಕದ 8 ಅಂಕೆಗಳನ್ನು, ಅಥವಾ debit card ನ "
    "ಕೊನೆಯ 4 ಅಂಕೆಗಳನ್ನು, ಮತ್ತೆ ಒತ್ತಿ, ನಂತರ hash ಒತ್ತಿ.",
    "step_up_incomplete": "Code ನ 6 ಅಂಕೆಗಳು ಪೂರ್ತಿಯಾಗಿ ಸಿಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಅದನ್ನು ಮತ್ತೆ keypad ನಲ್ಲಿ ಒತ್ತಿ.",
    "verify_locked": "ಈಗ ನಿಮ್ಮ ಗುರುತನ್ನು ಪರಿಶೀಲಿಸಲು ಆಗುತ್ತಿಲ್ಲ. ನಾನು ನಿಮ್ಮನ್ನು ನಮ್ಮ ಸಹೋದ್ಯೋಗಿಯ ಜೊತೆ ಸಂಪರ್ಕಿಸಬಹುದು.",
    "not_registered": "ವೈಯಕ್ತಿಕ ವಿವರಗಳಿಗಾಗಿ, ದಯವಿಟ್ಟು ನಿಮ್ಮ registered mobile number ನಿಂದ call ಮಾಡಿ. "
    "Products ಬಗ್ಗೆ ಇರುವ ಪ್ರಶ್ನೆಗಳಿಗೆ ನಾನು ಈಗಲೂ ಸಹಾಯ ಮಾಡಬಹುದು, ಅಥವಾ ನಿಮ್ಮನ್ನು ನಮ್ಮ ಸಹೋದ್ಯೋಗಿಯ ಜೊತೆ "
    "ಸಂಪರ್ಕಿಸಬಹುದು.",
    "step_up_sent": "ನಿಮ್ಮ registered mobile ಗೆ ಒಂದು one-time code ಕಳುಹಿಸಲಾಗಿದೆ. ಅದನ್ನು keypad ನಲ್ಲಿ ಒತ್ತಿ; "
    "ಬಾಯಲ್ಲಿ ಹೇಳಬೇಡಿ.",
    "step_up_passed": "ಧನ್ಯವಾದಗಳು, code ಸರಿಯಾಗಿದೆ.",
    "step_up_failed": "ಆ code ಸರಿಯಾಗಿಲ್ಲ.",
    "secret_refused": "ದಯವಿಟ್ಟು OTP, PIN ಅಥವಾ CVV ಯಾರಿಗೂ ಹೇಳಬೇಡಿ. AU ಎಂದಿಗೂ call ನಲ್ಲಿ ಇವುಗಳನ್ನು ಕೇಳುವುದಿಲ್ಲ.",
    "channel_ecom": "online payments",
    "channel_pos": "ಅಂಗಡಿಯಲ್ಲಿ (POS) payments",
    "channel_atm": "ATM withdrawals",
    "readback_block_temporary": "ಕೊನೆಯ ಅಂಕೆಗಳು {digits} ಇರುವ ನಿಮ್ಮ {kind} card ಅನ್ನು ತಾತ್ಕಾಲಿಕವಾಗಿ block "
    "ಮಾಡಲಿದ್ದೇನೆ. ನಂತರ ನೀವು ಅದನ್ನು unblock ಮಾಡಿಸಿಕೊಳ್ಳಬಹುದು.",
    "readback_block_permanent": "ಕೊನೆಯ ಅಂಕೆಗಳು {digits} ಇರುವ ನಿಮ್ಮ {kind} card ಅನ್ನು ಶಾಶ್ವತವಾಗಿ block "
    "ಮಾಡಲಿದ್ದೇನೆ. ಇದನ್ನು ಮತ್ತೆ ಬದಲಾಯಿಸಲು ಆಗುವುದಿಲ್ಲ, ಮತ್ತು ನೀವು ಹೊಸ card ಪಡೆಯಬೇಕಾಗುತ್ತದೆ.",
    "readback_unblock": "ಕೊನೆಯ ಅಂಕೆಗಳು {digits} ಇರುವ ನಿಮ್ಮ {kind} card ಅನ್ನು unblock ಮಾಡಲಿದ್ದೇನೆ, ಆಗ ಅದು ಮತ್ತೆ "
    "ಕೆಲಸ ಮಾಡುತ್ತದೆ.",
    "readback_channel_off": "ಕೊನೆಯ ಅಂಕೆಗಳು {digits} ಇರುವ ನಿಮ್ಮ {kind} card ನಲ್ಲಿ {channel} switch off "
    "ಮಾಡಲಿದ್ದೇನೆ.",
    "readback_channel_on": "ಕೊನೆಯ ಅಂಕೆಗಳು {digits} ಇರುವ ನಿಮ್ಮ {kind} card ನಲ್ಲಿ {channel} switch on "
    "ಮಾಡಲಿದ್ದೇನೆ.",
    "go_ahead": "ನಾನು ಮುಂದುವರಿಯಲೇ?",
    "yes_no": "ಹೌದು ಅಥವಾ ಬೇಡ ಎಂದು ಹೇಳಿ, ಅಥವಾ ಹೌದು ಎಂದರೆ 1, ಬೇಡ ಎಂದರೆ 2 ಒತ್ತಿ.",
    "outcome_block_temporary": "ಆಯಿತು. ಕೊನೆಯ ಅಂಕೆಗಳು {digits} ಇರುವ ನಿಮ್ಮ {kind} card ತಾತ್ಕಾಲಿಕವಾಗಿ block "
    "ಆಗಿದೆ.",
    "outcome_block_permanent": "ಆಯಿತು. ಕೊನೆಯ ಅಂಕೆಗಳು {digits} ಇರುವ ನಿಮ್ಮ {kind} card ಶಾಶ್ವತವಾಗಿ block "
    "ಆಗಿದೆ. ಹೊಸ card ತರಿಸಿಕೊಳ್ಳಲು ನಾನು ಸಹಾಯ ಮಾಡಬಹುದು.",
    "outcome_unblock": "ಆಯಿತು. ಕೊನೆಯ ಅಂಕೆಗಳು {digits} ಇರುವ ನಿಮ್ಮ {kind} card unblock ಆಗಿದೆ, ಈಗ ಮತ್ತೆ ಕೆಲಸ "
    "ಮಾಡುತ್ತದೆ.",
    "outcome_channel_off": "ಆಯಿತು. ಕೊನೆಯ ಅಂಕೆಗಳು {digits} ಇರುವ ನಿಮ್ಮ {kind} card ನಲ್ಲಿ {channel} switch off "
    "ಮಾಡಲಾಗಿದೆ.",
    "outcome_channel_on": "ಆಯಿತು. ಕೊನೆಯ ಅಂಕೆಗಳು {digits} ಇರುವ ನಿಮ್ಮ {kind} card ನಲ್ಲಿ {channel} switch on "
    "ಮಾಡಲಾಗಿದೆ.",
    "reference": "ನಿಮ್ಮ reference number {reference}. SMS ಕೂಡ ಕಳುಹಿಸಲಾಗಿದೆ.",
    "declined": "ಸರಿ, ನಾನು ಯಾವುದೇ ಬದಲಾವಣೆ ಮಾಡಿಲ್ಲ.",
    "unclear": "ಕ್ಷಮಿಸಿ, ನನಗೆ ಸರಿಯಾಗಿ ಅರ್ಥವಾಗಲಿಲ್ಲ.",
    "goodbye": "AU Small Finance Bank ಗೆ call ಮಾಡಿದ್ದಕ್ಕೆ ಧನ್ಯವಾದಗಳು. ನಿಮ್ಮ ದಿನ ಶುಭವಾಗಿರಲಿ!",
    "rating": "AU Small Finance Bank ಗೆ call ಮಾಡಿದ್ದಕ್ಕೆ ಧನ್ಯವಾದಗಳು. ಹೋಗುವ ಮೊದಲು, ದಯವಿಟ್ಟು keypad ನಲ್ಲಿ 1 ರಿಂದ "
    "5 ರವರೆಗೆ ಒಂದು ಅಂಕೆ ಒತ್ತಿ ಈ call ಗೆ rating ಕೊಡಿ; 5 ಅಂದರೆ ತುಂಬಾ ಚೆನ್ನಾಗಿದೆ. ನಿಮ್ಮ ದಿನ ಶುಭವಾಗಿರಲಿ!",
    "browser_handoff": "ಇದು demo page ನಿಂದ ಬಂದ call, ಆದ್ದರಿಂದ ಇದನ್ನು ನಮ್ಮ ಸಹೋದ್ಯೋಗಿಯ phone ಗೆ ಕಳುಹಿಸಲು "
    "ಆಗುವುದಿಲ್ಲ. ನಿಮ್ಮ ವಿನಂತಿ ಮತ್ತು ಈ call ನ ಸಾರಾಂಶ ನಮ್ಮ team ಗೆ ತಲುಪಿವೆ.",
    "desk_unreachable": "ಕ್ಷಮಿಸಿ, ಈಗ ನಿಮ್ಮನ್ನು team ಜೊತೆ ಸಂಪರ್ಕಿಸಲು ಆಗಲಿಲ್ಲ. ನಿಮ್ಮ ವಿನಂತಿ ದಾಖಲಾಗಿದೆ, ದಯವಿಟ್ಟು "
    "ಸ್ವಲ್ಪ ಸಮಯದ ನಂತರ ಮತ್ತೆ call ಮಾಡಿ.",
    "readback_incomplete": "ಮೊದಲು ಪೂರ್ತಿ ವಿವರವನ್ನು ಮತ್ತೆ ಹೇಳುತ್ತೇನೆ, ನಂತರ ನೀವು ಹೇಳಿ.",
    "action_failed": "ಕ್ಷಮಿಸಿ, bank system ಇದನ್ನು ಪೂರ್ಣಗೊಳಿಸಲಿಲ್ಲ, ಆದ್ದರಿಂದ ಏನೂ ಬದಲಾಗಿಲ್ಲ. ನಾನು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಬಹುದು, "
    "ಅಥವಾ ನಿಮ್ಮನ್ನು ನಮ್ಮ ಸಹೋದ್ಯೋಗಿಯ ಜೊತೆ ಸಂಪರ್ಕಿಸಬಹುದು.",
    "connecting": "ನಿಮ್ಮನ್ನು ನಮ್ಮ {team} team ಜೊತೆ ಸಂಪರ್ಕಿಸುತ್ತಿದ್ದೇನೆ. ನಿಮ್ಮ ವಿವರಗಳು ಅವರ ಬಳಿ ಇರುತ್ತವೆ, ನೀವು ಮತ್ತೆ "
    "ಹೇಳಬೇಕಾಗಿಲ್ಲ.",
}

NATIVE: dict[str, dict[str, str]] = {
    "mr": MARATHI,
    "pa": PUNJABI,
    "ta": TAMIL,
    "te": TELUGU,
    "bn": BENGALI,
    "gu": GUJARATI,
    "kn": KANNADA,
}


def native(lang: str, key: str, **values: str) -> str | None:
    """The sentence in a preview language, or None for English, Hindi and anything else."""
    table = NATIVE.get(lang)
    return table[key].format(**values) if table else None
