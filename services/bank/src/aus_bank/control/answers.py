"""Complete answers the bank writes itself for the simplest account questions.

"What is my balance?" needs no wording by the LLM: the bank knows the figure and can say it in
one sentence. The agent then speaks that sentence at once, instead of waiting about 0.8 s for a
second LLM call (measured on live calls, 24 Dec 2026).

`asks_only` decides, from the caller's own words, whether the question is that simple. It is an
allow list: one word it does not know ("why", "limit", "foreclosure") and the LLM answers as
before. So a wrong guess costs a little time, never a wrong answer.
"""

import re
from datetime import date

from aus_shared.formatting import format_inr, spoken_date, spoken_last4

WORD = re.compile(r"[a-z0-9]+|[ऀ-ॣॱ-ॿ]+")
# Different words in one question. The allow list is the guard; this only stops long stories. It was
# 14: "Okay ठीक है। क्या आप मुझे बता सकते हैं कि like मेरे bank account में अभी कितने पैसे हैं?" has 17
# (live call AU-20261226-005728).
MAX_WORDS = 20


def words(text: str) -> frozenset[str]:
    return frozenset(text.split())


_ASK = words(
    "what whats when how tell show check know kitna kitni kitne kya kab batao bataiye bataiyega "
    "bata bataye bataen bolo boliye jaanna janna dekhna "
    "कितना कितनी कितने क्या कब बताओ बताइए बताइये बताइएगा बता बताएं बताएँ बोलो बोलिए जानना देखना"
)
COMMON = _ASK | words(
    "is s are the a of in on to for my me i please can could you want would like much it now "
    "right current currently ok okay yes so um uh hello give need do let "
    "mera meri mere mujhe muje apna apni apne hai hain he ka ki ke ko mein me main par "
    "do dijiye dijie dena kar karo karke sakte sakti sakta ho hoon hu aap ap ji jee haan han "
    "acha achha theek thik abhi aaj kripya zara jara chahta chahti chahiye raha rahi "
    "मेरा मेरी मेरे मुझे अपना अपनी अपने है हैं का की के को में मैं पर दो दीजिए दीजिये देना कर करो "
    "करके सकते सकती सकता हो हूँ हूं आप जी हाँ हां अच्छा ठीक अभी आज कृपया ज़रा जरा चाहता चाहती "
    "चाहिए रहा रही "
    "that actually basically hey hi hello था थी थे अ उह उम कि बस एक्चुअली बताएंगे बताएँगे बताओगे "
    "जाननी चाहूंगा चाहूंगी चाहूँगा चाहूँगी प्लीज़ प्लीज batayenge bataenge jaanni janni tha thi"
)
_ACCOUNT = words(
    "account accounts acount khata khate khaate saving savings bank au wala wali waala wale "
    "अकाउंट अकाउंट्स खाता खाते सेविंग सेविंग्स बैंक वाला वाली वाले"
)
_DUE = words(
    "due date dates tarikh tareekh next agla agli agle hoga hogi payment amount "
    "ड्यू डेट तारीख तारीख़ अगला अगली अगले होगा होगी पेमेंट अमाउंट"
)
_TOPICS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    # topic: (words of which at least one must be said, other words allowed)
    "balance": (
        words("balance balances bal paisa paise बैलेंस बैलेन्स पैसा पैसे"),
        _ACCOUNT
        | words(
            "total all both dono donon sab sabhi kul available ending digital vikaas vikas "
            "royale royal salary टोटल सब सभी दोनों कुल सैलरी रॉयल विकास डिजिटल"
        ),
    ),
    "emi": (
        words("emi emis installment instalment kist ईएमआई किस्त क़िस्त"),
        _DUE | words("loan loans लोन kategi katega jaegi jayegi कटेगी कटेगा जाएगी"),
    ),
    "card_dues": (
        words("credit क्रेडिट"),
        _DUE | words("card cards कार्ड bill dues outstanding total bakaya बिल बकाया आउटस्टैंडिंग टोटल"),
    ),
    "deposit": (
        words("fd fds deposit एफडी डिपॉजिट डिपॉज़िट"),
        words(
            "fixed mature matures maturing maturity date tarikh tareekh hoga hogi "
            "फिक्स्ड मैच्योर मैच्योरिटी मेच्योर डेट तारीख तारीख़ होगा होगी"
        ),
    ),
}
_DOING = words("kar karo करो कर")
_NOT_QUESTIONS = words("payment पेमेंट")  # "credit card payment kar do" is a request to pay

_BILL, _WHEN = words("bill बिल"), words("when kab date tarikh tareekh कब डेट तारीख तारीख़")
_DUE_WORD = words("due dues payment ड्यू पेमेंट")
ALL_ACCOUNTS = words("total all both dono donon sab sabhi kul टोटल सब सभी दोनों कुल")


def asks_for_all(said: str | None) -> bool:
    return bool(ALL_ACCOUNTS & set(WORD.findall((said or "").lower())))


# "Oh okay, and ..." before the question is not a second question (live call, 29 Dec 2026).
_LEAD = words("oh o and also aur acha achha accha okay ok ओ ओह और अच्छा ओके ठीक है")


def asks_only(topic: str, said: str | None) -> bool:
    """True when the caller's words ask this one thing and nothing else."""
    spoken = WORD.findall((said or "").lower())
    while spoken and spoken[0] in _LEAD:
        spoken.pop(0)
    said_words = set(spoken)
    if not said_words or len(said_words) > MAX_WORDS:
        return False
    if "how" in said_words and "much" not in said_words:
        return False  # "how do I do my credit card payment" asks for the way, not the dues
    needed, allowed = _TOPICS[topic]
    if not said_words & needed or not said_words <= needed | allowed | COMMON:
        return False
    bill_date = said_words & _BILL and said_words & _WHEN and not said_words & _DUE_WORD
    if topic == "card_dues" and bill_date:
        return False  # the bill date, which this sentence does not give
    if said_words & _NOT_QUESTIONS:
        return bool(said_words & words("when kab कब due kitna kitni कितना कितनी how what kya क्या"))
    # "EMI kar do" asks for something else.
    return bool(said_words & _ASK) or not said_words & _DOING


# --- the sentences --------------------------------------------------------------------------


def balance(hindi: bool, account_type: str, last4: str, amount) -> str:
    d, money = spoken_last4(last4), format_inr(amount)
    if hindi:
        return f"आपके {account_type} savings account में, जो {d} पर ख़त्म होता है, {money} हैं।"
    return f"Your {account_type} savings account ending {d} has {money}."


def balances(hindi: bool, rows: list[tuple[str, str, object]], total) -> str:
    """rows: (account type, number, balance), as many as the customer holds (at most three).
    The ending is added only when two accounts share a type."""
    kinds = [t for t, _, _ in rows]
    if len(set(kinds)) < len(kinds):
        rows = [(f"{t} ending {spoken_last4(n)}", n, b) for t, n, b in rows]
    if hindi:
        each = ", ".join(f"{t} में {format_inr(b)}" for t, _, b in rows)
        return f"आपके savings accounts में कुल {format_inr(total)} हैं: {each}।"
    each = ", ".join(f"{t} has {format_inr(b)}" for t, _, b in rows)
    return f"Your savings accounts hold {format_inr(total)} in total: {each}."


def emi(hindi: bool, amount, due: date, today: date) -> str:
    money, on = format_inr(amount), spoken_date(due)
    if due < today:
        if hindi:
            return (
                f"आपकी EMI {money} की है। Record पर आख़िरी due date {on} है; उसके बाद की तारीख "
                "मुझे यहाँ नहीं दिख रही।"
            )
        return (
            f"Your EMI is {money}. The last due date on record is {on}; I can't see a later "
            "one here."
        )
    if hindi:
        return f"आपकी अगली EMI {money} की है, और उसकी due date {on} है।"
    return f"Your next EMI is {money}, due on {on}."


def card_dues(hindi: bool, card_type: str, last4: str, amount, due: date, today: date) -> str:
    d, money, on = spoken_last4(last4), format_inr(amount), spoken_date(due)
    name = f"{card_type} credit card".strip()
    if due < today:
        if hindi:
            return (
                f"आपके {name} पर, जो {d} पर ख़त्म होता है, {money} outstanding है। Record पर "
                f"आख़िरी due date {on} है; उसके बाद की तारीख मुझे यहाँ नहीं दिख रही।"
            )
        return (
            f"Your {name} ending {d} has {money} outstanding. The last due date on record is "
            f"{on}; I can't see a later one here."
        )
    if hindi:
        return (
            f"आपके {name} पर, जो {d} पर ख़त्म होता है, {money} outstanding है, और payment की due "
            f"date {on} है।"
        )
    return f"Your {name} ending {d} has {money} outstanding, due on {on}."


def deposit(hindi: bool, amount, rate_pct, matures: date, today: date) -> str:
    money, on = format_inr(amount), spoken_date(matures)
    if matures < today:
        if hindi:
            return (
                f"आपका FD {money} का है, {rate_pct}% p.a. पर। Record पर उसकी maturity date {on} "
                "है, जो निकल चुकी है।"
            )
        return (
            f"Your fixed deposit is {money} at {rate_pct}% p.a. Its maturity date on record, "
            f"{on}, has passed."
        )
    if hindi:
        return f"आपका FD {money} का है, {rate_pct}% p.a. पर, और {on} को mature होगा।"
    return f"Your fixed deposit is {money} at {rate_pct}% p.a., and it matures on {on}."
