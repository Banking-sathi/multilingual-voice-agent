"""The caller asks again (AU-20261229-011293): "AU distributor registration", six times."""

import pytest

from aus_agent.attempts import Attempts
from aus_agent.brain.agent import repair_note
from aus_agent.brain.prompt import approved_about, content_guard
from aus_agent.heard_names import right_names
from aus_agent.hints import NO_MORE_ON_SIF_NOTE, SAY_IT_IN_THIS_LANGUAGE_NOTE, hints
from aus_agent.language import asks_only_for_language


def test_the_whole_call_leads_to_the_registration():
    a = Attempts()
    assert a.heard("can you tell me about a u distributor registration?") is None
    assert "ARN-124591" in a.section
    a.we_said("AU distributor registration के बारे में मेरे पास जानकारी नहीं है।")
    note = a.heard("नहीं अब मैं बोल रहा हूँ कि A-Xcite distributor registration के बारे में जानकारी चाहिए")
    assert "2 times" in note and "ARN-124591" in note
    a.we_said("नहीं, मेरे पास Xcite distributor registration की जानकारी नहीं है।")
    note = a.heard("Exide नहीं Exide नहीं मैं बोल रहा हूँ Laksya e-commerce.")
    assert "3 times" in note and "ARN-124591" in note  # the words that stayed the same still count


def test_a_new_question_starts_again():
    a = Attempts()
    a.heard("Tell me about distributor registration")
    a.we_said("I don't have information about that.")
    assert a.heard("What is my account balance?") is None
    assert a.tries == ["What is my account balance?"] and a.section == ""


def test_an_answered_question_is_not_asked_again():
    a = Attempts()
    a.heard("Vetta card की annual fee कितनी है?")
    a.we_said("Vetta card की annual fee ₹2,999 है।")
    assert a.heard("Vetta card की late fee कितनी है?") is None
    assert len(a.tries) == 1


def test_a_sentence_in_two_pieces_is_one_try():
    a = Attempts()
    a.heard("Tell me about distributor")
    assert a.heard("registration please") is None
    assert a.tries == ["Tell me about distributor registration please"]


def test_twice_without_an_answer_at_hand_is_left_to_the_llm_and_three_times_is_not():
    a = Attempts()
    a.heard("Tell me about the crypto wallet")
    a.we_said("I don't have information about that.")
    assert a.heard("I said crypto wallet") is None
    a.we_said("I don't have information about that.")
    note = a.heard("No, I am asking about the crypto wallet")
    assert "3 times" in note and "say plainly" in note


@pytest.mark.parametrize(
    "said",
    [
        "What is the annual fee of the Vetta card?",
        "I want to open a savings account",
        "AU Small Finance Bank का interest rate पूछ रहा हूँ",  # its own name is no clue
        "हाँ",
    ],
)
def test_common_words_point_to_no_section(said):
    assert approved_about(said) == ""


def test_we_do_not_have_it_is_held_back_once_when_we_do():
    guard = content_guard()
    guard.known = approved_about("AU distributor registration")
    denial = "AU distributor registration के बारे में मेरे पास जानकारी नहीं है।"
    assert guard.problems(denial) == ["we_have_this"]
    note = repair_note([(denial, ["we_have_this"])], guard)
    assert "ARN-124591" in note
    assert guard.problems(denial) == []  # said again after a look, it is the answer
    assert guard.problems("AU का ARN number ARN-124591 है, जो 30 June 2029 तक valid है।") == []


def test_after_a_look_up_we_do_not_have_it_is_the_answer():
    guard = content_guard()
    guard.known = approved_about("SIF distributor registration")
    guard.note_looked_up()
    assert guard.problems("I don't have information about that.") == []


def test_more_we_do_not_have_is_fine_after_an_answer():
    guard = content_guard()
    guard.known = approved_about("SIF distributor registration")
    guard.note_said("AU Small Finance Bank is a registered SIF distributor.")
    assert guard.problems("I don't have information on the minimum amount.") == []


@pytest.mark.parametrize(
    ("heard", "meant"),
    [
        ("क्या आप मुझे SIP distributor के बारे में बताएंगे?", "क्या आप मुझे SIF distributor के बारे में बताएंगे?"),
        ("A-Xcite distributor registration", "SIF distributor registration"),
        ("SIP नहीं, SIP.", "SIP नहीं, SIF."),
        ("not SIP, SIP", "not SIP, SIF"),
        ("XIF", "SIF"),
        ("S.I.F. distributor", "SIF distributor"),
        ("एसआईएफ क्या है?", "SIF क्या है?"),
        # these stay
        ("What is an SIP?", "What is an SIP?"),
        ("SIP शुरू करनी है", "SIP शुरू करनी है"),
        ("SIP नहीं चाहिए, SIP बंद करो", "SIP नहीं चाहिए, SIP बंद करो"),
        ("Xcite credit card की fee", "Xcite credit card की fee"),
        ("मेरा CIF number", "मेरा CIF number"),
        ("AU mutual fund distributor है?", "AU mutual fund distributor है?"),
    ],
)  # fmt: skip
def test_sif_is_put_right_only_where_nothing_else_fits(heard, meant):
    assert right_names(heard) == meant


def test_no_sif_details_are_promised():
    assert NO_MORE_ON_SIF_NOTE in hints("क्या आप मुझे SIF distributor के बारे में बताएंगे?")
    assert NO_MORE_ON_SIF_NOTE not in hints("SIP शुरू करनी है")


@pytest.mark.parametrize(
    ("said", "only"),
    [
        ("क्या आप please English में बोल सकते हैं?", True),
        ("नहीं हाँ आप ये मुझे English में बताइए।", True),
        ("Can you speak in English please?", True),
        ("हिंदी में बात करो", True),
        ("मुझे English में FD का rate बताइए", False),
        ("Hindi mein FD rate batao", False),
        ("My card is lost", False),
    ],
)
def test_asked_only_for_the_language_the_last_answer_is_said_again(said, only):
    assert asks_only_for_language(said) is only
    assert (SAY_IT_IN_THIS_LANGUAGE_NOTE in hints(said)) is only
