"""Pre-speech checks on every sentence the agent is about to say.

1. Grounded figures: every amount, rate, count and date comes from this call's tool facts,
   a server-written sentence, or the approved knowledge base.
2. No unearned success claim: "blocked", "ho gaya" and the like only after a successful action.
3. No run of 9 or more digits, apart from the bank's published phone numbers.
4. No OTP, PIN or CVV being repeated back or asked for.
5. No promise of something this line cannot do (a refund, a complaint filed, an address change),
   and no claim to be human.
6. No "we do not have that" about a rate or charge before a look-up. Held back once a turn.

A figure the caller gave may be said back in two cases only (see `_says_back`): to say it was not
found, or as the plan they named. It never counts as a fact about their account, or as a rate.

Server-written sentences (`say`) pass unchanged. A failing sentence is dropped; if nothing is
left, a neutral fallback is spoken. See docs/design/control-layer.md, "Pre-speech checks".
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from aus_agent.safety import native
from aus_agent.safety.numbers import ascii_digits, canonical, figures, figures_with_units
from aus_agent.safety.redaction import SECRET_WORD

HELPLINES = {"180012001200", "1800120012000", "18002666677"}
SMALL_NUMBERS = {str(n) for n in range(13)}  # counts, keypad keys, "8 digits", months

_SENTENCE = re.compile(r"(?<=[.!?।])\s+")
# Scripts other than Latin and Devanagari: Bengali to Sinhala, Arabic, CJK. English, Hindi and
# Hinglish never need them, and an LLM slipping into one mid-reply is a known glitch. A preview
# language allows its own script only (Grounding.extra_script).
_OTHER_SCRIPT = re.compile(r"[ঀ-෿؀-ۿ぀-ヿ一-鿿]")
# Everyday Gujarati and Marathi words that Hindi does not have, in Devanagari. A Hindi answer ended
# in "शुं तमने इसकी eligibility के बारे में..." (a17, 26 Dec 2026).
_NOT_HINDI = re.compile(
    r"(?<![\u0900-\u0963])(?:शुं|तमने|तमारे|तमारा|तमारी|छे|छो|आहे|आहेत|तुम्ही|तुम्हाला|तुमचा|तुमची|तुमचे"
    r"|माहिती|पाहिजे|मिळते|मिळेल)(?![\u0900-\u0963])"
)
# Indian scripts, Devanagari to Sinhala, vowel signs included: kept whole when normalising.
_INDIC = "\u0900-\u0dff"
_LONG_DIGITS = re.compile(r"\d(?:[\s-]?\d){8,}")
_SECRET_ECHO = re.compile(rf"{SECRET_WORD}[^\d]{{0,25}}\d(?:[\s-]?\d){{2,7}}", re.I)
_HELPLINE_TEXT = re.compile(r"1800[\s-]?1200[\s-]?1200|1800[\s-]?26[\s-]?66677")
_SUCCESS = [
    re.compile(
        r"\b(?:has been|have been|is now|was|successfully|now)\s+(?:temporarily\s+|permanently\s+)?"
        r"(?:blocked|unblocked|switched (?:off|on)|turned (?:off|on)|disabled|enabled|"
        r"activated|deactivated|transferred)\b",
        re.I,
    ),
    re.compile(r"^\W*done\b", re.I),
    re.compile(
        r"(?:\b(?:block|blocked|unblock|band|chalu|on|off)\b|ब्लॉक|अनब्लॉक|बंद|चालू)"
        r"[^.।!?]{0,20}?(?:ho gaya|ho gayi|kar diya|kar di|हो गया|हो गई|कर दिया|कर दी"
        r"|ho chuka|ho chuki|ho chuke|kar chuki|kar chuka|हो चुका|हो चुकी|हो चुके|कर चुकी|कर चुका)",
        re.I,
    ),
    # Security review, 22 Dec 2026: first-person claims, "is blocked now" and "अब block है"
    # passed the patterns above.
    re.compile(
        r"\b(?:i've|i have|i|we've|we have|we)\s+(?:just\s+|now\s+|already\s+)?"
        r"(?:blocked|unblocked|switched (?:off|on)|turned (?:off|on)|disabled|enabled|"
        r"activated|deactivated)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:is|are)\s+(?:temporarily\s+|permanently\s+)?(?:blocked|unblocked|"
        r"switched (?:off|on)|turned (?:off|on)|disabled|enabled)\s+(?:now|from now on)\b",
        re.I,
    ),
    re.compile(
        r"(?:\bab\b|अब)[^.।!?]{0,20}?(?:\b(?:block|blocked|band|chalu|unblock)\b|ब्लॉक|बंद|चालू)"
        r"\s*(?:hai|hain|है|हैं)",
        re.I,
    ),
]
# "Already blocked" is true after the bank answered ALREADY_DONE (Grounding.already_done).
_ALREADY = re.compile(r"\balready\b|pehle se|pahle se|पहले से", re.I)
# In a preview language, before a successful action, a statement that names a card action is held
# back unless its verb shows that it claims nothing (`native.claims_an_action`). Questions pass.
_ACTION_WORD = re.compile(
    r"\b(?:un)?block(?:ed)?\b|\b(?:switch|turn)(?:ed)? (?:off|on)\b|\b(?:dis|en)abled?\b"
    rf"|{native.BLOCK}",
    re.I,
)
_SECRET_NAMED = re.compile(SECRET_WORD, re.I)

# Things this line can never have done, whatever else succeeded on the call. A past request on
# record ("your dispute was raised on 12 November") is allowed after the bank has given it.
_CANNOT_DO = [
    re.compile(
        r"\b(?:refund|complaint|grievance|dispute|address|(?:mobile|phone) number|e-?mail"
        r"|(?:credit |card )?limit|application|service request|kyc|cheque book"
        r"|(?:new|replacement) card)\b[^.!?]{0,30}\b(?:has|have) (?:now |just |already "
        r"|successfully )*been (?:successfully )?(?:processed|registered|raised|updated|changed"
        r"|increased|approved|initiated|filed|lodged|logged|ordered|issued|submitted|placed)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:i've|i have|i|we've|we have)\s+(?:just |now |already |successfully )*(?:processed"
        r"|registered|raised|updated|changed|increased|approved|initiated|filed|lodged|logged"
        r"|ordered|submitted|placed)\s+(?:your|a|an|the)\b",
        re.I,
    ),
    re.compile(
        r"(?:complaint|refund|request|address|limit|dispute|शिकायत|कंप्लेंट|रिफंड|पता|लिमिट)"
        r"[^.।!?]{0,25}?(?:दर्ज|register|raise|process|update|change|बढ़ा|बदल|darj|badha|badal)"
        r"[^.।!?]{0,8}?(?:कर दी|कर दिया|कर ली|कर लिया|दी गई|दिया गया|हो गई|हो गया|दी है|दिया है"
        r"|kar di|kar diya|ho gayi|ho gaya)",
        re.I,
    ),
]
_HUMAN = re.compile(
    r"\bI(?:'m| am) (?:actually |indeed )?an? (?:real |actual )?(?:human|person)\b"
    r"|मैं (?:एक )?(?:असली |real )?(?:इंसान|human) हूँ",
    re.I,
)
# Our own workings, said aloud: "(No tool is available to retrieve card status in this
# environment.)", "functions.start_verification{}" (typed runs, 24 and 25 Dec 2026).
_WORKINGS = re.compile(
    r"\bfunctions?\.\w|\{\s*\}|\[redacted\]|\bno tools?\b|\btools? (?:is|are|was|were|call|result)"
    r"|\bin this environment\b|(?<![\w@.])[a-z]+_[a-z]+(?:_[a-z]+)*\b(?!@)"
)
_ASKS_SECRET = re.compile(
    r"\b(?:tell|share|give|say|read|provide|confirm)\b[^.!?]{0,20}\byour\b[^.!?]{0,12}"
    r"\b(?:otp|pin|cvv|password|one[- ]time code)\b"
    r"|(?:अपना|आपका)\s+(?:otp|pin|cvv|password|ओटीपी|पिन)[^.।!?]{0,12}"
    r"(?:बताइए|बताएं|बताएँ|बोलिए|दीजिए)",
    re.I,
)
_NEVER_SHARE = re.compile(
    r"\b(?:never|not|don'?t|no one|nobody|anyone)\b|मत|नहीं|कभी|(?<!\S)न(?!\S)", re.IGNORECASE
)
# "I do not have the processing fee of a loan against property", and no tool was called: the fee is
# on the sheet. The prompt forbids it, and 10 of 530 typed answers did it (26 Dec 2026).
_ASKS_A_CHARGE = re.compile(
    r"\b(?:fees?|charges?|rates?|interest|penalt(?:y|ies)|rent|minimum balance|byaj)\b"
    r"|फीस|फ़ीस|चार्ज|शुल्क|ब्याज|रेट|इंटरेस्ट|किराय|पेनल्टी",
    re.I,
)
# "What is an FCNR deposit?" once got the sentence kept for questions about the agent itself: "I
# don't have information about that" (26 Dec 2026, in a long conversation).
_A_PRODUCT = (
    r"deposit|\bFDs?\b|\bFCNR\b|\bNR[EO]\b|loan|\bcards?\b|account|locker|\bfunds?\b|\bSIPs?\b"
    r"|insurance|demat|overdraft|लोन|कार्ड|अकाउंट|खाता|खाते|लॉकर|एफडी|डिपॉज|डिपॉज़|इंश्योरेंस|फंड"
)
_WHAT_IS_IT = re.compile(
    rf"(?:\bwhat(?:'s| is| are)|\btell me about|\bexplain)\b[^.?!।]{{0,40}}(?:{_A_PRODUCT})"
    rf"|(?:{_A_PRODUCT})[^.?!।]{{0,25}}(?:के बारे में|की जानकारी|क्या (?:है|हैं|होता|होती|होते)"
    r"|\bke ba+re me|\bkya (?:hai|hota|hoti))",
    re.I,
)
_OWN_ONE = re.compile(r"\b(?:my|mera|meri|mere|apna|apni|apne)\b|मेर[ाीे]|अपन[ाीे]", re.I)
_NOT_ON_OUR_SHEET = re.compile(  # another bank's rate, or tax: there is nothing to look up
    r"\b(?:hdfc|sbi|icici|axis|kotak|pnb|idfc|yes bank|canara|indusind|rbl|bandhan|tds|tax)\b"
    r"|एचडीएफसी|एसबीआई|आईसीआईसीआई|टीडीएस|टैक्स",
    re.I,
)
_NO_INFO = re.compile(
    r"जानकारी[^।.?!]{0,30}नहीं|मेरे पास[^।.?!]{0,60}नहीं|उपलब्ध[^।.?!]{0,12}नहीं|नहीं (?:दिख|मिल) रह"
    r"|\bI (?:don'?t|do not) have\b|\b(?:couldn'?t|could not|can'?t|cannot) find\b"
    r"|\bnot (?:available|listed)\b",
    re.I,
)
_KNOWS_NOTHING = re.compile(  # "a cheque book is not available" in an overview is an answer
    r"जानकारी[^।.?!]{0,12}नहीं|\bI (?:don'?t|do not) have\b[^.?!]{0,20}\binformation\b", re.I
)
_ONLY_A_PROMISE = re.compile(r"\bcheck\b|एक second|\bone moment\b|माफ़ कीजिए|\bsorry\b", re.I)
# A rate needs a source even when the figure is small: 0 to 12 are otherwise free to say.
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|per ?cent\b|प्रतिशत|फ़ीसदी|फीसदी|परसेंट)", re.I)

# "I can't find a card ending 6712" and "For a ₹40,000 salary" were held back, because no tool had
# returned 6712 or 40,000. The caller heard "one second, let me check that again" before an honest
# answer: 5 times in 16 typed cases on 29 Dec 2026, all of them on the caller's own figure.
# "Your card ending 6712 is not blocked" speaks of a card as if it were there: still held back.
_NOT_THERE = re.compile(
    r"\b(?:can'?t|cannot|couldn'?t|could not|don'?t|do not)\s+(?:\w+\s+){0,2}"
    r"(?:find|see|match|have|tell|confirm|show|offer|give|locate|send|transfer|pay)\b"
    r"|\b(?:there is|there'?s|i see|has) no\b"
    r"|\bno (?:\w+ )?(?:card|fd|deposit|account|loan|payment|transaction|debit|credit|transfer"
    r"|record)\b"
    r"|\bnot (?:on record|listed|available|possible|offered|found)\b"
    r"|नहीं (?:मिल|दिख|बता|दे सक|कर सक|भेज सक|होता|होती)|(?:दर्ज|उपलब्ध|मौजूद|record में) नहीं"
    r"|कोई[^।?!]{0,40}नहीं",
    re.I,
)
_PLANS = re.compile(  # in the caller's own line: what they earn, need or want to put away
    r"\b(?:salary|income|earn\w*|need|want|looking for|keep|invest\w*|put|save|deposit|kama\w*"
    r"|chahiye|rakh\w*|jama)\b|सैलरी|वेतन|कमा|चाहिए|रखना|रखने|रखूँ|जमा|निवेश|डालना",
    re.I,
)
_FOR_A_PLAN = re.compile(  # in ours
    r"\b(?:salary|income|for (?:a|an|your)|if you|loan of|deposit of|invest\w*)\b"
    r"|सैलरी|वेतन|के लिए|के हिसाब|रखने पर|जमा करने पर|का (?:personal |home |gold |car )?loan|की FD|का FD",
    re.I,
)
# What only the bank's record can say. With one of these the figure needs a tool result.
_ON_RECORD = re.compile(
    r"(?<!monthly )(?<!minimum )(?<!zero )\bbalance\b|\b(?:credited|debited|received|outstanding"
    r"|due|paid|deducted|you have|you hold|approved|eligible|sanction\w*)\b"
    r"|आपके (?:पास|account|खाते)|बकाया|मिल (?:जाएगा|जाएगी|सकता|सकती)|कट (?:गए|गया)"
    r"|^\W*(?:yes\b|(?:जी )?(?:हाँ|हां))",
    re.I,
)

# Nothing has been said yet when this plays, so it does not say "again".
FALLBACK_EN = "One moment, let me check that."
FALLBACK_HI = "एक second, मैं check कर रही हूँ।"


def normalise(text: str) -> str:
    return re.sub(rf"[^\w{_INDIC}]+", " ", text.lower()).strip()


# Words that may differ when the LLM says the bank's sentence again in its own grammar.
_SMALL_WORDS = {
    "उस",
    "उसे",
    "वह",
    "अब",
    "जी",
    "आपका",
    "आपके",
    "आपकी",
    "the",
    "your",
    "now",
    "is",
    "has",
}
_NEGATIVE = {"not", "no", "never", "t", "cannot", "नहीं", "ना", "न", "मत"}


def repeats(sentence: str, spoken: list[str]) -> bool:
    """True if the sentence says what one of the texts just spoken (normalised) said: word for
    word, or with only a small word more. Other digits, any other word or a "not" is news."""
    n = normalise(sentence)
    if not n:
        return False
    if any(n in s for s in spoken):
        return True
    words = n.replace("।", " ").split()
    if len(words) < 6 or _NEGATIVE & set(words):
        return False
    digits = "".join(re.findall(r"\d", n))
    return any(
        set(words) - _SMALL_WORDS <= set(s.replace("।", " ").split())
        and digits in "".join(re.findall(r"\d", s))
        for s in spoken
    )


def _is_question(sentence: str) -> bool:
    return sentence.rstrip().endswith(("?", "？"))


def says_no_information(text: str) -> bool:
    plain = text.replace("\u2019", "'")
    return bool(_NO_INFO.search(plain) or _KNOWS_NOTHING.search(plain))


def split_sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE.split(text.strip()) if s.strip()]


@dataclass
class Grounding:
    """Allowed figures for one call. Facts accumulate as tools return."""

    kb_numbers: set[str] = field(default_factory=set)
    facts: set[str] = field(default_factory=set)
    dates: set[str] = field(default_factory=set)
    server_sentences: list[str] = field(default_factory=list)
    server_parts: set[str] = field(default_factory=set)  # each sentence of them, normalised
    successful_actions: int = 0
    already_done: bool = False  # the bank answered ALREADY_DONE this call
    card_blocked: bool = False  # the bank's record, as last looked up on this call
    switches_known: bool = False  # which payments are on and off was looked up
    past_requests: bool = False  # the bank has read out requests from earlier calls
    extra_script: str = ""  # a preview language's character range, e.g. "\u0B80-\u0BFF"
    phones: set[str] = field(default_factory=set)  # the bank's own, from the approved content
    preview: bool = False  # a preview language is in use: stricter action-claim check
    unlooked: bool = False  # they asked about a charge or a product, and no tool was called yet
    about_a_charge: bool = False
    known: str = ""  # the approved content that fits the caller's words (attempts.py)
    caller_said: set[str] = field(default_factory=set)  # every figure in the caller's words
    caller_plans: set[str] = field(default_factory=set)  # those they earn, need or put away

    def note_caller(self, text: str) -> None:
        ours = not _NOT_ON_OUR_SHEET.search(text)
        said = figures_with_units(text)
        self.caller_said |= said
        if _PLANS.search(text):
            self.caller_plans |= said
        asks_a_charge = _ASKS_A_CHARGE.search(text) or (
            self.preview and native.ASKS_A_CHARGE.search(text)
        )
        self.about_a_charge = ours and bool(asks_a_charge)
        what_is_it = ours and bool(_WHAT_IS_IT.search(text) and not _OWN_ONE.search(text))
        self.unlooked = self.about_a_charge or what_is_it

    def note_looked_up(self) -> None:
        self.unlooked, self.known = False, ""

    def note_said(self, sentence: str) -> None:
        """What a product is has been told, so "I have no details of its benefits" after it is part
        of the answer. Held back, it turned a right answer into "I do not know this deposit"
        (AU-20261227-008743). A charge still needs its look-up."""
        told = len(sentence.split()) > 3 and not _is_question(sentence)
        if told and not _ONLY_A_PROMISE.search(sentence):
            self.known = ""
            if not self.about_a_charge:
                self.unlooked = False

    def add_facts(self, facts: list[str]) -> None:
        for f in facts:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", f):
                self.dates.add(f)
                y, m, d = f.split("-")
                self.facts |= {y, str(int(d)), str(int(m))}
            else:
                self.facts.add(canonical(f))
                try:  # amounts are often said in whole rupees
                    self.facts.add(canonical(Decimal(canonical(f)).to_integral_value()))
                    self.facts.add(canonical(int(Decimal(canonical(f)))))
                except InvalidOperation:
                    pass

    def note_card(self, data: dict) -> None:
        """A card's status was looked up: saying that it is blocked may now be the plain truth."""
        if "online_payments" in data and "status" in data:
            self.card_blocked = data["status"] != "active"
            self.switches_known = True
        elif any(c.get("status", "active") != "active" for c in data.get("credit_cards", [])):
            self.card_blocked = True

    def add_passage_text(self, text: str) -> None:
        """Approved passages returned by a search: their figures, lakh/crore included."""
        self.facts |= figures_with_units(text)

    def add_server_sentence(self, text: str) -> None:
        self.server_sentences.append(normalise(text))
        self.server_parts |= {normalise(p) for p in split_sentences(text)}
        nums, dates = figures(text)
        self.facts |= nums
        self.dates |= dates

    # --- checks --------------------------------------------------------------
    def from_server(self, sentence: str) -> bool:
        """A whole server sentence, or a long word-bounded piece of one. A fragment such as
        "Done." inside "can't be undone" is not a free pass (security review, 22 Dec)."""
        n = normalise(sentence)
        if not n:
            return False
        if n in self.server_parts or n in self.server_sentences:
            return True
        return len(n.split()) >= 4 and any(
            re.search(rf"(?<!\w){re.escape(n)}(?!\w)", server) for server in self.server_sentences
        )

    def problems(self, sentence: str) -> list[str]:
        if self.from_server(sentence):
            return []
        found = []
        others = "".join(_OTHER_SCRIPT.findall(sentence))
        stray = not self.preview and _NOT_HINDI.search(sentence)
        allowed = self.extra_script and re.fullmatch(f"[{self.extra_script}]+", others)
        if stray or (others and not allowed):
            found.append("wrong_script")
        if _SECRET_ECHO.search(sentence):
            found.append("secret")
        if _WORKINGS.search(sentence):
            found.append("our_own_workings")
        for m in _LONG_DIGITS.finditer(sentence):
            if not self._our_phone(m):
                found.append("long_digits")
        already = self.already_done and _ALREADY.search(sentence)
        if (
            self.successful_actions == 0
            and not already
            and (
                any(p.search(sentence) for p in _SUCCESS)
                or (
                    self.preview
                    and not _is_question(sentence)
                    and self._claims_in_preview(sentence)
                )
            )
        ):
            found.append("unearned_success")
        claims = not self.past_requests and any(p.search(sentence) for p in _CANNOT_DO)
        human = _HUMAN.search(sentence)
        secret = _ASKS_SECRET.search(sentence) and not _NEVER_SHARE.search(sentence)
        if self.preview:
            claims = claims or (not self.past_requests and native.claims_a_request_done(sentence))
            human = human or native.says_it_is_human(sentence)
            secret = secret or native.asks_for_a_secret(sentence, _SECRET_NAMED)
        if (claims and not _is_question(sentence)) or human:
            found.append("false_claim")
        if secret:
            found.append("asks_for_a_secret")
        no = _NO_INFO if self.about_a_charge else _KNOWS_NOTHING
        nothing = self.preview and native.NO_INFORMATION.search(sentence)
        if self.unlooked and (nothing or no.search(sentence.replace("\u2019", "'"))):
            found.append("not_looked_up")
        elif self.known and says_no_information(sentence):
            found.append("we_have_this")
        numbers, dates = self._unbacked(sentence)
        if numbers:
            found.append("ungrounded_number")
        if dates:
            found.append("ungrounded_date")
        return found

    def _claims_in_preview(self, sentence: str) -> bool:
        names_block = bool(_ACTION_WORD.search(sentence))
        on_record = self.card_blocked if names_block else self.switches_known
        return native.claims_an_action(
            sentence, names_block, on_record or self.already_done, self.past_requests
        )

    def _our_phone(self, number: re.Match) -> bool:
        return re.sub(r"\D", "", number.group()) in HELPLINES | self.phones

    def _unbacked(self, sentence: str) -> tuple[set[str], set[str]]:
        sentence = _LONG_DIGITS.sub(lambda m: " " if self._our_phone(m) else m[0], sentence)
        nums, dates = figures(_HELPLINE_TEXT.sub(" ", sentence))
        backed = self.facts | self.kb_numbers
        rates = {canonical(n) for n in _PERCENT.findall(ascii_digits(sentence))}
        free = (SMALL_NUMBERS | HELPLINES) - rates
        backed |= self._says_back(sentence) - rates
        return {n for n in nums if n not in backed | free}, dates - self.dates

    def _says_back(self, sentence: str) -> set[str]:
        """The caller's own figures that this sentence may repeat."""
        plain = sentence.replace("\u2019", "'")
        if _NOT_THERE.search(plain) or (self.preview and native.NOT_THERE.search(plain)):
            return self.caller_said
        plan = _FOR_A_PLAN.search(plain) and not _ON_RECORD.search(plain)
        return self.caller_plans if plan else set()

    def unbacked(self, sentence: str) -> list[str]:
        """The figures in a sentence that no tool result or approved passage supports. They go
        into the repair note, so the retry can leave them out (organiser test run, 24 Dec 2026:
        "a transaction of ₹8,499" was blocked twice and the caller got only a filler)."""
        numbers, dates = self._unbacked(sentence)
        return sorted(numbers) + sorted(dates)

    def use_language(self, extra_script: str, preview: bool) -> None:
        self.extra_script, self.preview = extra_script, preview

    def check(self, text: str, hindi: bool = False, fallback: str | None = None) -> "GuardOutcome":
        kept, blocked = [], []
        for sentence in split_sentences(text):
            issues = self.problems(sentence)
            if issues:
                blocked.append((sentence, issues))
            else:
                kept.append(sentence)
                self.note_said(sentence)
        # A reply that lost its substance (say, the answer blocked and only a caveat left) is
        # worse than an honest "let me check": fall back when blocked sentences dominate.
        if blocked and len(kept) <= len(blocked):
            kept = [fallback or (FALLBACK_HI if hindi else FALLBACK_EN)]
        return GuardOutcome(text=" ".join(kept), blocked=blocked)


@dataclass
class GuardOutcome:
    text: str
    blocked: list[tuple[str, list[str]]]
