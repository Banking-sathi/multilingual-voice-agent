"""The system check must notice what it is there to notice."""

from datetime import UTC, datetime
from decimal import Decimal

from aus_bank.audit.chain import link_hash
from aus_evals.system_check import FAIL, PASS, audit_findings, differences, expect_zero

SALT = b"test"


def chain(*events: tuple[str, dict]) -> list[dict]:
    out, prev = [], None
    for seq, (kind, summary) in enumerate(events, 1):
        e = {"interaction_id": "AU-1", "seq": seq, "ts": datetime.now(UTC), "actor": "bank",
             "type": kind, "result_summary": summary, "prev_hash": prev}  # fmt: skip
        e["hash"] = prev = link_hash(SALT, prev, e)
        out.append(e)
    return out


YES = ("confirmation.received", {"reply": "yes"})
DONE = ("action.executed", {"reference": "AUC1"})


def levels(events: list[dict]) -> list[str]:
    return [f.level for f in audit_findings({"AU-1": events}, SALT)]


def test_a_confirmed_action_passes():
    assert levels(chain(YES, DONE)) == [PASS, PASS]


def test_an_edited_event_breaks_the_chain():
    events = chain(YES, DONE)
    events[1]["result_summary"] = {"reference": "AUC2"}
    assert levels(events) == [FAIL, PASS]


def test_an_action_without_its_own_yes_fails():
    assert levels(chain(("confirmation.received", {"reply": "no"}), DONE)) == [PASS, FAIL]
    assert levels(chain(YES, DONE, DONE)) == [PASS, FAIL]


def test_differences_ignore_trailing_zeros_but_not_a_changed_or_repeated_row():
    assert differences([("a", Decimal("7.5"))], [("a", Decimal("7.50"))]) == 0
    assert differences([("a", 1)], [("a", 2)]) == 2
    assert differences([("a", 1)], [("a", 1), ("a", 1)]) == 1


def test_a_count_that_should_be_zero():
    assert expect_zero("x", 0).level == PASS
    assert expect_zero("x", 3, detail="rows").detail == "3 rows"
