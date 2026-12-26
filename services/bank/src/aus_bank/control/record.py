"""The interaction record: what the caller wanted, what was done, how the call ended.

The problem statement asks for a unique record per call with the recognised intent. Until
25 Dec 2026 the columns existed and stayed empty, and a call that blocked a card was saved as
"answered". Everything here is read from the call's own audit events by code; the LLM writes
none of it.
"""

from collections.abc import Iterable, Mapping
from typing import Any

from aus_shared.events import Disposition, EventType
from aus_shared.tools import ToolName

_BY_TOOL = {
    ToolName.GET_RATE: "rates_and_charges",
    ToolName.SEARCH_KNOWLEDGE: "product_question",
    ToolName.GET_ACCOUNT_BALANCE: "account_balance",
    ToolName.GET_FIXED_DEPOSIT: "fixed_deposit",
    ToolName.GET_LOAN_DETAILS: "loan_and_emi",
    ToolName.GET_CREDIT_CARD: "credit_card",
    ToolName.GET_DEBIT_CARD_STATUS: "debit_card",
    ToolName.GET_RECENT_TRANSACTIONS: "transactions",
    ToolName.GET_RELATIONSHIP_SUMMARY: "relationship_summary",
    ToolName.GET_PAST_REQUESTS: "earlier_request",
}
_BY_ACTION = {
    "block_temporary": "card_block",
    "block_permanent": "card_block",
    "unblock": "card_unblock",
    "channel_on": "card_controls",
    "channel_off": "card_controls",
}
_BY_TRANSFER = {
    "fraud_reported": "fraud_report",
    "complaint": "complaint",
    "out_of_scope": "unsupported_request",
    "advice_requested": "investment_advice",
}
UNVERIFIED = "account_help_not_verified"  # verification was asked for and never passed
GENERAL = "general_question"  # answered from the approved content, with no tool

_INTENT_WORDS = {
    "rates_and_charges": "rates and charges",
    "product_question": "a product question",
    "account_balance": "account balance",
    "fixed_deposit": "fixed deposit",
    "loan_and_emi": "loan and EMI",
    "credit_card": "credit card dues",
    "debit_card": "debit card status",
    "transactions": "transactions",
    "relationship_summary": "a summary of what they hold",
    "earlier_request": "an earlier request",
    "card_block": "blocking a card",
    "card_unblock": "unblocking a card",
    "card_controls": "card controls",
    "fraud_report": "a transaction they did not make",
    "complaint": "a complaint",
    "unsupported_request": "something this line cannot do",
    "investment_advice": "investment advice",
    "human_help": "a person",
    UNVERIFIED: "their account, without completing verification",
    GENERAL: "a general question",
}
_ACTION_WORDS = {
    "block_temporary": "card blocked temporarily",
    "block_permanent": "card blocked permanently",
    "unblock": "card unblocked",
    "channel_on": "switched on",
    "channel_off": "switched off",
}
_CHANNEL_WORDS = {"ecom": "online payments", "pos": "shop payments", "atm": "ATM withdrawals"}


def intent_of(tool: ToolName | str, args: Mapping[str, Any]) -> str | None:
    """The caller's need a tool call stands for. None for housekeeping (verify, confirm, end)."""
    if tool == ToolName.PREPARE_CARD_ACTION:
        return _BY_ACTION.get(str(args.get("action") or ""))
    if tool == ToolName.TRANSFER_TO_HUMAN:
        return _BY_TRANSFER.get(str(args.get("reason_code") or ""), "human_help")
    return _BY_TOOL.get(tool)  # type: ignore[arg-type]


def source_of(data: Mapping[str, Any]) -> str | None:
    """The rate-sheet rows or knowledge sections an answer came from, for the live page."""
    if rates := data.get("rates"):
        rows = ", ".join(str(r["id"]) for r in rates[:4])
        if since := rates[0]["effective_date"]:
            return f"rate sheet {rows}, effective {since}"
        return f"rate from the bank's documents, {rows}"  # not on the sheet, so no date
    if passages := data.get("passages"):
        return "; ".join(str(p["section"]) for p in passages[:2])[:160]
    return None


def build_record(
    events: Iterable[Mapping[str, Any]], caller_turns: int, ended_as: Disposition
) -> dict[str, Any]:
    """intents, actions, quality, disposition and a one-line summary, from the audit events."""
    intents: list[str] = []
    actions: list[dict[str, Any]] = []
    seen = {"challenged": False, "passed": False}
    quality = {"clarifications": 0, "refusals": 0, "sentences_stopped": 0, "bank_failures": 0}
    method = None
    for e in events:
        kind, result = e["type"], e.get("result_summary") or {}
        if kind == EventType.INTENT_RECOGNISED:
            if (intent := result.get("intent")) and intent not in intents:
                intents.append(intent)
        elif kind == EventType.ACTION_EXECUTED:
            keys = ("action", "card_kind", "last4", "channel", "reference")
            actions.append({k: result[k] for k in keys if result.get(k)})
        elif kind == EventType.AUTH_CHALLENGED:
            seen["challenged"] = True
        elif kind == EventType.AUTH_PASSED:
            seen["passed"] = True
            method = method or result.get("factor")
        elif kind == EventType.BANK_CALLED:
            status = result.get("status")
            quality["clarifications"] += status == "needs_clarification"
            quality["bank_failures"] += status == "unavailable"
        elif kind == EventType.POLICY_DECIDED:
            quality["refusals"] += e.get("decision") == "deny"
        elif kind == EventType.GUARD_BLOCKED:
            quality["sentences_stopped"] += int(result.get("count") or 1)
    if seen["challenged"] and not seen["passed"]:
        intents.append(UNVERIFIED)
    if not intents and caller_turns:
        intents.append(GENERAL)

    disposition = ended_as
    if ended_as is Disposition.ANSWERED:
        if actions:
            disposition = Disposition.COMPLETED
        elif not caller_turns:
            disposition = Disposition.ABANDONED  # hung up before saying anything
    return {
        "intents": intents,
        "actions": actions,
        "quality": quality,
        "disposition": disposition,
        "summary": _summary(intents, actions, method, disposition),
    }


def _summary(intents: list[str], actions: list[dict], method: str | None, how: Disposition) -> str:
    if not intents:
        return "The caller hung up without saying anything."
    parts = [f"Asked about {', '.join(_INTENT_WORDS.get(i, i) for i in intents)}."]
    if method:
        factor = {"dob": "date of birth", "debit_last4": "debit card digits"}.get(method, method)
        parts.append(f"Verified by {factor.replace('_', ' ')}.")
    for a in actions:
        done = _ACTION_WORDS.get(a.get("action", ""), str(a.get("action")))
        if a.get("channel"):
            done = f"{_CHANNEL_WORDS.get(a['channel'], a['channel'])} {done}"
        parts.append(f"Done: {done}, reference {a.get('reference', 'not recorded')}.")
    parts.append(f"Ended: {how.value}.")
    return " ".join(parts)
