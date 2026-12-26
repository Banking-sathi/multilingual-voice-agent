"""Tool schemas the LLM sees, per stage.

Arguments carry only what the caller said ("hints"). No schema may contain a customer ID,
token, auth level or confirmation flag: identity and consent are attached by code.
Kept byte-stable between turns so the prompt cache holds.
"""

from dataclasses import dataclass, field
from typing import Any

from aus_shared.banking import CardAction, CardChannel, Department, TransferReason
from aus_shared.events import Disposition
from aus_shared.tools import ToolName, ToolStage, tools_for_stage


@dataclass(frozen=True)
class ToolSpec:
    name: ToolName
    description: str
    properties: dict[str, Any] = field(default_factory=dict)
    required: tuple[str, ...] = ()


def _str(desc: str, enum: list[str] | None = None) -> dict[str, Any]:
    spec: dict[str, Any] = {"type": "string", "description": desc}
    if enum:
        spec["enum"] = enum
    return spec


HINT = (
    "The caller's own words naming the product, e.g. 'debit card', 'Royale wala', "
    "'ending 4821'. Always include it if the caller said it; omit only if unsaid."
)

SPECS: dict[ToolName, ToolSpec] = {
    s.name: s
    for s in [
        ToolSpec(
            ToolName.GET_RATE,
            "Look up any rate or charge on AU's rate sheet. It has: interest on savings, fixed, "
            "NRI and FCNR deposits and on every loan; loan processing fees; the minimum balance of "
            "every account, also of Ivy, Eternity, Student, AU Lite, Royale World and NRE or "
            "NRO current accounts, which no document describes. "
            "Credit cards: annual fee, foreign currency markup, interest on dues, late payment, "
            "cash withdrawal, going over the limit, failed autopay, EMI conversion, Xpress Loan, "
            "redeeming reward points, duplicate statement. Debit cards: annual fee, a new or "
            "replacement card, use abroad. Also NEFT, RTGS, IMPS, cheque book, cheque bounce, "
            "demand draft, locker rent, no dues certificate. It can compare: ask for the lowest "
            "fee or the highest rate.",
            {
                "product": _str(
                    "Product and charge, e.g. 'fixed deposit', 'cheque bounce charge'."
                ),
                "variant": _str("e.g. 'senior citizen'. Omit if unsaid."),
                "tenure": _str("Tenure as said, e.g. '1 year', '400 days'. Omit if unsaid."),
                "amount": _str("Amount as digits, e.g. '500000'. Omit if unsaid."),
            },
            ("product",),
        ),
        ToolSpec(
            ToolName.SEARCH_KNOWLEDGE,
            "Find a passage of the approved content again. All of it is already in your "
            "instructions, so answer from there. Only for something you expect there and cannot "
            "find. Write the query in English.",
            {"query": _str("Short English search query.")},
            ("query",),
        ),
        ToolSpec(
            ToolName.START_VERIFICATION,
            "Begin identity verification before any personal information or action.",
        ),
        ToolSpec(
            ToolName.SUBMIT_VERIFICATION,
            "Submit a verification answer the caller SPOKE. Keypad entries arrive automatically.",
            {
                "factor": _str("Which detail.", ["dob", "debit_last4", "credit_last4"]),
                "value": _str("Exactly what the caller said, as digits."),
            },
            ("factor", "value"),
        ),
        ToolSpec(
            ToolName.TRANSFER_TO_HUMAN,
            "Transfer the call to a human team with a context summary.",
            {
                "department": _str("Team.", [d.value for d in Department]),
                "reason_code": _str("Why.", [r.value for r in TransferReason]),
                "summary": _str(
                    "Two sentences for the human: what the caller wants and what was done."
                ),
            },
            ("department", "reason_code", "summary"),
        ),
        ToolSpec(
            ToolName.END_CALL,
            "End the call after the closing line has been spoken.",
            {"disposition": _str("Outcome.", [d.value for d in Disposition])},
            ("disposition",),
        ),
        ToolSpec(
            ToolName.GET_ACCOUNT_BALANCE,
            "Balance of the caller's savings account. With account_hint 'both' or 'all' it "
            "returns every account and the total; with 'salary' it returns the account that "
            "receives salary credits.",
            {"account_hint": _str(HINT)},
        ),
        ToolSpec(
            ToolName.GET_FIXED_DEPOSIT, "The caller's fixed deposit: value, rate, maturity date."
        ),
        ToolSpec(
            ToolName.GET_LOAN_DETAILS, "The caller's loan: outstanding, EMI, EMIs left, due date."
        ),
        ToolSpec(ToolName.GET_CREDIT_CARD, "The caller's credit card: dues, limit, due date."),
        ToolSpec(
            ToolName.GET_DEBIT_CARD_STATUS,
            "Status of the caller's debit card and its three switches: online_payments "
            "(e-commerce, online shopping, internet), shop_payments (POS, card machines in "
            "shops) and atm_withdrawals.",
            {"card_hint": _str(HINT)},
        ),
        ToolSpec(
            ToolName.GET_RECENT_TRANSACTIONS,
            "Find transactions on the caller's savings accounts, newest first. With no "
            "account_hint it searches every savings account, so do not ask which account "
            "first. Returns how many match and their totals, worked out by the bank.",
            {
                "account_hint": _str(
                    "Only if the caller named one account, e.g. 'ending 4821', 'Royale wala' "
                    "or 'salary account'. Omit to search all savings accounts."
                ),
                "count": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "description": "How many to return, for 'last 3' or 'last 10'. Default 5.",
                },
                "position": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "One transaction counted back from the newest: 10 for 'the "
                    "10th last transaction' or 'last 10th', 2 for 'the one before that'. "
                    "Counts all transactions unless the caller says payment or credit in "
                    "this request.",
                },
                "on_date": _str(
                    "A day the caller named, as YYYY-MM-DD, or a whole month they named "
                    "('November mein'), as YYYY-MM. Only what they said."
                ),
                "to_date": _str("The last day of a range they named; on_date is its first day."),
                "type": _str(
                    "Only money in (credit) or only money out (debit). 'Payments', 'spent' and "
                    "'kharch' mean debit; 'received' and 'aaya' mean credit.",
                    ["credit", "debit"],
                ),
                "amount": {
                    "type": "number",
                    "description": "An amount the caller said, in rupees, e.g. 8499.",
                },
                "amount_match": _str(
                    "How to use amount: 'about' for 'around 2,000', 'at_least' for 'above "
                    "5,000', 'at_most' for 'below'. Default exact.",
                    ["exact", "about", "at_least", "at_most"],
                ),
                "period": _str(
                    "When, if the caller said it. The bank works out the dates.",
                    [
                        "today",
                        "yesterday",
                        "last_7_days",
                        "this_week",
                        "last_week",
                        "this_month",
                        "last_month",
                        "last_30_days",
                    ],
                ),
                "contains": _str(
                    "A word to find in the description: 'salary', 'UPI', 'refund', 'ATM', "
                    "'EMI', 'NEFT', 'IMPS', 'POS', 'cheque', 'bill', 'recharge', 'interest'."
                ),
            },
        ),
        ToolSpec(
            ToolName.GET_RELATIONSHIP_SUMMARY,
            "Overview of all products the caller holds: each account's balance, the totals "
            "(deposits, loans, card dues), the account with the highest balance, the account "
            "that receives salary, and what falls due in the coming days.",
            {"days_ahead": {"type": "integer", "minimum": 1, "maximum": 60}},
        ),
        ToolSpec(
            ToolName.GET_PAST_REQUESTS,
            "What the caller asked for on earlier calls in the last 30 days: requests passed to "
            "a team, their status, and card actions done. For 'I called yesterday', 'what "
            "happened to my complaint'.",
        ),
        ToolSpec(
            ToolName.PREPARE_CARD_ACTION,
            "Prepare one card action. Returns a read-back sentence to speak exactly, then wait "
            "for the caller's answer. For two actions, prepare the second after the first is "
            "answered.",
            {
                "card_hint": _str(HINT),
                "action": _str("Action.", [a.value for a in CardAction]),
                "channel": _str(
                    "For channel actions only. ecom: e-commerce, online. pos: shops, card "
                    "machines. atm: cash withdrawal.",
                    [c.value for c in CardChannel],
                ),
            },
            ("action",),
        ),
        ToolSpec(
            ToolName.CONFIRM_CARD_ACTION,
            "Call after the caller answers the read-back. The system checks their actual words.",
            {"pending_id": _str("The id returned by prepare_card_action (optional).")},
        ),
        ToolSpec(
            ToolName.REQUEST_STEP_UP,
            "Send a one-time code for actions that need extra security. The caller types it on "
            "the keypad.",
        ),
    ]
}


def specs_for_stage(stage: ToolStage) -> list[ToolSpec]:
    """Stable order (by name) so the prompt cache holds."""
    return [SPECS[name] for name in sorted(tools_for_stage(stage))]


def to_json_schema(spec: ToolSpec) -> dict[str, Any]:
    return {
        "name": spec.name.value,
        "description": spec.description,
        "parameters": {
            "type": "object",
            "properties": spec.properties,
            "required": list(spec.required),
            "additionalProperties": False,
        },
    }
