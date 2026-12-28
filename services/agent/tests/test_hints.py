import pytest

from aus_agent.hints import (
    ABOUT_NOTE,
    BETA_NOTE,
    DEPOSIT_RATE_NOTE,
    PAYMENT_MADE_NOTE,
    SPOKEN_LENGTH_NOTE,
    WAIT_NOTE,
    hints,
)


@pytest.mark.parametrize(
    "said",
    [
        "I sent 7,500 rupees to a friend yesterday. Did she get it?",
        "I've transferred the money, has it reached him?",
        "I paid ₹2,000 by UPI. Did it go through?",
        "मैंने आज सुबह 4,000 rupees transfer किए थे, सामने वाले को मिल गए क्या?",
        "मैंने कल पैसे भेजे थे, पहुँच गए क्या?",
        "Maine subah 5000 transfer kiye the, usko mile kya?",
    ],
)
def test_a_payment_already_made_is_looked_up(said):
    assert hints(said) == [PAYMENT_MADE_NOTE]


@pytest.mark.parametrize(
    "said",
    [
        "Send 5,000 rupees to Rahul.",
        "मेरे account से ₹5,000 Rahul को transfer कर दो",
        "Did I get my salary this month?",
        "What is the FD rate for 1 year?",
        "मेरी salary मिल गई क्या?",
        "I paid my card bill but the outstanding is the same.",
        "Vetta credit card की fee कितनी है?",
        "बेटा, मेरा balance बता दो",
        "I want a home loan of 20 lakh for 15 years",
        "पिछले 2 महीने में ₹5,000 से ऊपर के transactions बताइए",
    ],
)
def test_other_questions_get_no_note(said):
    assert hints(said) == []


@pytest.mark.parametrize(
    "said",
    [
        "I have 3 lakh to put away for two years. What can I choose?",
        "मुझे 2 लाख रुपये 18 महीने के लिए जमा करने हैं, क्या options हैं?",
    ],
)
def test_an_amount_and_a_period_get_the_rate_too(said):
    assert hints(said) == [DEPOSIT_RATE_NOTE]


@pytest.mark.parametrize(
    ("said", "general"),
    [
        ("Fixed deposit की जानकारी दीजिए।", True),
        ("Tell me about your home loans.", True),
        ("मुझे gold loan के बारे में बताइए", True),
        ("मेरे fixed deposit की जानकारी दीजिए।", False),
        ("Tell me about my fixed deposit.", False),
        ("Home loan की EMI कब है?", False),
        ("FD", False),
    ],
)
def test_a_product_in_general_is_not_the_callers_own(said, general):
    assert (ABOUT_NOTE in hints(said)) is general


@pytest.mark.parametrize(
    ("said", "general"),
    [
        ("Insurance के बारे में जानकारी दीजिए।", True),
        ("Tell me about your health insurance.", True),
        ("What is an FCNR deposit?", True),
        ("Mujhe Royale savings account ke baare mein bataiye.", True),
        ("What is the FD rate for 1 year?", False),
        ("Vetta card की annual fee के बारे में बताइए।", False),
        ("Tell me about my fixed deposit.", False),
        ("What is my balance?", False),
        ("What happened to the complaint? Just tell me what it was about.", False),
    ],
)
def test_an_overview_is_kept_short_enough_to_listen_to(said, general):
    """37 of 103 saved overviews took over 15 seconds to say, the longest 31 (27 Dec 2026)."""
    assert (SPOKEN_LENGTH_NOTE in hints(said)) is general


def test_a_caller_who_asks_to_wait_is_left_alone():
    assert hints("1 second आप wait करना, मैं card देखता हूँ") == [WAIT_NOTE]


def test_beta_before_credit_card_may_be_vetta():
    assert hints("बेटा, credit card पर airport lounge मिलता है क्या?") == [BETA_NOTE]
