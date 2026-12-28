"""The caller asks again (AU-20261229-011293): "AU distributor registration", six times."""

import pytest

from aus_agent.attempts import SAID_YES_NOTE, Attempts
from aus_agent.brain.agent import repair_note
from aus_agent.brain.prompt import approved_about, content_guard
from aus_agent.heard_names import right_names
from aus_agent.hints import (
    EARLIER_CALL_NOTE,
    LIT_NOTE,
    NO_MORE_ON_SIF_NOTE,
    SAY_IT_IN_THIS_LANGUAGE_NOTE,
    hints,
)
from aus_agent.language import LanguageTracker, ReplyLanguage, asks_only_for_language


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


@pytest.mark.parametrize(
    ("heard", "meant"),
    [
        ("Royal World Program", "Royale World Program"),
        ("मेरे asset के funds", "Mirae Asset के funds"),
        ("what is Carve called now?", "what is Karvy called now?"),
        ("Anvi Mutual Fund", "Navi Mutual Fund"),
        ("No Broker Services पर discount", "NoBroker Services पर discount"),
        ("swipe up cards", "SwipeUp Xcite cards"),
        ("E O Bank में home loan का BTM", "AU Bank में home loan का BT"),
        ("EMI NAAT से कट सकती है", "EMI NACH से कट सकती है"),
        ("NomO fail होने पर", "NACH fail होने पर"),
        ("FAT का declaration", "FATCA declaration"),
        ("Super Topper Plan किसके लिए", "Super Top-Up Plan किसके लिए"),
        ("IXigo में members के लिए", "ICSI members के लिए"),
        # these stay
        ("मेरे assets कितने हैं", "मेरे assets कितने हैं"),
        ("NOMO card की fee", "NOMO card की fee"),
        ("ixigo card की fee", "ixigo card की fee"),
        ("I want no broker in between", "I want no broker in between"),
        ("BTM Layout branch", "BTM Layout branch"),
        ("Royal Enfield loan", "Royal Enfield loan"),
        ("Swipe and Save debit card", "Swipe and Save debit card"),
    ],
)
def test_hard_words_from_the_banks_documents(heard, meant):
    assert right_names(heard) == meant


@pytest.mark.parametrize(
    ("said", "noted"),
    [
        ("LIT loan क्या होता है?", True),
        ("LIT लेने के बाद गाड़ी मेरे पास रहेगी क्या?", True),
        ("LIT में ज़्यादा से ज़्यादा कितना loan मिल सकता है?", True),
        ("LIT card पर loan मिलता है क्या?", False),
        ("LIT की annual fee?", False),
    ],
)
def test_lit_is_a_card_and_not_a_loan(said, noted):
    assert (LIT_NOTE in hints(said)) is noted


@pytest.mark.parametrize(
    ("said", "noted"),
    [
        ("Actually मैंने इससे पहले भी 1 call किया था आपको पता है?", True),
        ("हाँ मुझे बताइए कि like मैंने last क्यों call किया था।", True),
        ("Do you know why I called last time?", True),
        ("I called yesterday about my card.", True),
        ("मैंने कल शिकायत की थी, उसका क्या हुआ?", True),
        ("What is the status of the complaint I made last week?", True),
        ("मुझे शिकायत करनी है", False),
        ("Call me back please.", False),
        ("पहले मुझे FD का rate बताइए", False),
        ("What were my last five transactions?", False),
    ],
)
def test_an_earlier_call_is_looked_up(said, noted):
    assert (EARLIER_CALL_NOTE in hints(said)) is noted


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


OFFER = "IMPS तुरंत पैसे भेजने की सेवा है। इसके charge और limits जानना चाहेंगे, या इसे करने का तरीका?"


@pytest.mark.parametrize(
    ("ours", "said", "noted"),
    [
        (OFFER, "हाँ।", True),
        (OFFER, "जी हाँ, बताइए", True),
        ("Would you like to know the annual fee or the foreign currency charge?", "Yes.", True),
        (OFFER, "charge बताइए", False),
        (OFFER, "नहीं", False),
        ("Debit card या credit card?", "हाँ", False),  # a choice between things they hold
        ("SIF की जानकारी चाहिए या wealth desk से जोड़ूँ?", "हाँ", False),
        ("₹15 per transfer है।", "Okay.", False),
    ],
)
def test_yes_to_an_offer_of_two_things_is_not_asked_again(ours, said, noted):
    a = Attempts()
    a.heard("IMPS के बारे में बताइए")
    a.we_said(ours)
    a.heard(said)
    assert (a.yes_to_both(said) == SAID_YES_NOTE) is noted


def test_a_yes_in_two_pieces():
    """ "तो।" and then "हाँ।", as recognition wrote them."""
    a = Attempts()
    a.heard("और 10,00,000 पे।")
    a.we_said(OFFER)
    a.heard("तो।")
    a.heard("हाँ।")
    assert a.yes_to_both("हाँ।") == SAID_YES_NOTE


@pytest.mark.parametrize(
    ("wrote", "spoken"),
    [
        ("मैं आपको colleague से connect कर सकती हूँ।", "मैं आपको अपनी team से connect कर सकती हूँ।"),
        ("मैं आपको किसी colleague से जोड़ सकती हूँ।", "मैं आपको अपनी team से जोड़ सकती हूँ।"),
        ("I can connect you to a colleague.", "मैं आपको अपनी team से जोड़ सकती हूँ।"),
        ("यह नहीं बता सकती।-यदि आप चाहें", "यह नहीं बता सकती। यदि आप चाहें"),
        ("ब्याज 6.35% है। -5% नहीं।", "ब्याज 6.35% है। -5% नहीं।"),
    ],
)
def test_the_caller_hears_team_and_no_stray_dash(wrote, spoken):
    assert LanguageTracker(ReplyLanguage.HINDI).reply_text(wrote).strip() == spoken


def test_the_caller_hears_team_in_english():
    said = LanguageTracker(ReplyLanguage.ENGLISH).reply_text
    assert (
        said("Shall I connect you to one of our colleagues?") == "Shall I connect you to our team?"
    )
    assert said("A colleague can help.") == "Our team can help."
