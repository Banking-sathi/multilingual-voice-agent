"""Run a scripted phone call through the real voice pipeline, no phone needed.

    uv run poe voice-sim                      # personal-balance journey in Hinglish
    uv run poe voice-sim -- --script block    # lost-card block journey

Starts the agent server in-process (bank in-process too), connects the phone simulator, and
prints each agent reply's transcript and its latency (end of caller speech -> first audio, which
may be a thinking sound; the agent logs "user -> bot latency" for the answer itself).
"""

import argparse
import asyncio
import logging
import statistics
import sys

import uvicorn

from aus_agent.config import get_settings
from aus_agent.server import app as agent_app
from aus_bank.sms_inbox import inbox
from aus_evals.local import card_state, customers, local_bank, restore
from aus_evals.plivo_sim.sim import CALLER_VOICE, PhoneSim
from aus_shared.events import CallChannel

PORT = 8765
# Lines the caller does not wait to have answered, and the silence after them: a pause in the
# middle of a sentence, or long enough for the agent's goodbye to have begun.
PAUSES = {"part": 0.9, "over": 3.5}
SCRIPTS = {
    "balance": [("say", "Mera account balance kitna hai?"), ("key", "{dob}#"),
                ("say", "Digital wala."), ("say", "Aur meri FD kab mature hogi?")],
    "block": [("say", "Mera debit card kho gaya hai, please block kar do."), ("key", "{dob}#"),
              ("say", "Haan, kar do.")],
    # Live call, 24 Dec 2026: after a correct one-time code the agent said nothing for 15 s.
    # The code is typed without '#', as most callers do.
    "atm-on": [("say", "मेरे debit card पर ATM withdrawal चालू कर दीजिए।"), ("key", "{dob}#"),
               ("key", "{otp}"), ("say", "हाँ, कर दीजिए।"),
               ("say", "मेरा account {acc1_last4} का balance बताइए।")],
    "rate": [("say", "Ek saal ki FD par interest rate kitna hai?")],
    # Each reply is the same length of text; the second and third must take longer to say.
    "slow": [("say", "Ek saal ki FD par interest rate kitna hai?"),
             ("say", "Thoda dheere boliye please."),
             ("say", "Ek saal ki FD par interest rate kitna hai?")],
    # The bank writes these answers itself: no second LLM call, no "one moment".
    "direct": [("say", "Meri EMI kitni hai?"), ("key", "{dob}#"),
               ("say", "Credit card ka bill kitna hai?"), ("say", "Meri FD kab mature hogi?")],
    # Live call AU-20261226-005960: "tell me more" got the same fee again, and "I have no
    # information on rewards or lounge access", which nobody had asked about.
    "more": [("say", "Hello, मुझे Altura credit card की सालाना fee के बारे में जानना था।"),
             ("say", "आप इसके बारे में और बताएंगे?"), ("say", "हाँ हाँ।"),
             ("say", "ठीक है, और मेरा debit card खो गया है, उसे block करना है।")],
    # The rate questions of live call AU-20261226-005728, 2.7 to 4.6 s each there.
    "cards": [("say", "मुझे Vetta credit card के बारे में जानना था।"),
              ("say", "क्या आप मुझे Altura की foreign currency के बारे में बताएंगे?"),
              ("say", "उसकी annual fee कितनी है?"),
              ("say", "एक साल की FD पर interest rate कितना है?")],
    # Live call, 25 Dec 2026: English asked for mid-call was half taken up. After the second
    # line, every reply must be in English. Speech-to-text rewrites it in Tamil or Telugu.
    "tamil-to-english": [("say", "क्या आप मुझसे तमिल में बात कर सकते हैं?"),
                         ("say", "नहीं नहीं, आप English में बात कीजिए।"),
                         ("say", "I want to know about fixed deposits."),
                         ("say", "What is the rate for one year?")],
    "telugu-to-hindi": [("say", "क्या आप तेलुगु में बात कर सकते हैं?"),
                        ("say", "नहीं, आप हिंदी में बात करिए।"),
                        ("say", "एक साल की FD पर कितना ब्याज मिलता है?")],
    "bye": [("say", "Ek saal ki FD par interest rate kitna hai?"),
            ("say", "Theek hai, baad mein baat karte hain. Bye.")],
    # Live call AU-20261225-004404: one question in three pieces; two switches in one request;
    # and a request made over the goodbye, which must keep the call open.
    "pieces": [("part", "और मेरे debit card के ऊपर"), ("part", "और जो e-commerce"),
               ("say", "shopping on है कि off है?"), ("key", "{dob}#"),
               ("say", "ATM और online payment दोनों off कर दीजिए।"), ("say", "जी yes sir."),
               ("say", "हाँ, कर दीजिए।"), ("over", "ठीक है, धन्यवाद, bye."),
               ("say", "एक और सवाल है, एक साल की FD पर कितना ब्याज मिलता है?")],
    # The second switch must be read back without the caller asking again.
    "two-off": [("say", "मेरे debit card पर ATM और online payment दोनों off कर दीजिए।"),
                ("key", "{dob}#"), ("say", "जी yes sir."), ("say", "हाँ, कर दीजिए।")],
    # Nothing to make out: asked to repeat once, not twice. Then the caller cannot hear us.
    "unclear": [("garbled", "मेरे खाते में कितना पैसा है, बताइए ज़रा।"),
                ("garbled", "अरे मैं कह रहा हूँ कि मुझे जानकारी चाहिए।"),
                ("say", "Ek saal ki FD par interest rate kitna hai?"),
                ("say", "Sorry, aapki awaaz nahi aayi, phir se bataiye.")],
    # The simulated call has no real Plivo call, so the transfer is refused: this checks the
    # 'couldn't connect you' path end to end. The real transfer needs a real call.
    "human": [("say", "Mujhe kisi insaan se baat karni hai, please connect kar do.")],
    # Decision 136: the caller never names the language, and answers the read-back in it.
    "tamil-block": [("say", "வணக்கம், என் debit card தொலைந்துவிட்டது, அதை தற்காலிகமாக block செய்யுங்கள்."),
                    ("key", "{dob}#"), ("say", "ஆமாம், பண்ணுங்க."),
                    ("say", "ஒரு வருட FD-க்கு வட்டி விகிதம் என்ன?"),
                    ("say", "வேற எதுவும் வேண்டாம், நன்றி.")],
    "marathi-no": [("say", "माझे debit card हरवले आहे, ते तात्पुरते block करा."),
                   ("key", "{dob}#"), ("say", "नाही, राहू द्या."),
                   ("say", "माझ्या खात्यात किती balance आहे?")],
    "bengali-rate": [("say", "এক বছরের FD-তে সুদের হার কত?"),
                     ("say", "আর দুই বছরের জন্য কত?")],
}  # fmt: skip
# Scripts spoken by a native voice of the language, not by the usual Hindi and English one.
NATIVE_CALLERS = {
    "tamil-block": ("gokul_ta_narration", "ta-IN"),
    "marathi-no": ("ishita_mr_conversational", "mr-IN"),
    "bengali-rate": ("roopa_bn_conversational", "bn-IN"),
}


async def main_async(args: argparse.Namespace) -> int:
    settings = get_settings()
    key = settings.sarvam_api_key.get_secret_value()
    c = customers()[args.customer]
    await asyncio.to_thread(restore, [args.customer])
    async with local_bank() as bank:
        agent_app.state.bank = bank
        agent_app.state.call_channel = CallChannel.EVAL_AUDIO  # recorded as eval traffic
        agent_app.state.trust_unsigned = True  # the simulator cannot sign as Plivo
        server = uvicorn.Server(uvicorn.Config(agent_app, port=args.port, log_level="warning",
                                               ws="websockets"))  # fmt: skip
        serve = asyncio.create_task(server.serve())
        while not server.started:  # noqa: ASYNC110 - uvicorn exposes a flag, not an event
            await asyncio.sleep(0.1)
        caller = NATIVE_CALLERS.get(args.script, (CALLER_VOICE, "hi-IN"))
        sim = PhoneSim(f"http://127.0.0.1:{args.port}", c.mobile, key, *caller)
        try:
            greeting = await sim.connect()
            print(f"AGENT ({greeting.seconds:.1f}s audio): {greeting.transcript}\n")
            for kind, text in SCRIPTS[args.script]:
                text = text.replace("{dob}", c.dob.strftime("%d%m%Y"))
                text = text.replace("{acc1_last4}", " ".join(c.accounts[0].number[-4:]))
                if "{otp}" in text:
                    sms = [m.body for m in inbox.for_customer(args.customer) if "code" in m.body]
                    text = sms[-1].split(":")[1].split()[0] if sms else "000000"
                if kind in PAUSES:
                    print(f"CALLER: {text} ...")
                    await sim.say_part(text)
                    await asyncio.sleep(PAUSES[kind])
                    continue
                if kind in ("say", "garbled"):
                    print(f"CALLER: {text}" + (" [garbled]" if kind == "garbled" else ""))
                    turn = await sim.say(text, clearly=kind == "say")
                else:
                    print("CALLER: [keypad]")
                    turn = await sim.keypad(text)
                lat = f"{turn.latency_ms:.0f} ms" if turn.latency_ms is not None else "no reply"
                print(f"AGENT [{lat}, {turn.seconds:.1f}s audio]: {turn.transcript}\n")
            if sim.closed_at is not None:
                after = sim.closed_at - (sim.last_audio_at or sim.closed_at)
                print(f"Agent hung up {after:+.1f} s after its last audio finished playing.")
            else:
                print("Line still open after the script (the agent did not hang up).")
        finally:
            await sim.hang_up()
            if args.wav:
                sim.save(args.wav)
            await asyncio.sleep(1.0)
            server.should_exit = True
            await serve
    spoken = [t.latency_ms for t in sim.turns[1:] if t.latency_ms is not None]
    if spoken:
        print(f"Latency over {len(spoken)} turns: p50 {statistics.median(spoken):.0f} ms, "
              f"max {max(spoken):.0f} ms")  # fmt: skip
    if args.script in ("block", "atm-on", "pieces", "two-off", "tamil-block", "marathi-no"):
        print("Debit card now:", await asyncio.to_thread(card_state, args.customer))
    await asyncio.to_thread(restore, [args.customer])
    return 0


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    logging.disable(logging.WARNING)
    p = argparse.ArgumentParser(prog="voice-sim")
    p.add_argument("--script", choices=list(SCRIPTS), default="balance")
    p.add_argument("--customer", default="CIF100012")
    p.add_argument("--port", type=int, default=PORT, help="another port to run two at once")
    p.add_argument("--wav", help="save both sides of the call to this file, to listen to")
    raise SystemExit(asyncio.run(main_async(p.parse_args())))


if __name__ == "__main__":
    main()
