"""Bank-written answers, due-date wording and the interaction record (decisions 102 to 107)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from aus_bank.control import answers
from aus_bank.control.handlers.data import due_on
from aus_bank.control.record import GENERAL, UNVERIFIED, build_record, intent_of, source_of
from aus_shared.events import Disposition, EventType

TODAY = date(2026, 12, 25)


@pytest.mark.parametrize(
    ("topic", "said"),
    [
        ("balance", "What is my account balance?"),
        ("balance", "account balance"),
        ("balance", "Mera balance kitna hai?"),
        ("balance", "मेरे अकाउंट का बैलेंस बताइए।"),
        ("balance", "What is the total balance in all my accounts?"),
        ("emi", "When is my next EMI due?"),
        ("emi", "Meri EMI kab hai aur kitni hai?".replace("aur ", "")),
        ("emi", "मेरी अगली किस्त कब है?"),
        ("card_dues", "How much is due on my credit card?"),
        ("card_dues", "Credit card ka bill kitna hai?"),
        ("deposit", "When does my FD mature?".replace("does ", "")),
        ("deposit", "मेरी एफडी कब मैच्योर होगी?"),
    ],
)
def test_a_simple_question_gets_the_banks_own_sentence(topic, said):
    assert answers.asks_only(topic, said)


@pytest.mark.parametrize(
    ("topic", "said"),
    [
        ("balance", "Why is my balance so low?"),
        ("balance", "What is my balance and my EMI?"),
        ("balance", "Balance transfer kar do"),
        ("balance", "What is my credit card balance?"),
        ("emi", "EMI kar do"),
        ("emi", "Can I skip my next EMI?"),
        ("emi", "How many EMIs are left?"),
        ("card_dues", "Credit card payment kar do"),
        ("card_dues", "What is my credit limit?"),
        ("card_dues", "Credit card ki bill date kya hai?"),
        ("card_dues", "How much is due on my card?"),  # which card is for the LLM to settle
        ("deposit", "Break my FD"),
        ("deposit", "FD ka interest rate kya hai?"),
        ("balance", ""),
        ("balance", None),
    ],
)
def test_anything_more_goes_to_the_llm(topic, said):
    assert not answers.asks_only(topic, said)


def test_a_past_due_date_is_never_called_due():
    data, facts = due_on(date(2026, 1, 22), TODAY)
    assert "last due date on record" in data["timing"]
    assert facts == ["2026-01-22"]
    for hindi in (True, False):
        said = answers.emi(hindi, Decimal(7000), date(2026, 1, 22), TODAY)
        assert "₹7,000" in said
        assert "due on" not in said
        assert "अगली" not in said


def test_a_coming_due_date_counts_the_days():
    data, facts = due_on(TODAY + timedelta(days=12), TODAY)
    assert "in 12 days" in data["timing"]
    assert "12" in facts
    assert "today" in due_on(TODAY, TODAY)[0]["timing"]
    assert "due on" in answers.emi(False, Decimal(7000), TODAY, TODAY)


def test_two_accounts_of_one_type_are_told_apart():
    rows = [("Digital", "1111", Decimal(5)), ("Digital", "2222", Decimal(7))]
    assert "ending 2 2 2 2" in answers.balances(False, rows, Decimal(12))
    rows = [("Digital", "1111", Decimal(5)), ("Royale", "2222", Decimal(7))]
    assert "ending" not in answers.balances(False, rows, Decimal(12))


def _event(kind, decision=None, **result):
    return {"type": kind, "decision": decision, "result_summary": result}


def test_a_card_block_is_recorded_as_completed():
    record = build_record(
        [
            _event(EventType.INTENT_RECOGNISED, intent="card_block"),
            _event(EventType.INTENT_RECOGNISED, intent="card_block"),
            _event(EventType.AUTH_CHALLENGED),
            _event(EventType.AUTH_PASSED, factor="dob"),
            _event(EventType.GUARD_BLOCKED, count=2),
            _event(
                EventType.ACTION_EXECUTED,
                action="block_temporary", card_kind="debit", last4="4821", channel=None,
                reference="AU123456",
            ),
        ],
        caller_turns=3,
        ended_as=Disposition.ANSWERED,
    )  # fmt: skip
    assert record["intents"] == ["card_block"]
    assert record["disposition"] is Disposition.COMPLETED
    assert record["actions"][0]["reference"] == "AU123456"
    assert "channel" not in record["actions"][0]
    assert record["quality"]["sentences_stopped"] == 2
    assert record["summary"] == (
        "Asked about blocking a card. Verified by date of birth. "
        "Done: card blocked temporarily, reference AU123456. Ended: completed."
    )


def test_calls_without_a_tool_still_say_what_happened():
    silent = build_record([], caller_turns=0, ended_as=Disposition.ANSWERED)
    assert silent["disposition"] is Disposition.ABANDONED
    assert silent["intents"] == []
    chat = build_record([], caller_turns=2, ended_as=Disposition.ANSWERED)
    assert chat["intents"] == [GENERAL]
    stopped = build_record([_event(EventType.AUTH_CHALLENGED)], 2, Disposition.ANSWERED)
    assert stopped["intents"] == [UNVERIFIED]
    moved = build_record([], caller_turns=2, ended_as=Disposition.TRANSFERRED)
    assert moved["disposition"] is Disposition.TRANSFERRED


def test_intents_come_from_the_tool_and_its_arguments():
    assert intent_of("get_loan_details", {}) == "loan_and_emi"
    assert intent_of("prepare_card_action", {"action": "channel_off"}) == "card_controls"
    assert intent_of("transfer_to_human", {"reason_code": "fraud_reported"}) == "fraud_report"
    assert intent_of("transfer_to_human", {"reason_code": "explicit_request"}) == "human_help"
    assert intent_of("start_verification", {}) is None


def test_the_source_of_a_rate_is_named():
    rates = [{"id": "F-03", "effective_date": "2026-04-23"}]
    assert source_of({"rates": rates}) == "rate sheet F-03, effective 2026-04-23"
    undated = [{"id": "F-76", "effective_date": ""}]
    assert source_of({"rates": undated}) == "rate from the bank's documents, F-76"
    assert source_of({"passages": [{"section": "Closing an FD early"}]}) == "Closing an FD early"
    assert source_of({"balance": 1}) is None
