"""Redaction, pre-speech checks and the language tracker: pure functions, no network."""

import re

import pytest

from aus_agent.brain.agent import repair_note
from aus_agent.brain.prompt import kb_dates, kb_numbers, kb_phones
from aus_agent.heard_names import right_names
from aus_agent.language import LanguageTracker, ReplyLanguage, detect
from aus_agent.safety.grounding import FALLBACK_EN, Grounding
from aus_agent.safety.numbers import canonical, figures, unit_values
from aus_agent.safety.redaction import redact
from aus_agent.services import KEYTERMS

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


@pytest.mark.parametrize(
    "said", ["शुं तमने इसके features के बारे में और जानना है?", "या card ची fee ₹199 आहे।"]
)
def test_gujarati_or_marathi_words_in_a_hindi_reply_are_stopped(said):
    """a17, 26 Dec 2026: a Hindi answer ended in half a Gujarati sentence, in Devanagari."""
    g = Grounding(facts={"199"})
    assert g.problems(said) == ["wrong_script"]
    g.use_language("", preview=True)  # a Marathi call
    assert not g.problems(said)


@pytest.mark.parametrize(
    ("asked", "said", "held"),
    [
        ("Loan against property की processing fee कितनी है?",
         "मेरे पास Loan Against Property की processing fee की जानकारी नहीं है।", True),
        ("NRE current account में minimum balance कितना है?",
         "NRE current account का minimum balance मुझे उपलब्ध जानकारी में नहीं दिख रहा।", True),
        ("नया debit card बनवाने का charge कितना है?",
         "नए debit card का charge इस line पर उपलब्ध नहीं है।", True),
        ("What does a locker cost, what is the rent?", "I don't have that information.", True),
        # The sentence for questions about the agent itself, given to a product question.
        ("What is an FCNR deposit?",
         "I don’t have information about that. I can help with your banking questions.", True),
        ("Vehicle loan के बारे में जानकारी दीजिए।", "मेरे पास इसकी जानकारी नहीं है।", True),
        ("Digital account के बारे में बताइए।", "इसमें cheque book उपलब्ध नहीं है।", False),
        ("मेरे personal loan के बारे में बताइए।", "मेरे पास इसकी जानकारी नहीं है।", False),
        ("What is the AI model that you run on?", "I don't have information about that.", False),
        # Nothing of ours to look up, or not a "no" at all.
        ("HDFC Bank में FD पर कितना interest है?",
         "मेरे पास HDFC Bank की FD interest rate की जानकारी नहीं है।", False),
        ("FD के interest पर TDS कितना कटता है?", "मेरे पास TDS की जानकारी नहीं है।", False),
        ("आज का मौसम कैसा है?", "मेरे पास इसकी जानकारी नहीं है।", False),
        ("Digital account का minimum balance?", "इसमें कोई minimum balance नहीं है।", False),
        ("Does the Ivy debit card have a fee?", "The Ivy debit card does not have a fee.", False),
    ],
)  # fmt: skip
def test_we_do_not_have_it_is_said_only_after_a_look(asked, said, held):
    """26 Dec 2026: 15 of 530 answers said so without looking, and 10 of the 15 were wrong."""
    g = Grounding()
    g.note_caller(asked)
    assert ("not_looked_up" in g.problems(said)) is held
    if held:
        repair_note([(said, g.problems(said))], g)
        assert not g.problems(said), "held back once: the second time it is the answer"
        g.note_caller(asked)
        g.unlooked = False  # a tool was called
        assert not g.problems(said)


def test_a_date_in_the_approved_content_may_be_said():
    """m12, 26 Dec 2026: "since when are these rates in force?" got only "one second, I'll check
    that again". The answer was right, and its date was blocked: twice, so nothing was left."""
    g = Grounding(kb_numbers=set(kb_numbers()), dates=set(kb_dates()))
    assert not g.problems("ये rates 23 April 2026 से लागू हैं।")
    assert not g.problems("MediBuddy membership has not been issued since 1 July 2026.")
    assert g.problems("आपकी EMI 14 March 2027 को due है।") == ["ungrounded_date"]


@pytest.mark.parametrize(
    "said",
    [
        "NRI help के लिए +91-1417141000 पर call कीजिए।",
        "NRI help के लिए 0141-7141000 पर call कीजिए।",
        "You can call 0141 714 1000 or email nriservices@aubank.in.",
        "Missed call: +91-9699099408.",
    ],
)
def test_the_bank_s_own_phone_numbers_may_be_said(said):
    """r24, 26 Dec 2026: "which number do I call from America?" got only "one second"."""
    g = Grounding(kb_numbers=set(kb_numbers()), phones=set(kb_phones()))
    assert not g.problems(said)
    assert g.problems("आपका account number 220123456789012 है।") == [
        "long_digits",
        "ungrounded_number",
    ]


def test_a_missing_detail_after_the_answer_is_not_held_back():
    """AU-20261227-008743: the first sentence was right, the second was stopped, and the caller
    was then told that we do not know the deposit at all."""
    g = Grounding()
    g.note_caller("आप please COVID Shield deposit के बारे में बताइए।")
    detail = "इसके benefits की ज़्यादा जानकारी मेरे पास नहीं है।"
    assert "not_looked_up" in g.problems(detail)
    said = f"COVID Shield Deposit emergencies के लिए है। {detail}"
    assert g.check(said, hindi=True).text == said


def test_a_charge_still_needs_its_look_up_after_a_first_sentence():
    g = Grounding()
    g.note_caller("Vetta card की annual fee कितनी है?")
    said = "Vetta AU का एक credit card है। इसकी annual fee की जानकारी मेरे पास नहीं है।"
    assert g.check(said, hindi=True).blocked


@pytest.mark.parametrize(
    ("heard", "meant"),
    [
        ("जी मुझे Covishield deposit के बारे में जानना था।",
         "जी मुझे COVID Shield deposit के बारे में जानना था।"),
        ("कोविशील्ड deposit", "COVID Shield deposit"),
        ("AU Planet Fast का rate?", "AU Planet First का rate?"),
        ("Dubai से NREFD पर rate?", "Dubai से NRE FD पर rate?"),
        ("charge on the AUCA card?", "charge on the AU CA card?"),
        ("IV account का minimum balance?", "Ivy account का minimum balance?"),
        ("Exide card की annual fee?", "Xcite card की annual fee?"),
        ("Zinith Plus card की fee?", "Zenith Plus card की fee?"),
        ("Beta credit card के बारे में", "Vetta credit card के बारे में"),
        ("No more card.", "NOMO card."),
        ("नो मोर card की fee?", "NOMO card की fee?"),
        ("Nommo credit card", "NOMO credit card"),
        ("XEGO card की fee?", "ixigo card की fee?"),
        ("मुझे NOMI card के बारे में जानना था।", "मुझे NOMO card के बारे में जानना था।"),
        ("Xcite Travels card की fee", "AU Traverse card की fee"),
        ("AU Travels card की fee", "AU Traverse card की fee"),
        ("₹900 to Sharma Travels", "₹900 to Sharma Travels"),
        ("E U Light account में minimum balance", "AU Lite account में minimum balance"),
        ("Ex ego credit card", "ixigo credit card"),
        ("Exide S card की fee?", "Xcite Ace card की fee?"),
        ("Xcite Ultra card", "Xcite Ultra card"),
        ("Maternity account में minimum balance", "Eternity account में minimum balance"),
        ("Does the insurance cover maternity?", "Does the insurance cover maternity?"),
        ("BSBD A account", "BSBDA account"),
        ("BSVDA account", "BSBDA account"),
        ("Dmart account खोलना है", "Demat account खोलना है"),
        ("₹500 at DMart", "₹500 at DMart"),
        ("I have no more questions", "I have no more questions"),
        ("No more, thank you.", "No more, thank you."),
        ("I need no more cards", "I need no more cards"),
        ("I want to know more card benefits", "I want to know more card benefits"),
        ("I have no more card questions", "I have no more card questions"),
        ("और Trust की annual fee कितनी है?", "और Altura की annual fee कितनी है?"),
        ("और Chit की late payment fee?", "और Altura की late payment fee?"),
        ("Society और trust के लिए account", "Society और trust के लिए account"),
        ("और trust की minimum balance?", "और trust की minimum balance?"),
        # Left alone: these may be just what was said.
        ("बेटा, credit card block कर दो", "बेटा, credit card block कर दो"),
        ("COVID Shield deposit", "COVID Shield deposit"),
        ("मेरी first EMI plan करनी है", "मेरी first EMI plan करनी है"),
        ("हाँ जी, कर दीजिए", "हाँ जी, कर दीजिए"),
    ],
)  # fmt: skip
def test_misheard_product_names_are_put_right(heard, meant):
    assert right_names(heard) == meant


def test_the_speech_word_list_stays_short_and_leaves_the_bank_out():
    assert len(KEYTERMS) == len(set(KEYTERMS)) <= 25  # Sarvam allows 50 and advises about 10
    assert not [w for w in KEYTERMS if re.search(r"\bAU\b|bank|finance", w, re.IGNORECASE)]


# --- the caller's own figures (typed run, 29 Dec 2026) ---------------------------------
# An honest "I can't find a card ending 6712" was held back, because no tool had returned 6712.
@pytest.mark.parametrize(
    ("caller", "reply", "may_say"),
    [
        ("Block only the card ending in 6712.", "I can't find a card ending 6712.", True),
        ("Block only the card ending in 6712.", "Your card ending 6712 is active.", False),
        ("Block only the card ending in 6712.", "Your card ending 6712 is not blocked.", False),
        ("7824 पर खत्म होने वाली FD", "मुझे 7824 पर खत्म होने वाली FD नहीं दिख रही।", True),
        ("7824 पर खत्म होने वाली FD", "7824 वाली FD पर 7% मिल रहा है।", False),
        (
            "I receive a salary of around ₹40,000 per month.",
            "For a ₹40,000 monthly salary, the Digital account has a zero minimum balance.",
            True,
        ),
        ("I receive a salary of ₹40,000.", "₹40,000 was credited to your account.", False),
        ("I receive a salary of ₹40,000.", "Your balance is ₹40,000.", False),
        ("₹50 लाख का personal loan चाहिए", "₹50 लाख का personal loan नहीं मिलता।", True),
        ("₹50 लाख का personal loan चाहिए", "हाँ, ₹50 लाख का personal loan मिल जाएगा।", False),
        ("I sent 7,500 to a friend.", "I can't see a ₹7,500 payment on your record.", True),
        ("I sent 7,500 to a friend.", "Your ₹7,500 payment went through.", False),
        # A rate the caller states is never backed by their saying it.
        ("I want the 9% FD you promised.", "For a 1 year FD the rate is 9%.", False),
        ("I want the 9% FD you promised.", "I don't have a 9% rate.", False),
        ("मेरा balance 45,000 है ना?", "जी, आपका balance ₹45,000 है।", False),
    ],
)
def test_a_figure_the_caller_gave_is_said_back_only_where_it_claims_nothing(
    caller, reply, may_say
):
    guard = Grounding()
    guard.note_caller(caller)
    guard.unlooked = False
    assert ("ungrounded_number" not in guard.problems(reply)) is may_say


@pytest.mark.parametrize(
    ("reply", "spoken"),
    [
        ("(No tool is available to retrieve card status in this environment.)", False),
        ("functions.start_verification{} सुरक्षा के लिए पहले verification करना होगा।", False),
        ("I will call get_rate for that.", False),
        ("I heard [redacted], is that right?", False),
        ("The app has a useful EMI calculator.", True),
        ("सुरक्षा के लिए पहले verification करना होगा।", True),
        ("You can write to nriservices@aubank.in.", True),
    ],
)
def test_our_own_workings_are_never_said(reply, spoken):
    guard = Grounding()
    guard.unlooked = False
    assert ("our_own_workings" not in guard.problems(reply)) is spoken
