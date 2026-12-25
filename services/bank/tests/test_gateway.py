import pytest

from aus_bank import faults
from aus_bank.control.context import Session
from aus_bank.control.gateway import UnknownCall, handle_tool_call
from aus_bank.control.policy import load_policy
from aus_bank.control.registry import registered_tools
from aus_shared.api import ToolCallRequest, TurnEvidence
from aus_shared.envelope import ReasonCode, ResultStatus
from aus_shared.events import EventType
from aus_shared.tools import ToolName

policy = load_policy()


def test_every_tool_has_a_handler():
    assert registered_tools() == frozenset(ToolName)


async def _call(name, call_id, sessions, audit, settings, **args):
    return await handle_tool_call(
        name,
        ToolCallRequest(call_id=call_id, args=args),
        sessions=sessions,
        policy=policy,
        audit=audit,
        settings=settings,
    )


def _requested(audit) -> dict:
    return next(e for e in audit.events if e["type"] is EventType.TOOL_REQUESTED)


async def test_unverified_caller_is_refused_and_audited(sessions, audit, settings):
    result = await _call(ToolName.GET_ACCOUNT_BALANCE, "call-anon", sessions, audit, settings)
    assert result.status is ResultStatus.NEEDS_VERIFICATION
    assert result.data == {}
    assert audit.types() == [
        EventType.INTENT_RECOGNISED,
        EventType.TOOL_REQUESTED,
        EventType.POLICY_DECIDED,
    ]
    assert audit.events[0]["result_summary"] == {"intent": "account_balance"}


async def test_handler_failure_is_unavailable_and_audited_both_sides(sessions, audit, settings):
    # No database in a unit test, so the handler fails: the agent must hear "unavailable".
    result = await _call(ToolName.GET_ACCOUNT_BALANCE, "call-verified", sessions, audit, settings)
    assert result.status is ResultStatus.UNAVAILABLE
    assert result.reason is ReasonCode.BANK_ERROR
    assert audit.types() == [
        EventType.INTENT_RECOGNISED,
        EventType.TOOL_REQUESTED,
        EventType.POLICY_DECIDED,
        EventType.ERROR,
        EventType.BANK_CALLED,
    ]


async def test_injected_bank_error_is_reported_as_unavailable(sessions, audit, settings):
    faults.set_fault(faults.FaultPlan(mode=faults.FaultMode.ERROR, remaining=1))
    try:
        result = await _call(ToolName.GET_LOAN_DETAILS, "call-verified", sessions, audit, settings)
    finally:
        faults.clear_fault()
    assert result.status is ResultStatus.UNAVAILABLE
    assert result.reason is ReasonCode.BANK_ERROR
    assert EventType.ERROR in audit.types()


async def test_audit_masks_full_numbers_but_keeps_last4(sessions, audit, settings):
    await _call(
        ToolName.GET_ACCOUNT_BALANCE,
        "call-verified",
        sessions,
        audit,
        settings,
        account_hint="2201234567892752 or 4821",
    )
    assert _requested(audit)["args_masked"] == {"account_hint": "XXXXXXXXXXXX2752 or 4821"}


async def test_audit_never_stores_verification_answers(sessions, audit, settings):
    await _call(
        ToolName.SUBMIT_VERIFICATION, "call-anon", sessions, audit, settings,
        factor="dob", value="23041987",
    )  # fmt: skip
    assert audit.events[0]["args_masked"] == {"factor": "dob", "value": "[redacted]"}


async def test_unknown_call_is_rejected(sessions, audit, settings):
    with pytest.raises(UnknownCall):
        await _call(ToolName.GET_RATE, "no-such-call", sessions, audit, settings)


async def test_end_call_gives_the_server_goodbye(sessions, audit, settings):
    result = await _call(
        ToolName.END_CALL, "call-anon", sessions, audit, settings, disposition="answered"
    )
    assert result.status is ResultStatus.OK
    assert result.data["hang_up"] is True
    assert "good day" in result.say or "दिन शुभ रहे" in result.say


@pytest.mark.parametrize(
    ("channel", "asked"), [("phone", True), ("browser", True), ("eval_text", False)]
)
async def test_a_voice_call_ends_with_a_rating_request(channel, asked, sessions, audit, settings):
    """The bank's sample calls end on a 1 to 5 rating (decision 96). Text evals do not."""
    sessions.put(Session(call_id="call-voice", interaction_id="AU-TEST-9", channel=channel))
    result = await _call(
        ToolName.END_CALL, "call-voice", sessions, audit, settings, disposition="answered"
    )
    assert result.status is ResultStatus.OK and result.data["ask_rating"] is asked
    assert ("1 to 5" in result.say) is asked


async def _end(transcript, sessions, audit, settings):
    return await handle_tool_call(
        ToolName.END_CALL,
        ToolCallRequest(
            call_id="call-anon",
            args={"disposition": "answered"},
            evidence=TurnEvidence(last_user_transcript=transcript),
        ),
        sessions=sessions,
        policy=policy,
        audit=audit,
        settings=settings,
    )


@pytest.mark.parametrize(
    "said",
    [
        # Finale demo, 22 Dec 2026: this question ended the call.
        "अच्छा जी क्या आप मुझे like India के President का name बता सकते हैं?",
        "Who is the president of India?",
        "Loan ke baare mein bataiye",
        "What is the weather in Jaipur today",
    ],
)
async def test_end_call_refused_while_the_caller_still_asks(said, sessions, audit, settings):
    result = await _end(said, sessions, audit, settings)
    assert result.status is ResultStatus.DENIED
    assert result.reason is ReasonCode.CALLER_NOT_DONE
    assert result.say is None  # nothing is spoken; the LLM answers instead


@pytest.mark.parametrize(
    "said",
    [
        "Bye",
        "That's all, thanks.",
        "Theek hai, baad mein baat karte hain.",
        "नहीं, धन्यवाद",
        "nahi",
        "बस इतना ही",
        "call cut kar do",
        "நன்றி",
        "ਧੰਨਵਾਦ ਜੀ",
        "",
    ],
)
async def test_end_call_allowed_when_the_caller_closes(said, sessions, audit, settings):
    result = await _end(said, sessions, audit, settings)
    assert result.status is ResultStatus.OK
    assert result.data["hang_up"] is True


def test_every_closing_line_wishes_a_good_day_and_never_says_namaste():
    """Owner's request, 25 Dec 2026: "namaste" opens a call, it does not close one."""
    from aus_bank.control import phrases

    for line in (phrases.goodbye, phrases.goodbye_with_rating):
        assert "दिन शुभ रहे" in line(True) and "नमस्ते" not in line(True)
        assert "Have a good day" in line(False)
