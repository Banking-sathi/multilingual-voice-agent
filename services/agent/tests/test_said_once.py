"""The bank's sentence is heard once, even when the LLM repeats it a word differently.
Live call AU-20261229-011593: "... बंद हो गया है" was said twice."""

from aus_agent.safety.grounding import normalise, repeats
from aus_bank.control.answers import asks_only
from aus_bank.control.phrases import outcome
from aus_shared.banking import CardAction, CardChannel, CardKind

SAID = [
    normalise(
        "हो गया। आपका debit card जो 1 3 1 5 पर ख़त्म होता है, पर ATM से पैसे निकालना बंद हो गया है। "
        "Reference number AUC261229023769 है। SMS भी भेज दिया गया है।"
    )
]


def test_the_same_sentence_with_one_small_word_more():
    again = "आपका debit card जो 1 3 1 5 पर ख़त्म होता है, उस पर ATM से पैसे निकालना बंद हो गया है।"
    assert repeats(again, SAID)


def test_what_is_new_is_still_said():
    """Another card, a "not", another outcome, a question, a short line."""
    for new in (
        "आपका debit card जो 1 3 5 1 पर ख़त्म होता है, उस पर ATM से पैसे निकालना बंद हो गया है।",
        "आपका debit card जो 1 3 1 5 पर ख़त्म होता है, उस पर ATM से पैसे निकालना बंद नहीं हो गया है।",
        "आपका debit card जो 1 3 1 5 पर ख़त्म होता है, उस पर ATM से पैसे निकालना चालू हो गया है।",
        "और कुछ मदद चाहिए?",
        "बंद हो गया है अब।",
    ):
        assert not repeats(new, SAID), new
    assert not repeats("", SAID)


def test_the_outcome_is_a_whole_hindi_sentence():
    for action in (CardAction.CHANNEL_ON, CardAction.CHANNEL_OFF):
        said = outcome("hi", action, CardKind.DEBIT, "1315", CardChannel.ATM, "AUC1")
        assert "ख़त्म होता है, उस पर ATM" in said


def test_a_filler_in_front_does_not_change_the_question():
    assert asks_only("deposit", "ओ अच्छा और आप मेरा fixed deposit बता सकते हैं कितना है?")
    assert asks_only("balance", "Oh okay, and what is my balance?")
    assert not asks_only("deposit", "ओ अच्छा और मेरा fixed deposit तोड़ दो")
    assert not asks_only("balance", "मेरा balance और fixed deposit कितना है?")
