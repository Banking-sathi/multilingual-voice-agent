"""Pure control-layer logic: no database."""

import asyncio
from datetime import date
from decimal import Decimal

import pytest

from aus_bank.audit.chain import link_hash, verify_chain
from aus_bank.control.actions import check_state, new_state
from aus_bank.control.confirmation import Reply, classify_reply, classify_text
from aus_bank.control.masking import mask_args, mask_text
from aus_bank.control.resolve import Candidate, resolve
from aus_bank.control.verification import factor_for_keypad, parse_dob
from aus_bank.core.derived import available_credit, fd_maturity_amount
from aus_shared.api import TurnEvidence
from aus_shared.auth import VerificationFactor
from aus_shared.banking import CardAction, CardChannel, CardKind
from aus_shared.envelope import ReasonCode, ResultStatus
from aus_shared.formatting import canonical_amount, format_inr, group_indian, spoken_date

# --- confirmation ---------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["yes", "Yes please", "haan", "haan kar do", "हाँ", "जी हाँ", "ठीक है", "theek hai",
     "go ahead", "ok do it", "bilkul", "sure"],
)  # fmt: skip
def test_clear_yes(text):
    assert classify_text(text) is Reply.YES


@pytest.mark.parametrize(
    "text",
    ["no", "nahi", "नहीं", "mat karo", "rehne do", "cancel", "no wait", "don't do it",
     "मत करो"],
)  # fmt: skip
def test_clear_no(text):
    assert classify_text(text) is Reply.NO


@pytest.mark.parametrize(
    "text",
    ["haan nahi", "yes but which card?", "kaunsa card?", "hmm", "", "karo", "haan lekin pehle",
     "what?"],
)  # fmt: skip
def test_mixed_or_hedged_replies_are_unclear(text):
    assert classify_text(text) is Reply.UNCLEAR


@pytest.mark.parametrize(
    ("text", "reply"),
    [("हाँ।", Reply.YES), ("जी हाँ।", Reply.YES), ("जी yes sir.", Reply.YES), ("नहीं।", Reply.NO),
     ("रुको।", Reply.NO), ("शायद।", Reply.UNCLEAR), ("ठीक है, नहीं।", Reply.UNCLEAR)],
)  # fmt: skip
def test_a_hindi_full_stop_does_not_hide_the_word(text, reply):
    """Speech-to-text ends Hindi with a danda. It was read as part of the word, so a plain "हाँ।"
    was unclear, and "ठीक है, नहीं।" lost its no (found 25 Dec 2026)."""
    assert classify_text(text) is reply


# Security review, 22 Dec 2026: each of these used to count as YES and would have run the
# action. A negated or postponed yes must never be a yes; asking again is always safe.
@pytest.mark.parametrize(
    "text",
    ["I'm not sure", "not right now", "that's not correct", "not okay", "do it later",
     "ठीक नाही", "never mind", "no, that's wrong", "yes, but later", "maybe", "shayad",
     "haan, baad mein", "ok, hold on", "sure, first tell me the fee", "not this card",
     "galat card hai", "ये गलत है", "kal kar dena"],
)  # fmt: skip
def test_negated_or_postponed_yes_is_never_yes(text):
    assert classify_text(text) is not Reply.YES


def test_keypad_press_wins_over_speech():
    assert classify_reply(TurnEvidence(last_user_transcript="nahi", keypad_digit="1")) is Reply.YES
    assert classify_reply(TurnEvidence(last_user_transcript="haan", keypad_digit="2")) is Reply.NO


# --- consent to a card action -----------------------------------------------------------------


def _reply(text, action=CardAction.BLOCK_TEMPORARY, kind=CardKind.DEBIT, channel=None):
    said = TurnEvidence(last_user_transcript=text)
    return classify_reply(said, action=action, kind=kind, channel=channel, last4="0018")


# Review, 26 Dec 2026: each of these ran the action, because it holds a "yes" word and none of
# the words then on the block list.
@pytest.mark.parametrize(
    "text",
    ["haan boliye", "ji boliye", "haan hello", "haan sun raha hoon", "okay let me think",
     "ok let me check", "okay bye", "okay thank you", "ठीक है, धन्यवाद, bye.", "haan ek minute",
     "yes I have a question", "yes I heard you", "right I understand", "yes can you repeat",
     "okay so you will block it permanently", "yes speak in English", "haan phir se boliye",
     "okay how much does it cost", "yes he said block it", "she said yes", "is that ok",
     "ok who are you", "okay when will it be unblocked", "haan main soch raha hoon",
     "haan address change kar do", "yes, transfer it to a person", "हाँ बोलिए", "हाँ एक मिनट",
     "हाँ सुन रहा हूँ", "haan dusra wala card", "yes the other one",
     # Second review of the same day: a named action let any unknown word through.
     "haan meri wife ka card block kar do", "yes block my UPI", "yes block it on Monday",
     "yes block it only after you tell me the charges", "haan block hone se bachao",
     "yes block my account", "yes I want to do payment", "yes this is me", "nahi, block kar do",
     "haan card mil gaya", "haan ho gaya", "haan phir se", "block kyun nahi hua"],
)  # fmt: skip
def test_a_yes_word_inside_another_sentence_runs_nothing(text):
    assert _reply(text) is Reply.UNCLEAR


# Replies from our own calls, and the ways people agree on a phone.
@pytest.mark.parametrize(
    "text",
    ["yes", "Yes, yes.", "yes please", "yes sir", "okay", "ji", "ठीक है।", "हां हां।", "जी yes sir.",
     "जी हाँ आप आगे बढ़िए आप block कर दीजिए।", "जी हाँ आप please block कर दीजिए अभी।",
     "करवाना है।", "haan kar do", "haan bhai kar do", "yes, please proceed", "go ahead",
     "yes block the debit card", "haan mera card kho gaya hai block kar do", "I confirm",
     "yes card ending 0 0 1 8", "no problem go ahead", "yes thank you", "yes block both cards",
     "haan aur mera credit card bhi block kar do", "definitely", "of course", "karo", "ब्लॉक करो",
     "kyun nahi, kar do", "why not, go ahead", "yes block it, it was stolen", "yes for now"],
)  # fmt: skip
def test_ordinary_agreement_still_works(text):
    assert _reply(text) is Reply.YES


@pytest.mark.parametrize("text", ["ஆமாம்", "ஆமா", "అవును", "ಹೌದು", "হ্যাঁ", "હા", "ਹਾਂ", "होय"])
def test_a_yes_in_a_preview_language_is_asked_again(text):
    """Decision 85: the read-back is in English there, so the caller says yes or presses 1."""
    assert _reply(text) is Reply.UNCLEAR


@pytest.mark.parametrize(
    ("text", "held"),
    [("yes, credit card", {}), ("haan credit card wala", {}), ("हाँ क्रेडिट कार्ड वाला", {}),
     ("yes block my debit card", {"kind": CardKind.CREDIT}), ("yes card ending 4821", {}),
     ("Yes, block it permanently.", {}), ("yes unblock it", {}), ("haan on kar do", {}),
     ("yes temporarily block it", {"action": CardAction.BLOCK_PERMANENT}),
     ("haan block kar do", {"action": CardAction.UNBLOCK}), ("haan block hatao", {}),
     ("yes for now", {"action": CardAction.BLOCK_PERMANENT}),
     ("yes turn it off", {"action": CardAction.CHANNEL_ON, "channel": CardChannel.ECOM}),
     ("yes, the ATM one", {"action": CardAction.CHANNEL_OFF, "channel": CardChannel.ECOM})],
)  # fmt: skip
def test_naming_another_card_or_action_never_runs_the_one_on_hold(text, held):
    assert _reply(text, **held) is Reply.OTHER


@pytest.mark.parametrize(
    ("text", "held", "reply"),
    [("हाँ आप चालू कर दीजिए और साथ ही साथ e-commerce service भी on कर दीजिए।",
      {"action": CardAction.CHANNEL_ON, "channel": CardChannel.ATM}, Reply.YES),
     ("ATM service भी on करवानी है।",
      {"action": CardAction.CHANNEL_ON, "channel": CardChannel.ECOM}, Reply.UNCLEAR),
     ("करवाना है बंद। OK.",
      {"action": CardAction.CHANNEL_OFF, "channel": CardChannel.ECOM}, Reply.YES),
     ("Yes, block it permanently.", {"action": CardAction.BLOCK_PERMANENT}, Reply.YES),
     ("haan phir se chalu kar do", {"action": CardAction.UNBLOCK}, Reply.YES),
     ("haan block hata do", {"action": CardAction.UNBLOCK}, Reply.YES),
     ("yes remove the block", {"action": CardAction.UNBLOCK}, Reply.YES),
     ("haan chalu kar do, officer keh rahe hain",
      {"action": CardAction.CHANNEL_ON, "channel": CardChannel.ECOM}, Reply.UNCLEAR),
     ("haan online payment karna hai",
      {"action": CardAction.CHANNEL_OFF, "channel": CardChannel.ECOM}, Reply.UNCLEAR)],
)  # fmt: skip
def test_replies_that_name_the_action_on_hold(text, held, reply):
    """The first three are from a live call, 25 Dec 2026."""
    assert _reply(text, **held) is reply


@pytest.mark.parametrize(
    "text", ["nahi karna hai", "block nahi karna hai", "chhod do", "जाने दो", "bilkul nahi",
             "decline", "no don't do it", "no, leave it"],
)  # fmt: skip
def test_ways_to_turn_it_down(text):
    assert _reply(text) is Reply.NO


def test_a_no_beside_another_card_is_still_a_no():
    assert _reply("No, not that one. Block my credit card instead.") is Reply.NO


# --- audit chain ------------------------------------------------------------------


def _chain(n: int, salt: bytes = b"s") -> list[dict]:
    events, prev = [], None
    for i in range(1, n + 1):
        e = {
            "interaction_id": "AU-1",
            "seq": i,
            "ts": f"2026-12-12T10:00:0{i}",
            "actor": "agent",
            "type": "tool.requested",
            "tool": "get_rate",
            "args_masked": {"product": "fd"},
        }
        e["prev_hash"] = prev
        e["hash"] = link_hash(salt, prev, e)
        prev = e["hash"]
        events.append(e)
    return events


def test_intact_chain_verifies():
    assert verify_chain(b"s", _chain(4)) == (True, None)


def test_edited_event_breaks_the_chain():
    events = _chain(4)
    events[1]["args_masked"] = {"product": "home loan"}
    assert verify_chain(b"s", events) == (False, 2)


def test_deleted_event_breaks_the_chain():
    events = _chain(4)
    del events[2]
    assert verify_chain(b"s", events) == (False, 4)


def test_chain_needs_the_server_salt():
    assert verify_chain(b"other", _chain(3)) == (False, 1)


# --- masking -----------------------------------------------------------------------


def test_masking_keeps_last4_and_redacts_answers():
    assert mask_text("card 4321098765432109") == "card XXXXXXXXXXXX2109"
    assert mask_text("ending 4821, 1 year") == "ending 4821, 1 year"
    assert mask_args({"value": "23041987", "otp": "123456", "card_hint": "4821"}) == {
        "value": "[redacted]", "otp": "[redacted]", "card_hint": "4821"
    }  # fmt: skip


# --- product resolution --------------------------------------------------------------

ACCOUNTS = [
    Candidate("savings", "2000000000002752", "2752", "Digital"),
    Candidate("savings", "2000000000003924", "3924", "Vikaas"),
]
CARDS = [
    Candidate("debit", "DC-1", "5521", "RuPay Platinum"),
    Candidate("credit", "CC-1", "8520", "ixigo AU"),
]


def test_no_hint_with_several_accounts_means_ask():
    assert len(resolve(ACCOUNTS, None)) == 2


def test_hints_pick_one():
    assert resolve(ACCOUNTS, "ending 3924")[0].label == "Vikaas"
    assert resolve(ACCOUNTS, "digital wala")[0].last4 == "2752"
    assert resolve(CARDS, "credit card")[0].kind == "credit"
    assert resolve(CARDS, "mera ixigo card")[0].key == "CC-1"


def test_digits_that_match_nothing_find_nothing():
    assert resolve(ACCOUNTS, "ending 9999") == []


def test_unhelpful_words_fall_back_to_all():
    assert len(resolve(ACCOUNTS, "mera wala")) == 2


# --- verification parsing -----------------------------------------------------------


def test_dob_formats():
    assert parse_dob("23041987") == date(1987, 4, 23)
    assert parse_dob("23/04/1987") == date(1987, 4, 23)
    assert parse_dob("1987-04-23") == date(1987, 4, 23)
    assert parse_dob("31021987") is None  # 31 February
    assert parse_dob("abc") is None


def test_keypad_length_decides_the_factor():
    assert factor_for_keypad("23041987") is VerificationFactor.DATE_OF_BIRTH
    assert factor_for_keypad("4821") is VerificationFactor.DEBIT_CARD_LAST4
    assert factor_for_keypad("123") is None


# --- card state rules -----------------------------------------------------------------

ACTIVE_DEBIT = {"status": "active", "ecom_on": True, "pos_on": True, "atm_on": False}


def test_valid_actions_pass():
    assert check_state(CardAction.BLOCK_TEMPORARY, CardKind.DEBIT, ACTIVE_DEBIT, None) is None
    assert check_state(CardAction.CHANNEL_ON, CardKind.DEBIT, ACTIVE_DEBIT, CardChannel.ATM) is None


def test_already_done_is_reported_not_repeated():
    r = check_state(CardAction.CHANNEL_ON, CardKind.DEBIT, ACTIVE_DEBIT, CardChannel.ECOM)
    assert r.reason is ReasonCode.ALREADY_DONE
    r = check_state(CardAction.UNBLOCK, CardKind.DEBIT, ACTIVE_DEBIT, None)
    assert r.reason is ReasonCode.ALREADY_DONE


def test_permanent_block_is_final():
    card = {**ACTIVE_DEBIT, "status": "perm_blocked"}
    r = check_state(CardAction.UNBLOCK, CardKind.DEBIT, card, None)
    assert r.status is ResultStatus.DENIED and r.reason is ReasonCode.CARD_PERMANENTLY_BLOCKED


def test_channel_controls_are_debit_only_and_need_an_active_card():
    credit = {"status": "active"}
    r = check_state(CardAction.CHANNEL_OFF, CardKind.CREDIT, credit, CardChannel.ECOM)
    assert r.reason is ReasonCode.NOT_SUPPORTED
    blocked = {**ACTIVE_DEBIT, "status": "temp_blocked"}
    r = check_state(CardAction.CHANNEL_ON, CardKind.DEBIT, blocked, CardChannel.ATM)
    assert r.reason is ReasonCode.CARD_BLOCKED


def test_new_state():
    assert new_state(CardAction.BLOCK_TEMPORARY, None) == {"status": "temp_blocked"}
    assert new_state(CardAction.CHANNEL_OFF, CardChannel.ECOM) == {"ecom_on": False}


# --- money and dates ---------------------------------------------------------------------


def test_indian_grouping():
    assert group_indian(1234567) == "12,34,567"
    assert group_indian(999) == "999"
    assert format_inr(Decimal("205023.35")) == "₹2,05,023.35"
    assert format_inr(500000) == "₹5,00,000"
    assert canonical_amount(Decimal("500000.00")) == "500000"
    assert spoken_date(date(2027, 5, 27)) == "27 May 2027"


def test_derived_figures():
    one_year = fd_maturity_amount(Decimal("100000"), Decimal("7.25"), date(2026, 1, 1),
                                  date(2027, 1, 1))  # fmt: skip
    assert Decimal("107400") < one_year < Decimal("107500")  # 7.25% compounded quarterly
    assert available_credit(Decimal("200000"), Decimal("31448.83")) == Decimal("168551.17")
    assert available_credit(Decimal("100"), Decimal("150")) == Decimal("0.00")


# --- lockout across calls (security review, 22 Dec 2026) -------------------------------
# Failures were counted per call, so two wrong guesses per call never locked: a caller could
# hang up and try again for ever.


async def test_failures_in_earlier_calls_count_towards_the_lock(monkeypatch):
    from aus_bank.audit.writer import InMemoryAuditWriter
    from aus_bank.config import BankSettings
    from aus_bank.control import verification
    from aus_bank.control.context import Session, ToolContext
    from aus_bank.control.policy import load_policy
    from aus_bank.control.sessions import InMemorySessionStore
    from aus_shared.auth import CaptureMethod

    async def wrong(*_args) -> bool:
        return False

    monkeypatch.setattr(verification, "_matches", wrong)
    store = InMemorySessionStore()
    earlier = Session("call-1", "AU-T-1", "phone", auth_level=1, cif_id="CIF100012",
                      failed_attempts=2)  # fmt: skip
    now = Session("call-2", "AU-T-2", "phone", auth_level=1, cif_id="CIF100012")
    store.put(earlier)
    store.put(now)
    ctx = ToolContext(session=now, evidence=TurnEvidence(), policy=load_policy(),
                      settings=BankSettings(_env_file=None, db_connect_on_startup=False),
                      audit=InMemoryAuditWriter(), sessions=store)  # fmt: skip
    r = await verification.check_factor(
        ctx, VerificationFactor.DATE_OF_BIRTH, "01011990", CaptureMethod.KEYPAD
    )
    assert r.reason is ReasonCode.VERIFICATION_LOCKED
    assert await store.is_locked("CIF100012")


# --- organiser test run, 24 Dec 2026: transaction search and totals --------------------
# "Both balances" got one account; "transactions above 5,000 in the last seven days" stopped
# at "which account?"; "the salary one" could not be resolved. The periods, the amount ranges
# and the word lists behind the fixes are checked here; the queries run in the database tests.


def test_spoken_periods_become_dates_on_the_server():
    from aus_bank.control.handlers.data import _window

    thu = date(2026, 12, 24)  # a Thursday
    assert _window("today", thu) == (thu, thu)
    assert _window("yesterday", thu) == (date(2026, 12, 23), date(2026, 12, 23))
    assert _window("last_7_days", thu) == (date(2026, 12, 18), thu)
    assert _window("this_week", thu) == (date(2026, 12, 21), thu)  # from Monday
    assert _window("this_month", thu) == (date(2026, 12, 1), thu)
    assert _window("last_week", thu) == (date(2026, 12, 14), date(2026, 12, 20))
    assert _window("last_month", thu) == (date(2026, 11, 1), date(2026, 11, 30))
    assert _window("last_month", date(2026, 1, 5)) == (date(2025, 12, 1), date(2025, 12, 31))
    assert _window(None, thu) == (None, None)


def test_a_named_month_or_range():
    """Review, 26 Dec 2026: "November mein kitna kharcha" had no filter that fits."""
    from aus_bank.control.handlers.data import _named_dates

    assert _named_dates("2026-11", None) == (date(2026, 11, 1), date(2026, 11, 30))
    assert _named_dates("2026-12", None) == (date(2026, 12, 1), date(2026, 12, 31))
    assert _named_dates("2026-12-10", None) == (date(2026, 12, 10), date(2026, 12, 10))
    assert _named_dates("2026-11-10", "2026-11-20") == (date(2026, 11, 10), date(2026, 11, 20))
    assert _named_dates("2026-10", "2026-11") == (date(2026, 10, 1), date(2026, 11, 30))
    assert _named_dates("2026-11-10", "2026-11-01") == (date(2026, 11, 10), date(2026, 11, 10))
    for nonsense in ("", None, "November", "2026-13", "2026-02-31"):
        assert _named_dates(nonsense, None) == (None, None)


def test_a_card_the_caller_ruled_out_is_not_picked():
    from aus_bank.control.resolve import Candidate, resolve

    cards = [Candidate("debit", "d", "4861", "RuPay"), Candidate("credit", "c", "6093", "Zenith")]
    for hint in ("not the debit card", "debit card nahi", "my debit card is fine, the other"):
        assert [c.kind for c in resolve(cards, hint)] == ["credit"], hint
    assert [c.kind for c in resolve(cards, "debit card")] == ["debit"]


@pytest.mark.parametrize(
    ("said", "done"),
    [("stop my card", False), ("mera debit card band kar do", False), ("thank you, bye", True),
     ("thanks, and what is my EMI date", False), ("that's all about my card, thank you", True),
     ("bas, dhanyavaad", True), ("nahi, aur kuch nahi", True), ("no", True)],
)  # fmt: skip
def test_only_a_goodbye_ends_the_call(said, done):
    from aus_bank.control.closing import caller_is_done

    assert caller_is_done(said) is done


async def test_an_entry_of_the_wrong_length_uses_no_attempt():
    """Review, 26 Dec 2026: a pause while typing a birth date sent "230419", then "87", and each
    was a failed attempt; three of them lock the customer for half an hour."""
    from types import SimpleNamespace

    from aus_bank.control.verification import keypad

    for awaiting, digits in (("verification", "230419"), ("verification", "12"), ("otp", "4829")):
        ctx = SimpleNamespace(session=SimpleNamespace(awaiting=awaiting), lang="en")
        result = await keypad(ctx, digits)  # no database here: nothing is looked up or counted
        assert result.status is ResultStatus.DENIED and "all" in result.say


async def test_digits_typed_before_being_asked_are_answered_in_the_callers_language(monkeypatch):
    """Typed run, 27 Dec 2026: a Hindi caller heard "Thank you, you're verified" because no tool
    had yet told the bank which language the call was in."""
    from types import SimpleNamespace

    from aus_bank.api import session as api
    from aus_shared.api import KeypadRequest
    from aus_shared.envelope import ToolResult

    seen = []
    monkeypatch.setattr(api, "build_context", lambda s, evidence, **_: evidence)

    async def keypad(evidence, digits):
        seen.append(evidence.detected_language)
        return ToolResult(status=ResultStatus.OK)

    monkeypatch.setattr(api.verification, "keypad", keypad)

    async def get(call_id):
        return SimpleNamespace(awaiting="verification", auth_level=2)

    body = KeypadRequest(call_id="c1", digits="4821#", language="hi-IN")
    await api.keypad(body, SimpleNamespace(get=get), *[None] * 6)
    assert seen == ["hi-IN"]


def test_how_do_i_pay_is_not_a_question_about_the_dues():
    from aus_bank.control.answers import asks_only

    assert not asks_only("card_dues", "How do I do credit card payment")
    assert asks_only("card_dues", "How much is my credit card due")


def test_amount_filters():
    from aus_bank.control.handlers.data import _amount_range

    assert _amount_range(8499, "exact") == (Decimal("8499"), Decimal("8499"))
    assert _amount_range(2000, "about") == (Decimal("1800.0"), Decimal("2200.0"))
    assert _amount_range(5000, "at_least") == (Decimal("5000"), None)
    assert _amount_range(5000, "at_most") == (None, Decimal("5000"))
    assert _amount_range(None, "exact") == (None, None)


@pytest.mark.parametrize(
    "hint", ["both", "all my accounts", "dono account", "each account separately", "दोनों", "total"]
)
def test_words_that_ask_for_every_balance(hint):
    from aus_bank.control.handlers.data import TOTAL_WORDS

    assert TOTAL_WORDS.search(hint.lower())


@pytest.mark.parametrize(
    "hint", ["salary account", "the salary one", "salary wala", "सैलरी account"]
)
def test_words_that_mean_the_salary_account(hint):
    from aus_bank.control.handlers.data import SALARY_WORDS

    assert SALARY_WORDS.search(hint.lower())


def test_a_card_with_no_type_and_a_loan_with_no_number_read_naturally():
    typed = Candidate("credit", "CC-1", "0106", "Zenith+")
    untyped = Candidate("credit", "CC-2", "0496", "")
    loan = Candidate("loan", "LN100012", "0012", "Loan")
    assert typed.option() == "Credit card (Zenith+) ending 0 1 0 6"
    assert untyped.option() == "Credit card ending 0 4 9 6"
    assert loan.option() == "Loan"  # its key is ours, so it is never spoken
    # an empty card type must not match every hint
    assert resolve([typed, untyped], "zenith")[0].key == "CC-1"
    assert len(resolve([typed, untyped], "zenith")) == 1


def test_zenith_plus_is_found_however_it_is_said():
    card = Candidate("credit", "CC-1", "0106", "Zenith+")
    other = Candidate("debit", "DC-1", "3257", "RuPay Platinum")
    for hint in ("Zenith+", "zenith plus card", "my Zenith card"):
        assert [c.key for c in resolve([card, other], hint)] == ["CC-1"], hint


@pytest.mark.parametrize(
    ("said", "kind"),
    [
        ("मेरा debit card temporarily block कर दो।", "debit"),
        ("I lost my credit card", "credit"),
        ("मेरा क्रेडिट कार्ड खो गया", "credit"),
        ("My card is missing. Please block it.", None),  # two cards: ask
        ("Block my debit card, not the credit card", "debit"),
        ("credit card nahi, dusra wala", None),  # says only which one it is not: ask
        ("", None),
    ],
)
def test_card_kind_comes_from_the_callers_own_words(said, kind):
    """Rehearsal, 24 Dec 2026: the LLM left the hint out and the caller was asked again."""
    from aus_bank.control.resolve import card_kind_said

    assert card_kind_said(said) == kind


def test_second_account_is_found_by_position():
    from aus_bank.control.resolve import by_position

    accounts = [
        Candidate("savings", "1", "0017", "Platinum"),
        Candidate("savings", "2", "0018", "Digital"),
    ]
    assert [c.key for c in by_position(accounts, "second savings account")] == ["2"]
    assert by_position(accounts, "third account") == []  # they hold two
    assert by_position(accounts, "doosra account") == []  # "second" or "the other": ask
    assert by_position(accounts, "savings account") == []


@pytest.mark.parametrize(
    ("said", "language", "goes"),
    [
        ("Don't close the FD. I only want to know the premature-closure charges.", "en-IN", False),
        ("सिर्फ domestic online transactions चालू करने हैं, international नहीं।", "hi-IN", False),
        ("Yes please.", "en-IN", True),
        ("हाँ, जोड़ दीजिए", "hi-IN", True),
        ("Can I speak to someone from the loans team?", "en-IN", True),
        ("मुझे किसी executive से connect कर दीजिए", "hi-IN", True),
        ("ஆமாம்", "ta-IN", True),  # a preview language: we cannot judge, so never held back
        (None, None, True),
        # Review, 26 Dec 2026: money being transferred, and "ok" with something else after it.
        ("I want to transfer 5000 rupees to Rahul", "en-IN", False),
        ("Rahul ko 5,000 rupaye transfer kar do", "hi-IN", False),
        ("ok I will check", "en-IN", False),
        ("okay tell me my balance", "en-IN", False),
        ("transfer me to an agent", "en-IN", True),
        ("connect me, the money transfer failed", "en-IN", True),
    ],
)
def test_out_of_scope_transfer_needs_the_callers_agreement(said, language, goes):
    from aus_bank.control.transferring import caller_wants_a_person

    assert caller_wants_a_person(said, language) is goes


def _transfer(reason: str, said: str, earlier: tuple[str, ...] = ()):
    """The tool's answer; a transfer that goes ahead stops at the first write."""
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    from aus_bank.control.handlers.session_tools import transfer_to_human

    class Conn:
        async def fetch(self, sql, *_):
            if "audit.turns" in sql:
                return [{"text_redacted": line} for line in (said, *earlier)]
            raise InterruptedError("goes ahead")

    @asynccontextmanager
    async def acquire():
        yield Conn()

    ctx = SimpleNamespace(
        session=SimpleNamespace(interaction_id="AU-1", call_id="c1"),
        evidence=TurnEvidence(last_user_transcript=said, detected_language="hi-IN"),
        db=SimpleNamespace(acquire=acquire),
    )
    args = {"department": "cards_and_fraud", "reason_code": reason, "summary": "x"}
    return asyncio.run(transfer_to_human(ctx, args))


@pytest.mark.parametrize(
    "reason", ["explicit_request", "repair_loop_exceeded", "out_of_scope", "advice_requested"]
)
def test_nobody_is_transferred_who_did_not_ask(reason):
    """Live call AU-20261226-005039: misunderstood twice, then transferred, and the record said
    the caller had asked for it."""
    result = _transfer(reason, "नहीं नहीं, मेरे card की नहीं, ये वाले card की।", ("ये वाला card।",))
    assert (result.status.value, result.reason.value) == ("denied", "OFFER_FIRST")


def test_a_question_about_funds_is_not_a_request_for_the_wealth_desk():
    """r18, 26 Dec 2026: the caller was transferred, and we have the answer ourselves."""
    result = _transfer("advice_requested", "Can you tell me about the funds and all?")
    assert (result.status.value, result.reason.value) == ("denied", "OFFER_FIRST")


@pytest.mark.parametrize(
    ("reason", "said", "earlier"),
    [
        ("advice_requested", "हाँ, जोड़ दीजिए", ()),
        ("explicit_request", "मुझे किसी से बात करनी है", ()),
        ("explicit_request", "I want your supervisor", ()),
        ("explicit_request", "किसी और को बुलाइए", ()),
        ("explicit_request", "Credit card के बारे में।", ("किसी insaan से बात कराओ",)),  # asked before
        ("repair_loop_exceeded", "हाँ, कर दीजिए", ()),
        ("fraud_reported", "यह transaction मैंने नहीं किया", ()),  # never held back
        ("complaint", "आपकी service बहुत ख़राब है", ()),
    ],
)
def test_a_caller_who_asked_or_agreed_is_transferred(reason, said, earlier):
    with pytest.raises(InterruptedError):
        _transfer(reason, said, earlier)


# --- review, 26 Dec 2026 ----------------------------------------------------------------


def test_today_is_the_date_in_india(monkeypatch):
    """The server's clock is UTC: until 05:30 in India its date is still yesterday's."""
    from datetime import UTC, datetime

    from aus_shared import formatting

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 25, 20, 0, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(formatting, "datetime", Clock)
    assert formatting.today_in_india() == date(2026, 12, 26)


async def test_one_lost_audit_event_does_not_hold_up_the_rest():
    import asyncio

    from aus_bank.audit.writer import PostgresAuditWriter

    written = []

    async def lost():
        raise ConnectionError

    async def kept():
        await asyncio.sleep(0)
        written.append(1)

    writer = PostgresAuditWriter.__new__(PostgresAuditWriter)
    writer._pending = {"AU-1": {asyncio.create_task(lost()), asyncio.create_task(kept())}}
    await writer.drain("AU-1")
    assert written == [1]


@pytest.mark.parametrize(
    ("said", "action", "reply"),
    [
        ("On कर दो।", CardAction.BLOCK_TEMPORARY, Reply.UNCLEAR),
        ("On कर दीजिए", CardAction.CHANNEL_OFF, Reply.UNCLEAR),
        ("On कर दो।", CardAction.CHANNEL_ON, Reply.YES),
        ("Unblock कर दो।", CardAction.BLOCK_TEMPORARY, Reply.OTHER),
        ("हाँ, कर दो।", CardAction.BLOCK_TEMPORARY, Reply.YES),
    ],
)
def test_haan_heard_as_on_is_asked_again(said, action, reply):
    """Simulated call AU-20261226-004972: "Haan, kar do" came out as "On कर दो", the block was
    dropped and an unblock begun."""
    evidence = TurnEvidence(last_user_transcript=said, readback_completed=True)
    assert classify_reply(evidence, action=action) is reply
