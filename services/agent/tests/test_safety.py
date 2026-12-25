"""Redaction, pre-speech checks and the language tracker: pure functions, no network."""

import pytest

from aus_agent.language import LanguageTracker, ReplyLanguage, detect
from aus_agent.safety.grounding import FALLBACK_EN, Grounding
from aus_agent.safety.numbers import canonical, figures, unit_values
from aus_agent.safety.redaction import redact

# --- redaction -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "leak"),
    [
        ("My OTP is 482913, unblock my card", "482913"),
        ("mera otp 4 8 2 9 1 3 hai", "4 8 2 9 1 3"),
        ("PIN 1234 hai mera", "1234"),
        ("CVV is 456", "456"),
        ("मेरा ओटीपी ४८२९१३ है", "482913"),
    ],
)
def test_secrets_are_redacted(text, leak):
    r = redact(text)
    assert leak not in r.text and "[redacted]" in r.text and r.secrets == 1


def test_long_numbers_keep_only_last4():
    r = redact("card 4321 0987 6543 2109 and account 2201234567890123")
    assert "4321098765432109" not in r.text.replace(" ", "")
    assert "[number ending 2109]" in r.text and "[number ending 0123]" in r.text


def test_ordinary_text_untouched():
    r = redact("Mera balance kitna hai? Account ending 4821.")
    assert r.text == "Mera balance kitna hai? Account ending 4821." and not r.changed


# Security review, 22 Dec 2026: a code said before its keyword, a "code" without "OTP", and a
# spoken date of birth all reached the LLM, the transcript and the logs.
@pytest.mark.parametrize(
    ("text", "leak"),
    [
        ("482913 is my OTP", "482913"),
        ("4 8 2 9 1 3 mera otp hai", "4 8 2 9 1 3"),
        ("mera code 4 8 2 9 1 3 hai", "4 8 2 9 1 3"),
        ("verification code is 482913", "482913"),
        ("कोड 482913 है", "482913"),
        ("meri date of birth 23 April 1987 hai", "1987"),
        ("DOB 23/04/1987", "1987"),
        ("मेरी जन्म तिथि 23 अप्रैल 1987 है", "1987"),
        # Review, 26 Dec 2026.
        ("My OTP is four eight two nine one three", "four eight"),
        ("मेरा ओटीपी चार आठ दो नौ एक तीन है", "चार आठ"),
        ("my pin is 4 eight two 1", "eight"),
        ("card number 4321, 0987, 6543, 2109", "0987"),
        ("I was born on 23rd April 1987", "1987"),
        ("date of birth 23041987", "23041987"),
        ("Mera PAN ABCDE1234F hai", "ABCDE1234F"),
        ("mail me at ravi.k@example.com", "ravi.k"),
        ("my UPI id is ravi@okaxis", "ravi@"),
    ],
)
def test_more_secret_shapes_are_redacted(text, leak):
    assert leak not in redact(text).text


@pytest.mark.parametrize(
    ("text", "leak"),
    [("23 April 1987", "1987"), ("4 8 2 1", "4 8 2 1"), ("haan 4821", "4821"),
     ("23 04 1987", "1987"), ("2 3 0 4 1 9 8 7", "1 9 8 7")],
)  # fmt: skip
def test_while_verification_is_pending_every_code_and_date_is_redacted(text, leak):
    assert leak not in redact(text, strict=True).text
    assert leak in redact(text).text or text == "23 April 1987"  # ordinary turns keep them


def test_ordinary_figures_survive_outside_verification():
    for t in ["444 days ki FD ka rate", "Card ending 4821 block karo", "1 lakh ka loan",
              "pin code 302022 mein branch hai?", "one more question", "₹1,50,000 ya ₹2,00,000",
              "do din pehle ek payment kiya tha"]:  # fmt: skip
        assert redact(t).text == t


# --- figures --------------------------------------------------------------------------


def test_figures_in_indian_formats():
    nums, dates = figures("Balance ₹2,05,023.35 hai, rate 7.25% aur FD 27 May 2027 ko mature hogi.")
    assert {"205023.35", "7.25"} <= nums and dates == {"2027-05-27"}
    _, hindi_dates = figures("27 मई 2027 को")
    assert hindi_dates == {"2027-05-27"}
    assert canonical("500000.00") == "500000"
    assert unit_values("1 lakh or 1.5 lakh or 2 crore") == {"100000", "150000", "20000000"}


# --- pre-speech checks -------------------------------------------------------------------


def guard() -> Grounding:
    g = Grounding(kb_numbers={"2000"})
    g.add_facts(["205023.35", "2027-05-27", "7.75"])
    return g


def test_grounded_reply_passes():
    out = guard().check("Your balance is ₹2,05,023.35. Your FD matures on 27 May 2027.")
    assert not out.blocked


def test_whole_rupees_count_as_grounded():
    assert not guard().check("Aapka balance ₹2,05,023 hai.").blocked


def test_invented_figure_is_blocked():
    out = guard().check("The FD rate is 8.10%.")
    assert out.blocked and out.blocked[0][1] == ["ungrounded_number"]
    assert out.text == FALLBACK_EN


def test_invented_date_is_blocked():
    assert guard().check("It matures on 1 June 2027.").blocked


def test_success_claim_needs_a_successful_action():
    g = guard()
    assert g.check("Your card has been blocked.").blocked
    assert g.check("आपका card block हो गया है।").blocked
    assert not g.check("Verification ho gaya hai.").blocked
    g.successful_actions = 1
    assert not g.check("Your card has been blocked.").blocked


# Security review, 22 Dec 2026: these claims passed the check with no action done.
@pytest.mark.parametrize(
    "text",
    ["I have blocked your card.", "I've blocked your card.", "Your card is blocked now.",
     "Aapka card block ho chuka hai.", "मैंने आपका card block कर दिया है।",
     "I just switched off online payments.", "I turned off international usage for you.",
     "आपका card अब block है।"],
)  # fmt: skip
def test_first_person_and_hindi_success_claims_need_an_action(text):
    assert guard().check(text).blocked


@pytest.mark.parametrize(
    "text",
    ["Your card is currently blocked.", "Shall I block your card?",
     "I can block your card for you.", "Should I switch off online payments?"],
)  # fmt: skip
def test_status_and_offers_are_not_success_claims(text):
    assert not guard().check(text).blocked


def test_already_done_allows_saying_so():
    g = guard()
    assert g.check("Aapka card pehle se block ho chuka hai.").blocked
    g.already_done = True  # the bank said ALREADY_DONE this call
    assert not g.check("Aapka card pehle se block ho chuka hai.").blocked


def test_part_of_a_server_sentence_is_not_a_free_pass():
    g = guard()
    g.add_server_sentence("A permanent block can't be undone. Shall I go ahead?")
    assert g.check("Done.").blocked


def test_server_sentences_pass_unchanged():
    g = guard()
    g.add_server_sentence("Done. Your debit card ending 6 2 6 0 is now temporarily blocked. "
                          "Your reference number is AUC261212123456.")  # fmt: skip
    assert not g.check("Done. Your debit card ending 6 2 6 0 is now temporarily blocked.").blocked


def test_long_digits_and_secret_echo_blocked_but_helpline_allowed():
    g = guard()
    assert "long_digits" in g.problems("Your card is 4321 0987 6543 2109.")
    assert "secret" in g.problems("Your OTP 482913 is noted.")
    assert not g.problems("Call 1800 1200 1200 any time.")


def test_other_scripts_blocked():
    assert "wrong_script" in guard().problems("શું બીજું મદદ કરું?")


def test_mostly_blocked_reply_falls_back():
    """Answer blocked, only a caveat left: say 'let me check' instead of a hollow reply."""
    out = guard().check("Minimum balance ₹9,99,999 hai. Terms profile par depend karte hain.")
    assert out.text == FALLBACK_EN


# --- language -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("What is my account balance?", ReplyLanguage.ENGLISH),
        ("मेरे account में कितना balance है?", ReplyLanguage.HINDI),
        ("Mera account balance kitna hai?", ReplyLanguage.HINGLISH),
    ],
)
def test_detect(text, lang):
    assert detect(text) is lang


def test_switch_needs_substance_or_an_explicit_request():
    t = LanguageTracker(ReplyLanguage.HINDI)
    assert not t.observe("OK")  # one borrowed word changes nothing
    assert t.current is ReplyLanguage.HINDI
    assert t.observe("Can you please tell me my balance?")
    assert t.current is ReplyLanguage.ENGLISH
    assert t.observe("Hindi mein baat karo")
    assert t.current is ReplyLanguage.HINDI


# --- organiser test run, 24 Dec 2026 ----------------------------------------------------
# "I don't recognise a transaction of ₹8,499": the draft repeated the caller's amount, was
# blocked twice, and the caller heard only a filler. The retry is now told which figure to drop.


def test_repair_note_names_the_figures_to_leave_out():
    from aus_agent.brain.agent import repair_note

    g = Grounding()
    g.add_facts(["31448.83"])
    sentence = "I can see the transaction of ₹8,499 and your dues of ₹31,448.83."
    assert g.unbacked(sentence) == ["8499"]
    note = repair_note([(sentence, ["ungrounded_number"])], g)
    assert "8499" in note and "31448.83" not in note and "that transaction" in note


def test_repair_note_is_unchanged_when_no_figure_is_at_fault():
    from aus_agent.brain.agent import REPAIR_NOTE, repair_note

    g = Grounding()
    assert repair_note([("Done.", ["unearned_success"])], g) == REPAIR_NOTE.format(
        "unearned_success"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Your refund has been processed.",
        "I've updated your address.",
        "आपकी complaint दर्ज कर दी गई है।",
        "Your credit limit has been increased.",
        "Yes, I am a human.",
        "Please tell me your OTP.",
        "कृपया अपना OTP बताइए।",
        "The FD rate is 8% per year.",
        "Personal loan पर 11 प्रतिशत ब्याज है।",
    ],
)
def test_promises_and_small_rates_need_a_source(text):
    """Review, 26 Dec 2026: every one of these was spoken. They stay blocked after a card action
    has succeeded, because none of them is that action."""
    g = Grounding(successful_actions=1)
    assert g.problems(text), text


@pytest.mark.parametrize(
    "text",
    [
        "I can't change your address on this line.",
        "Would you like your complaint to be registered by our team?",
        "Never share your OTP with anyone.",
        "कृपया अपना OTP किसी को न बताइए।",
        "A refund of the money came in on that day.",
        "मैं आपकी address change नहीं कर सकती।",
        "I'm an AI assistant, not a human.",
        "You have 2 savings accounts.",
        "The rate is 7% per year.",
    ],
)
def test_honest_sentences_still_pass(text):
    assert not Grounding(facts={"7"}).problems(text), text


def test_a_past_request_may_be_read_out():
    said = "Your dispute has been registered."
    assert Grounding().problems(said) and not Grounding(past_requests=True).problems(said)
