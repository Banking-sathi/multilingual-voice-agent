"""A short note to the LLM for the few turns where the caller's words are easily misread.

These are not in the system prompt: on 27 Dec 2026 the same lines added there made the agent ask
"regular or senior citizen?" at a plain FD question in 14 of 15 tries. A note is seen only when it
applies. It guides the wording and the order of steps; the control layer still decides everything.
"""

import re

from aus_agent.language import asks_only_for_language, asks_to_wait

# "I sent 5,000 to a friend, did she get it?" A payment already made, and a question about it.
_SENT = re.compile(
    r"\b(?:i|we)(?:'ve|’ve|\s+have)?\s+(?:just\s+|already\s+)?"
    r"(?:sent|transferred|paid|made\s+an?\s+(?:transfer|payment))\b"
    r"|(?:\btransfer\b|ट्रांसफर|\bsend\b|\bpayment\b|\bpay\b)\s*"
    r"(?:kiya|kiye|kiya\s+tha|kar\s+diy[ae]|की\s+थी|किया|किए|किये|कर\s+दि[एय])"
    r"|\bbhej[ae]\b|भेजे|भेजा|\bbhej\s+diy[ae]|भेज\s+दि[एय]",
    re.IGNORECASE,
)
_ARRIVED = re.compile(
    r"\breceiv|\bget\s+(?:it|the|them|that)\b|\bgot\s+(?:it|the|them|that)\b|\breach|\barriv"
    r"|\b(?:go|gone|went)\s+through\b|\bcredited\b"
    r"|\bmil(?:a|e|i|\s+gay[ae]|\s+gaya)\b|मिले|मिला|मिल\s+ग|\bpahu[n]?ch|पहुँच|पहुंच",
    re.IGNORECASE,
)
_NOT_MINE = re.compile(r"\bsalary\b|सैलरी|\brefund\b|रिफंड|\bcashback\b", re.IGNORECASE)

# "I want to keep 5 lakh for one year, what are the options?" An amount and a period: the options
# alone leave out what the caller needs to choose between them.
_AMOUNT = re.compile(r"\b(?:lakhs?|lacs?|crores?)\b|लाख|करोड़|\d[\d,]{3,}", re.IGNORECASE)
_PERIOD = re.compile(
    r"\b(?:months?|years?|days?|saal|mahin[ae]|din)\b|साल|वर्ष|महीन|दिन", re.IGNORECASE
)
_KEEP = re.compile(
    r"\b(?:keep|deposit|invest|park|put|save|fd|rd)\b|\bjama\b|\brakhn?a\b"
    r"|जमा|रखना|रखने|रखूँ|निवेश|डालना",
    re.IGNORECASE,
)
_NOT_DEPOSIT = re.compile(
    r"\b(?:loans?|emi|fund|insurance|balance|sent|transfer\w*|break|broke)\b|लोन", re.IGNORECASE
)

# "Fixed deposit की जानकारी दीजिए": the product, not the caller's own deposit.
_ABOUT = re.compile(
    r"^\W*(?:(?:please|जी|मुझे|आप)\s+)*(?:tell\s+me\s+about|what\s+is|what\s+are|explain)?\s*"
    r"(?:a\s+|an\s+|the\s+|your\s+)?"
    r"(?:fixed\s+deposits?|FDs?|recurring\s+deposits?|RDs?|savings?\s+accounts?|home\s+loans?"
    r"|gold\s+loans?|car\s+loans?|business\s+loans?)"
    r"\s*(?:(?:के\s+बारे\s+में|की)\s*(?:जानकारी\s*)?"
    r"(?:बताइए|बताइये|बताओ|दीजिए|दीजिये|दो|दे\s+दीजिए|चाहिए)?)?\W*$",
    re.IGNORECASE,
)

# "Vetta credit card" is sometimes written "बेटा, credit card"; an elder may also say just that.
_BETA = re.compile(r"बेटा\W{1,3}(?:credit\s+card|क्रेडिट\s+कार्ड)", re.IGNORECASE)

PAYMENT_MADE_NOTE = (
    "The caller asks about a payment they have already made. It is not a request to send money. "
    "Look before you say anything about it: if they are not verified, call start_verification "
    "now; then get_recent_transactions with type debit, the amount and the period. Say whether "
    "that payment is on record. Only then say that you cannot see the other person's account, "
    "and offer our team."
)
DEPOSIT_RATE_NOTE = (
    "The caller names an amount and a period to keep money for. Call get_rate for a fixed deposit "
    "of that amount and period, and give that rate along with the options."
)
ABOUT_NOTE = (
    "The caller asks about this product in general, not about one they hold. Do not verify them. "
    "Give the short overview."
)
BETA_NOTE = (
    'Speech recognition may have written "Vetta" as "बेटा". If the caller wants to know something '
    "about a credit card, ask only whether they mean the Vetta credit card. If it is about "
    "their own card, such as a block or the dues, ignore this note."
)


# "Tell me about gold loans": the prompt asks for four short sentences, and the LLM wrote four long
# ones. Of 103 such answers saved on 27 Dec 2026, 37 took over 15 seconds to say and the longest
# took 31. Nobody on a phone keeps that in mind, and a person would have stopped to ask.
_GENERAL = re.compile(
    r"\b(?:tell|know|explain|details?|information)\b[^.?!]{0,20}\babout\b|\bdetails? of\b"
    r"|के बारे में|की जानकारी|\bke ba+re me|\bki ja+nka+ri"
    r"|^\W*what (?:is|are) (?:a |an |the |your )?[\w\s()-]{2,30}\?*$",
    re.IGNORECASE,
)
_ONE_POINT = re.compile(
    r"\b(?:rates?|interest|fees?|charges?|markup|minimum|balance|emi|due|status|limit|eligib\w*"
    r"|document\w*|transactions?|complaint|my|mera|meri|mere)\b|फीस|फ़ीस|ब्याज|मेर[ाीे]|अपन[ाीे]",
    re.IGNORECASE,
)
SPOKEN_LENGTH_NOTE = (
    "The caller will hear this answer, not read it. Use at most 40 words in all: what it is or who "
    "it is for, the two or three facts that matter most, and a short question offering two more "
    "things. Leave the rest for when they ask."
)
WAIT_NOTE = (
    "The caller asks you to wait while they do something. Call no tool and ask nothing. Say only "
    '"जी, आराम से। मैं यहीं हूँ।" (in English: "Sure, take your time.").'
)
SAY_IT_IN_THIS_LANGUAGE_NOTE = (
    "The caller asks only for the language. If you have told them something, say your last answer "
    "again now in the new language, shorter. Do not say that you can speak it and do not ask how "
    "you can help. Only if they have not asked anything yet, say yes and ask how you can help."
)
# "LRD", "LAP" and "LAV" were all written "LIT", which is a credit card (29 Dec 2026).
_LIT_IS_NO_LOAN = re.compile(
    r"\bLIT\b(?!\s+(?:credit\s+)?card|\s+(?:क्रेडिट\s+)?कार्ड)[^.?!।]*(?:\bloan\b|\bproperty\b|गाड़ी|गाड़ी|\bgaadi\b)",
    re.I,
)
LIT_NOTE = (
    "LIT is a credit card, not a loan, so speech recognition probably wrote it for a short form: "
    "LAV (Loan Against Vehicle), LAP (Loan Against Property) or LRD (Lease Rental Discounting). "
    "If their words fit one of these, answer about that loan and name it in full. If they do not, "
    "ask which of the three they mean."
)
# "Do you know why I called last time?" got "I cannot see that", with no look (29 Dec 2026).
_EARLIER_CALL = re.compile(
    r"\b(?:last|previous|earlier|yesterday|before|pehle|pichhl[ie]|kal)\b.{0,40}\bcall(?:ed)?\b"
    r"|\bcall(?:ed)?\b.{0,30}\b(?:last time|before|earlier|yesterday|pehle|kal)\b"
    r"|(?:पहले|पिछली|पिछले|पिछला|कल|last).{0,30}(?:\bcall\b|कॉल)"
    r"|(?:\bcall\b|कॉल).{0,20}(?:पहले|पिछली|कल(?![\u0900-\u0963]))"
    r"|(?:शिकायत|\b(?:complaint|complained|dispute|shikayat)\b).{0,40}"
    r"(?:क्या हुआ|\bstatus\b|\bthi\b|थी|\bkya hua\b|\bhappened\b|\byesterday\b|\blast week\b)"
    r"|\b(?:status|happened)\b.{0,30}\b(?:complaint|dispute)\b",
    re.I,
)
EARLIER_CALL_NOTE = (
    "If the caller asks about an earlier call, complaint or request of theirs, the bank has the "
    "record. This is a clear question: do not ask them to say it again. If they are not "
    "verified yet, call start_verification now; once they are, call get_past_requests and answer "
    "from it. Never say you cannot see it before you have looked."
)
_SIF = re.compile(r"\bSIF\b|\bdistributor", re.I)
NO_MORE_ON_SIF_NOTE = (
    "About SIF the approved content has only this: the bank is a registered SIF distributor, with "
    "its ARN number and dates. Do not offer SIF details or ask if they want to know more about "
    "SIF, and do not mention the wealth desk unless they ask for more. If they want to know what "
    "SIF is, say we do not have that and offer the wealth desk."
)


# The same questions in the preview languages (29 Dec 2026): without them "tell me about gold loans"
# was answered in 55 to 75 words in all seven.
_NATIVE_GENERAL = re.compile(
    r"बद्दल|विषयी|माहिती|ਬਾਰੇ|ਜਾਣਕਾਰੀ|பற்றி|பத்தி|விவரம்|தகவல்|గురించి|వివరాలు|সম্পর্কে|ব্যাপারে|বিষয়ে|তথ্য"
    r"|વિશે|માહિતી|ಬಗ್ಗೆ|ಮಾಹಿತಿ"
)
_NATIVE_ONE_POINT = re.compile(
    r"व्याज|फी(?![\u0900-\u0963])|शुल्क|माझ|ਵਿਆਜ|ਫੀਸ|ਮੇਰ|வட்டி|கட்டண|(?<!\S)என்(?!\S)|என்னோட|என்னுடைய"
    r"|వడ్డీ|ఫీజు|(?<!\S)నా(?!\S)|সুদ|ফি(?![\u0980-\u09ff])|আমার|વ્યાજ|ફી(?![\u0a80-\u0aff])|માર[ાીોું]|ಬಡ್ಡಿ|ಶುಲ್ಕ|ನನ್ನ"
)
_CALL = r"(?:\bcall\b|कॉल|ਕਾਲ|கால்|కాల్|কল|ફોન|કૉલ|કોલ|ಕರೆ|ಕಾಲ್)"
_LAST_TIME = (
    r"(?:मागच्या|मागील|गेल्या|यापूर्वी|आधी|ਪਿਛਲ|ਪਹਿਲਾਂ|போன\s+(?:தடவை|முறை|வாட்டி)|கடந்த|முன்பு|முன்னாடி"
    r"|పోయినసారి|గతంలో|గత|ఇంతకు\s*ముందు|ముందు|আগের|আগে|গতবার|গত|ગઈ|ગયા|અગાઉ|પહેલાં|ಕಳೆದ|ಹಿಂದಿನ|ಹಿಂದೆ|ಮೊದಲು)"
)
_NATIVE_EARLIER_CALL = re.compile(
    rf"{_LAST_TIME}.{{0,40}}{_CALL}|{_CALL}.{{0,30}}{_LAST_TIME}", re.IGNORECASE
)


def hints(text: str) -> list[str]:
    if asks_to_wait(text):
        return [WAIT_NOTE]
    notes = []
    if asks_only_for_language(text):
        notes.append(SAY_IT_IN_THIS_LANGUAGE_NOTE)
    if _LIT_IS_NO_LOAN.search(text):
        notes.append(LIT_NOTE)
    if _EARLIER_CALL.search(text) or _NATIVE_EARLIER_CALL.search(text):
        notes.append(EARLIER_CALL_NOTE)
    if _SIF.search(text):
        notes.append(NO_MORE_ON_SIF_NOTE)
    if _SENT.search(text) and _ARRIVED.search(text) and not _NOT_MINE.search(text):
        notes.append(PAYMENT_MADE_NOTE)
    if all(p.search(text) for p in (_AMOUNT, _PERIOD, _KEEP)) and not _NOT_DEPOSIT.search(text):
        notes.append(DEPOSIT_RATE_NOTE)
    if _ABOUT.search(text) and len(text.split()) >= 3:
        notes.append(ABOUT_NOTE)
    one_point = _ONE_POINT.search(text) or _NATIVE_ONE_POINT.search(text)
    if (_GENERAL.search(text) or _NATIVE_GENERAL.search(text)) and not one_point:
        notes.append(SPOKEN_LENGTH_NOTE)
    if _BETA.search(text):
        notes.append(BETA_NOTE)
    return notes
