"""What the last call was about, for "why did I call last time?" (29 Dec 2026)."""

from datetime import date

from aus_bank.control.handlers.data import _last_call

TODAY = date(2026, 12, 29)


def _call(name, day, *said):
    return [{"interaction_id": name, "day": date(2026, 12, day), "said": s} for s in said]


def test_the_newest_call_with_a_topic():
    lines = _call("b", 29, "Hello.", "Okay ठीक है Thank You.") + _call(
        "a", 28, "IMPS money transfer के बारे में जानना था।"
    )
    last = _last_call(lines, TODAY)
    assert last["on"]["display"] == "yesterday"
    assert last["caller_said"] == ["IMPS money transfer के बारे में जानना था।"]


def test_asking_about_the_last_call_is_not_its_topic():
    asked = (
        "जी actually क्या आप मुझे बता सकते हैं कि मैंने last time call किया था?",
        "मैंने इससे पहले भी 1 call किया था आपको पता है?",
        "Do you know why I called last time?",
    )
    lines = _call("b", 29, *asked) + _call("a", 29, "What is the fee of the Vetta card?")
    last = _last_call(lines, TODAY)
    assert last["on"]["display"] == "today"
    assert last["caller_said"] == ["What is the fee of the Vetta card?"]
    assert _last_call(_call("b", 29, *asked), TODAY) is None


def test_an_older_call_has_its_date():
    last = _last_call(_call("a", 21, "Tell me about gold loans please"), TODAY)
    assert "21" in last["on"]["display"]


def test_a_long_call_keeps_its_first_twenty_lines():
    said = [f"question number {n} about gold loans" for n in range(30)]
    assert len(_last_call(_call("a", 29, *said), TODAY)["caller_said"]) == 20
