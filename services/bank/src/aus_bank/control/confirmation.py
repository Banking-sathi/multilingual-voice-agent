"""Decide yes / no / unclear from the caller's raw words or a keypad press.

The LLM never asserts consent. Pipeline code attaches the caller's last transcript and whether
the read-back finished playing; this module decides with fixed word lists for English, Hindi
(Devanagari and Roman) and Hinglish. A mixed or hedged reply is `unclear`, never `yes`.

Two strengths:
- `classify_text`: which way a reply leans. Enough to end a call or to offer a colleague.
- `classify_reply`: may this card action run? The whole reply must read as agreement to the
  action that was read back. A word we do not know is asked about again, and a reply that names
  another card or another action is `other`: it never runs the one on hold.

In a preview language the same rules run with that language's own words added (`native_words`,
decision 135), because its read-back is now in that language too.
"""

import re
from enum import StrEnum

from aus_bank.control.native_words import ANY_NO, ANY_YES, Words, in_latin, language_words, nfc
from aus_shared.api import TurnEvidence
from aus_shared.banking import CardAction, CardChannel, CardKind


class Reply(StrEnum):
    YES = "yes"
    NO = "no"
    UNCLEAR = "unclear"
    OTHER = "other"  # names another card or action than the one read back


YES = {
    "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "confirmed", "correct",
    "right", "proceed", "haan", "haa", "han", "haanji", "hanji", "ji", "jee", "bilkul",
    "sahi", "theek", "thik", "kardo", "karo", "kariye", "kijiye", "kar", "do", "please",
    "हाँ", "हां", "हा", "जी", "ठीक", "बिल्कुल", "सही", "करो", "कर", "दो", "कीजिए", "करिए",
    "कर दो", "go", "ahead",
}  # fmt: skip
NO = {
    "no", "nope", "nah", "dont", "don't", "cancel", "stop", "nahi", "nahin", "nai", "na",
    "mat", "ruko", "ruk", "rukiye", "रद्द",
    "नहीं", "नही", "ना", "मत", "रुको", "रुकिए", "मना",
    # Negators (security review, 22 Dec): "not okay", "I'm not sure", "that's wrong", and
    # Marathi नाही / नको. With a yes word beside them the reply is unclear, never yes.
    "not", "never", "wrong", "isn't", "isnt", "galat", "गलत", "नाही", "नको", "nako",
}  # fmt: skip
# Words that turn a yes into a question or a condition.
HEDGES = {
    "but", "wait", "which", "what", "why", "lekin", "par", "magar", "kaunsa", "kaun", "kya",
    "kyun", "pehle", "लेकिन", "पर", "मगर", "कौनसा", "कौन", "क्या", "क्यों", "पहले",
    # Postponed or doubtful: "do it later", "maybe", "hold on", "first tell me", "kal".
    "later", "maybe", "perhaps", "hold", "first", "before", "tomorrow", "mind",
    "baad", "kal", "shayad", "बाद", "कल", "शायद",
}  # fmt: skip
# Words that carry no answer and may appear in either kind of reply.
FILLER = {"do", "kar", "ji", "please", "go", "ahead", "दो", "कर", "जी",
          "karo", "kariye", "kijiye", "करो", "कीजिए", "करिए"}  # fmt: skip
YES_PHRASES = ("go ahead", "do it", "kar do", "kar dijiye", "kar dena", "kar dijie",
               "कर दो", "कर दीजिए", "theek hai", "thik hai", "ठीक है")  # fmt: skip
NO_PHRASES = ("do not", "don't", "mat karo", "mat kijiye", "rehne do", "rahne do",
              "मत करो", "रहने दो", "nahi karna", "नहीं करना")  # fmt: skip

_TOKEN = re.compile(r"[\w'ऀ-ॣ०-ॿ]+")  # not the danda, ।


def classify_text(text: str) -> Reply:
    lowered = text.lower()
    if "?" in lowered:
        return Reply.UNCLEAR
    tokens = _TOKEN.findall(lowered)
    if not tokens:
        return Reply.UNCLEAR
    no = any(t in NO for t in tokens) or any(p in lowered for p in NO_PHRASES)
    yes = any(t in YES and t not in FILLER for t in tokens) or (
        any(p in lowered for p in YES_PHRASES) and not no
    )
    native = {nfc(w) for w in _WORDS.findall(lowered)}
    no, yes = no or bool(native & ANY_NO), yes or bool(native & ANY_YES)
    hedge = any(t in HEDGES for t in tokens)
    if no and not yes:
        return Reply.NO
    if yes and not no and not hedge:
        return Reply.YES
    return Reply.UNCLEAR


# --- consent to a card action -----------------------------------------------------------------
# Found in review, 26 Dec 2026: any "yes" word with no word from HEDGES beside it ran the action,
# so "haan boliye" (go on, speak), "okay, let me think", "haan ek minute" and, with a debit card
# read back, "yes, credit card" all did. Here the reply is an allow list, not a block list.


def _set(text: str) -> frozenset[str]:
    return frozenset(text.split())


# A yes by itself. The preview languages have their own lists (native_words).
_CLEAR = _set(
    "yes yess yeah yep yup sure absolutely definitely certainly confirm confirmed proceed agree "
    "agreed haan haa han ha haanji hanji hnji bilkul pakka zaroor zarur "
    "हाँ हां हा हाँजी हांजी बिल्कुल बिलकुल पक्का ज़रूर जरूर यस कन्फर्म"
)
# Words people also use for "I heard you": a yes only when nothing else is said with them.
_SOFT = _set("ok okay okey right correct fine alright sahi theek thik ji jee ठीक सही जी ओके")
_POLITE = _set("sir madam mam maam ma'am please pls ji hai h that's thats है जी सर मैडम प्लीज")
# "Do it", in so many words. Matched as whole words.
_DO_IT = re.compile(
    r"(?<![\w\u0900-\u0963\u0966-\u0dff])"
    r"(?:go ahead|(?:please )?do (?:it|that|so)|of course|please do"
    r"|(?:un)?block (?:it|this|that|kar|कर)|(?:turn|switch) (?:it|this|that|them) (?:on|off)"
    r"|k(?:a)?r ?(?:do|dijiye|dijie|dijiyega|dena|den|dein|de)|kar(?:wa|va) ?(?:do|dijiye|dijie)"
    r"|kar(?:na|ni|wana|wani|vana|vani) (?:hai|h)|aage badh\w*"
    r"|कर ?(?:दो|दीजिए|दीजिये|दीजिएगा|देना|दें|दे)|करवा ?(?:दो|दीजिए|दीजिये)"
    r"|kar(?:o|iye)|kijiye|करो|करिए|कीजिए|कीजिये"
    r"|(?:करना|करनी|करवाना|करवानी) है|आगे बढ़\S*|आगे बढ\S*)(?![\w\u0900-\u0963\u0966-\u0dff])"
)
# Words that add nothing to a yes and take nothing from it.
_NEUTRAL = (
    _CLEAR
    | _SOFT
    | _POLITE
    | _set(
        "it this that the my your a card cards debit credit account now right immediately quickly "
        "i we you can may want to like would am is it's its do go ahead and also too both for me "
        "of course on off turn switch block unblock blocked unblocked enable disable permanently "
        "permanent temporarily temporary online payment payments shopping shop pos atm cash "
        "withdrawal withdrawals ecommerce e commerce e-commerce service services them so thank "
        "thanks ending "
        "aap ap ko ka ki ke se mera meri mere mujhe main mein is us isko usko ise use isse usse "
        "yeh ye wo woh vo abhi jaldi turant bhai bhaiya aur bhi saath sath hi dono kar karo kariye "
        "kijiye kardo krdo kr do de den dein dijiye dijie dijiyega dena karna karni karwa karva "
        "karwana karwani kardijiye band bandh chalu chaloo aage badhiye badho badhao badhaiye toh "
        "आप को का की के से मेरा मेरी मेरे मुझे मैं में इस उस इसको उसको इसे उसे ये यह वो वह अभी जल्दी "
        "तुरंत भाई और भी साथ ही दोनों कर करो करिए कीजिए कीजिये दो दे दें दीजिए दीजिये दीजिएगा देना "
        "wala wali waala waali वाला वाली chahiye चाहिए be good great nice helpful hatao hata "
        "hatado hataiye khol kholo remove lift now "
        "filhaal filhal liye "
        "हटा हटाओ हटाइए खोल खोलो फिलहाल फ़िलहाल लिए "
        "करना करनी करवा करवाना करवानी बंद चालू आगे बढ़िए बढ़ो बढ़ें बढ़ाइए बढिए तो कार्ड डेबिट क्रेडिट "
        "ब्लॉक अनब्लॉक ऑन ऑफ ऑनलाइन पेमेंट एटीएम सर्विस धन्यवाद हूँ हूं"
    )
)
# Why the caller wants it: these may stand beside a yes; any other unknown word may not. The
# second set only counts together with one of the first ("haan ho gaya" gives no reason).
_REASONS = _set("lost stolen missing misplaced theft fraud kho gum chori खो गुम चोरी फ्रॉड")
_REASON_WORDS = _REASONS | _set(
    "gone got was has been ho gaya gayi gayee gaye hua hui hogaya हो गया गयी गई हुआ हुई"
)
_AGAIN = _set("phir fir wapas again फिर वापस")  # only with "do it": "haan phir se" asks to repeat
# With one of these the reply is not an answer yet, whatever else it says.
_NOT_YET = _set(
    "boliye bolo bolie boliyega hello hallo suno suniye sun soch sochna sochne think check repeat "
    "minute min second sec seconds question sawal sawaal understand understood samjha samjhi "
    "samajh hear heard said say says bola bole boli kaha who whose when where how kab kahan "
    "kaise kitna kitne kitni other another different dusra doosra dusri doosri dusre if agar "
    "unless until will going gonna let bye goodbye alvida instead suppose guess probably mistake "
    "galti he she "
    "बोलिए बोलो सुनो सुनिए सुन सोच सोचने मिनट सेकंड सवाल समझा समझी समझ बोला बोले कहा कब कहाँ कहां "
    "कैसे कितना कितने कितनी दूसरा दूसरी दूसरे अगर बाय अलविदा हेलो हैलो गलती"
)
_ASKING = _set(
    "is are can could will would should shall what which who how when why does did kya क्या"
)
# "Why not, do it" agrees; so does "no problem".
_NO_PROBLEM = re.compile(
    r"\bwhy not\b|\bky[ou]+n? ?nah?in?\b|क्यों नहीं"
    r"|\bno (?:problem|issues?|worries)\b|\bkoi (?:baat|dikkat|problem) nahi\b"
    r"|कोई (?:बात|दिक्कत) नहीं"
)
# "Leave it", in so many words.
_DROP_IT = re.compile(
    r"\bdecline\b|\bleave it\b|\bbilkul nahi|\bch?ho[dr]+ (?:do|dijiye|den)\b"
    r"|\bjaa?ne (?:do|dijiye)\b"
    r"|बिल्कुल नहीं|बिलकुल नहीं|छोड़ (?:दो|दीजिए|दें)|छोड (?:दो|दीजिए)|जाने (?:दो|दीजिए)"
)
_HARD_NO = _set("mat cancel stop dont don't not never मत रद्द मना")
_THIS_IS_ME = re.compile(r"\b(?:this|it)(?: is|'s) (?:me|my)\b|\bmain (?:hi )?bol\b")
_WORDS = re.compile(r"[\w'\u0900-\u0963\u0966-\u0dff]+")  # Indian vowel signs are not \w
_MORE = _set("also too and both aur bhi saath sath dono और भी साथ दोनों")

_UNBLOCK = re.compile(
    r"\bun[\s-]?(?:block|lock)|अन[\s-]?ब्लॉक|अनलॉक"
    # "Block hata do", "remove the block", "khol do"
    r"|\bblock\w*(?: ko| se)? (?:hat[ae]\w*|khol\w*|nikal\w*)|\b(?:remove|lift)\b.{0,12}\bblock"
    r"|ब्लॉक(?: को| से)? (?:हट|खोल|निकाल)[^\s।]*|\bkhol (?:do|dijiye)\b|खोल (?:दो|दीजिए)"
)
_BLOCK = re.compile(r"\bblock|ब्लॉक")
_ON = re.compile(
    r"\b(?:turn|switch) (?:it |this |that |them )?on\b|\bon (?:kar|कर)|\bchal[ou]+\b|\benable\b"
    r"|चालू|ऑन कर"
)
_OFF = re.compile(
    r"\b(?:turn|switch) (?:it |this |that |them )?off\b|\boff (?:kar|कर)|\bband\b|\bdisable\b"
    r"|बंद|ऑफ कर"
)
_PERMANENT = re.compile(r"permanent|परमानेंट|hamesha|हमेशा")
_TEMPORARY = re.compile(
    r"temporar|टेम्परेरी|टेंपरेरी|thodi der|थोड़ी देर|for now|(?:abhi|अभी) (?:ke|के) (?:liye|लिए)"
    r"|filhaal|filhal|फिलहाल|फ़िलहाल"
)
# On a card block these are about something else: "yes, block my account".
_NOT_THE_CARD = _set("account accounts payment payments transaction transactions अकाउंट पेमेंट खाता")
_WANTS_TO_PAY = re.compile(r"payments? (?:kar(?!d)|do\b)|पेमेंट कर|\b(?:do|make) (?:\w+ )?payment")
_KINDS = {CardKind.DEBIT: re.compile(r"debit|डेबिट"), CardKind.CREDIT: re.compile(r"credit|क्रेडिट")}
_CHANNELS = {
    CardChannel.ECOM: re.compile(r"online|e[\s-]?commerce|internet|ऑनलाइन"),
    CardChannel.POS: re.compile(r"\bpos\b|\bshops?\b|swipe|dukaan|दुकान"),
    CardChannel.ATM: re.compile(r"\batm\b(?! card)|cash|एटीएम(?! कार्ड)"),
}


# Speech-to-text wrote "On कर दो" for "haan, kar do" (simulated call, 26 Dec 2026). On its own it
# is neither a yes nor another request: the caller is asked again.
_ON_OR_HAAN = re.compile(
    r"\W*(?:on|ऑन|ऑन)\W+(?:(?:कर|kar|kr)\s?)(?:दो|दें|दे|दीजिए|दीजिये|do|de|dijiye|dena)\W*",
    re.IGNORECASE,
)
_TURNS_ON = (CardAction.CHANNEL_ON, CardAction.UNBLOCK)


def _names_other_action(action: CardAction, said: str) -> bool:
    """Does the reply name an opposite or different action?"""
    unblock, on, off = _UNBLOCK.search(said), _ON.search(said), _OFF.search(said)
    block = _BLOCK.search(_UNBLOCK.sub(" ", said))
    if action is CardAction.UNBLOCK:
        return bool(block or off) and not (unblock or on)
    if action is CardAction.CHANNEL_ON:
        return bool(off or block) and not on
    if action is CardAction.CHANNEL_OFF:
        return bool(on or unblock) and not off
    other_kind = _PERMANENT if action is CardAction.BLOCK_TEMPORARY else _TEMPORARY
    same_kind = _TEMPORARY if action is CardAction.BLOCK_TEMPORARY else _PERMANENT
    changed = other_kind.search(said) and not same_kind.search(said)
    return bool(unblock or changed or (on and not (block or off)))


def _names_another(options: dict, on_hold: object, said: str) -> bool:
    named = {k for k, pattern in options.items() if pattern.search(said)}
    return bool(named) and on_hold not in named


_NO_WORDS = Words(*(frozenset(),) * 5, person="")
# Marathi "हो ना", "करा ना": "of course", "do it, please". Not the Hindi "ना" (no).
_MARATHI_TAG = re.compile(r"(हो|होय|करा|द्या|टाका)\s+ना(?![\u0900-\u0963\u0966-\u0dff])")
_CLAUSES = re.compile(r"[,.!;।|]")


def _native_no(said: str, native: Words) -> Reply:
    """A reply with a "no" in it, in a preview language. "No, block it" says both: asked again.
    "Don't do it" is one clause, and a no."""
    clauses = [set(_WORDS.findall(c)) for c in _CLAUSES.split(said)]
    agrees = native.clear | native.do_it | _CLEAR
    both = any(c & agrees and not c & native.no for c in clauses)
    clear_too = any(c & (native.clear | _CLEAR) for c in clauses)
    return Reply.UNCLEAR if both or clear_too else Reply.NO


def _consent(
    text: str,
    action: CardAction | None,
    kind: CardKind | None,
    channel: CardChannel | None,
    last4: str | None,
    lang: str = "",
) -> Reply:
    native = language_words(lang) or _NO_WORDS
    if native is not _NO_WORDS:
        text = in_latin(text)
        text = _MARATHI_TAG.sub(r"\1", text) if lang == "mr" else text
    said = _NO_PROBLEM.sub(" ", text.lower())
    words = _WORDS.findall(said)
    if "?" in said or not words or words[0] in _ASKING:
        return Reply.UNCLEAR
    if _DROP_IT.search(said):
        return Reply.NO
    if any(w in native.no for w in words):
        return _native_no(said, native)
    if classify_text(said) is Reply.NO:
        # "Nahi, block kar do" says no and do it: asked again. "Nahi karna hai" is a no.
        do_it = _DO_IT.search(said)
        before = _WORDS.findall(said[: do_it.start()])[-1:] if do_it else []
        verb_denied = bool(before) and before[0] in NO and do_it.group()[:2] in ("ka", "kr", "कर")
        if do_it and not verb_denied and not any(w in _HARD_NO for w in words):
            return Reply.UNCLEAR
        return Reply.NO
    if _THIS_IS_ME.search(said):
        return Reply.UNCLEAR
    if any(w in NO or w in HEDGES or w in _NOT_YET for w in words):
        return Reply.UNCLEAR

    blocking = action in (CardAction.BLOCK_TEMPORARY, CardAction.BLOCK_PERMANENT)
    if (blocking or action is CardAction.UNBLOCK) and any(w in _NOT_THE_CARD for w in words):
        return Reply.UNCLEAR
    if action is CardAction.CHANNEL_OFF and _WANTS_TO_PAY.search(said):
        return Reply.UNCLEAR

    clear = any(w in _CLEAR or w in native.clear for w in words)
    told = bool(_DO_IT.search(said)) or any(w in native.do_it for w in words)
    names_other = _names_other_action(action, said) if action else False
    digits = "".join(w for w in words if w.isdigit())
    another = (kind is not None and _names_another(_KINDS, kind, said)) or (
        channel is not None and _names_another(_CHANNELS, channel, said)
    )
    if names_other and action not in _TURNS_ON and _ON_OR_HAAN.fullmatch(said):
        return Reply.UNCLEAR
    if names_other or (last4 and len(digits) == 4 and digits != last4):
        return Reply.OTHER
    if another:
        if not any(w in _MORE for w in words):
            return Reply.OTHER
        if not clear:
            return Reply.UNCLEAR  # "the ATM one too": about this one, nothing was said
    if not clear and not told:
        soft = _SOFT | native.soft
        only_soft = all(w in soft or w in _POLITE or w in native.neutral for w in words)
        return Reply.YES if only_soft and any(w in soft for w in words) else Reply.UNCLEAR
    # "Yes" or "do it" with other words beside it: every one of them known. "Haan, meri wife ka
    # card block kar do" names the action and is still not a yes to this card.
    allowed = _NEUTRAL | (_AGAIN if told else set())
    allowed |= native.clear | native.soft | native.do_it | native.neutral
    if any(w in _REASONS for w in words):
        allowed |= _REASON_WORDS
    known = all(w in allowed or w.isdigit() for w in words)
    return Reply.YES if known else Reply.UNCLEAR


def classify_reply(
    evidence: TurnEvidence,
    *,
    action: CardAction | None = None,
    kind: CardKind | None = None,
    channel: CardChannel | None = None,
    last4: str | None = None,
) -> Reply:
    """Does the caller agree to this action? A keypad press wins over speech: 1 is yes, 2 is no."""
    if evidence.keypad_digit == "1":
        return Reply.YES
    if evidence.keypad_digit == "2":
        return Reply.NO
    if not evidence.last_user_transcript:
        return Reply.UNCLEAR
    lang = (evidence.detected_language or "")[:2]
    return _consent(evidence.last_user_transcript, action, kind, channel, last4, lang)
