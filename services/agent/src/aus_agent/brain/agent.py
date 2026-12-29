"""The agent's turn loop, without audio. Used by the text chat and the text-mode evals.

Per caller turn:
  redact -> language tracker -> LLM (tool calls go through the bank) -> enforce server sentences
  -> pre-speech checks -> reply

Server-written sentences (`say`) are enforced in code: if the LLM paraphrases or omits one,
the exact sentence is spoken instead. A read-back counts as completed only when its exact text
was delivered, which is what the bank checks before it accepts a confirmation.
"""

import json
from dataclasses import dataclass, field
from typing import Any

from aus_agent.bank_client import BankClient
from aus_agent.brain.llm import ChatLLM
from aus_agent.brain.prompt import call_note, content_guard, system_prompt
from aus_agent.clarity import ASKED_ALREADY_NOTE, asks_to_repeat
from aus_agent.heard_names import right_names
from aus_agent.hints import hints
from aus_agent.language import (
    LanguageTracker,
    ReplyLanguage,
    from_preference,
    heard_language,
    is_preview,
    written_language,
)
from aus_agent.pace import NOTES, pace_request
from aus_agent.promises import PROMISE_NOTE, promises_a_look
from aus_agent.safety.grounding import FALLBACK_EN, normalise, split_sentences
from aus_agent.safety.redaction import redact
from aus_agent.tools import specs_for_stage, to_json_schema
from aus_agent.translate import Translator
from aus_agent.turn_state import TurnState
from aus_shared.envelope import ResultStatus, ToolResult
from aus_shared.events import CallChannel, Disposition
from aus_shared.formatting import today_in_india
from aus_shared.tools import ToolName, ToolStage

MAX_TOOL_ROUNDS = 6

# The Hinglish greeting opens every call. Its middle line invites the preview languages
# (decision 85). A caller whose record names a preview language hears it in that language.
# The bank's own sample calls open with a welcome and tell the caller that the call is recorded
# (organiser pack, decision 94). We keep a transcript and an audit trail, not audio, so the
# line says a record is kept. It took 14 seconds and callers spoke over it, so it is shorter since
# 27 Dec 2026 (decision 163). It must still say: demo line, AI, a record is kept.
GREETING = {
    ReplyLanguage.HINGLISH: "नमस्ते, AU Small Finance Bank की demo line पर स्वागत है। मैं "
    "AU Saathi हूँ, AI assistant। Quality और training के लिए इस call का record रखा जाता है। आप "
    "Tamil या Marathi जैसी भाषा में भी बोल सकते हैं। बताइए, कैसे मदद करूँ?",
    ReplyLanguage.ENGLISH: "Hello, welcome to AU Small Finance Bank's demo line. I'm AU Saathi, "
    "the bank's AI assistant. A record of this call is kept. How may I help you?",
}
REPAIR_NOTE = (
    "Your draft reply was not spoken because a safety check failed ({}). Answer again. State "
    "only figures that appear in a tool result or the approved content; for a rate or fee call "
    "get_rate, otherwise say you will check or offer our team. Never say an action is done "
    "unless confirm_card_action returned ok. Reply in the language of the latest language note, "
    "in its script."
)
UNBACKED_NOTE = (
    " These figures in your draft had no source: {}. If the caller said one of them, do not "
    'repeat it: say "that amount" or "that transaction". Never add up or work out an '
    "amount yourself; say only totals a tool returned."
)


LOOK_FIRST_NOTE = (
    "Your draft reply was not spoken: it said we do not have this, and you had looked nothing up. "
    "If the approved content describes it, answer from there. Otherwise call get_rate now with the "
    "caller's own words, or the account tool if it is about their own account. If that finds "
    "nothing, say in one sentence that you do not have it."
)


WE_HAVE_THIS_NOTE = (
    "Your draft reply was not spoken: it said we do not have this, but this part of the approved "
    "content fits the caller's words. If it answers them, answer from it now, in one or two "
    "sentences, without an apology. Only if it does not, say in one sentence that we do not have "
    "it.\n{}"
)


def repair_note(blocked: list, guard) -> str:
    """What the LLM is told after a blocked draft: the reasons, and the figures to leave out."""
    reasons = sorted({r for _, rs in blocked for r in rs})
    if "not_looked_up" in reasons:
        guard.unlooked = False  # held back once: said again, it is the answer
        return LOOK_FIRST_NOTE
    if "we_have_this" in reasons:
        section, guard.known = guard.known, ""  # once: said again, it is the answer
        return WE_HAVE_THIS_NOTE.format(section)
    note = REPAIR_NOTE.format(", ".join(reasons))
    unbacked = sorted({f for sentence, _ in blocked for f in guard.unbacked(sentence)})
    return note + UNBACKED_NOTE.format(", ".join(unbacked)) if unbacked else note


VERIFIED_NOTE = (
    "The caller is now verified. Personal-information and card-action tools are available. "
    "Continue with what the caller asked for."
)


STEP_UP_NOTE = (
    "The one-time code was accepted. Continue at once with what the caller asked for: call "
    "prepare_card_action again with the same card and action, so the system reads it back."
)
STRAY_KEYS_NOTE = (
    "The caller pressed keys when no keypad entry was expected. Say in one short sentence that "
    "nothing needs typing now, and repeat your last question or offer help."
)
KEYPAD_OVER = ("VERIFICATION_LOCKED", "PENDING_EXPIRED")  # this entry cannot be tried again


def is_readback(tool: ToolName, result: ToolResult) -> bool:
    """A read-back is played exactly as the bank wrote it, in every language (decision 135).
    "Already done" is also `ok`, but it has no sentence and nothing to agree to: the LLM answers
    it."""
    ok = tool is ToolName.PREPARE_CARD_ACTION and result.status is ResultStatus.OK
    return ok and bool(result.say)


# Data tools whose `say` is the whole answer, written by the bank for a simple question.
ANSWERED_BY_BANK = frozenset(
    {
        ToolName.GET_ACCOUNT_BALANCE,
        ToolName.GET_LOAN_DETAILS,
        ToolName.GET_CREDIT_CARD,
        ToolName.GET_FIXED_DEPOSIT,
        ToolName.GET_RATE,
        ToolName.SEARCH_KNOWLEDGE,  # hands a question about one card to get_rate
    }
)


# A second card action asked for while the first is still being read back.
ONE_AT_A_TIME = {
    "status": "denied",
    "reason": "ONE_AT_A_TIME",
    "next": "The first card action is being read back. Once the caller has answered it, call "
    "prepare_card_action for this one.",
}


def bank_answer(
    tool: ToolName, result: ToolResult, alone: bool, lang: ReplyLanguage
) -> tuple[ToolResult, bool]:
    """Is the bank's sentence spoken as the whole reply, with no second LLM call? Only when it
    was the one lookup of the turn and the caller speaks a core language (a preview language
    would need it translated first). Otherwise the sentence is dropped and the LLM answers."""
    if tool not in ANSWERED_BY_BANK or not result.say:
        return result, False
    if alone and not is_preview(lang):
        return result, True
    return result.model_copy(update={"say": None}), False


def tools_for(stage: ToolStage) -> list[dict[str, Any]]:
    return [{"type": "function", "function": to_json_schema(s)} for s in specs_for_stage(stage)]


def for_llm(result: ToolResult) -> str:
    """What the LLM sees: no grounding facts, no labels it does not need."""
    body = result.model_dump(mode="json", exclude_none=True, exclude={"facts", "simulated"})
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


@dataclass
class ToolEvent:
    name: str
    args: dict[str, Any]
    status: str
    reason: str | None = None
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Turn:
    caller: str | None
    keypad: bool
    reply: str
    tools: list[ToolEvent] = field(default_factory=list)
    blocked: list[tuple[str, list[str]]] = field(default_factory=list)
    llm_ms: list[float] = field(default_factory=list)
    prompt_tokens: int = 0
    cached_tokens: int = 0
    redacted: bool = False


class TextAgent:
    def __init__(
        self,
        bank: BankClient,
        llm: ChatLLM,
        call_id: str,
        caller_number: str | None,
        channel: CallChannel = CallChannel.EVAL_TEXT,
        translator: Translator | None = None,
    ) -> None:
        self.bank, self.llm, self.translator = bank, llm, translator
        self.call_id, self.caller_number, self.channel = call_id, caller_number, channel
        self.state = TurnState(call_id=call_id)
        self.lang = LanguageTracker()
        self.guard = content_guard()
        self.guard.add_facts([today_in_india().isoformat()])  # the call note gives today's date
        self.messages: list[dict[str, Any]] = []
        self.turns: list[Turn] = []
        self.interaction_id: str | None = None
        self._pending_says: list[str] = []

    # --- lifecycle -------------------------------------------------------------
    async def start(self) -> str:
        session = await self.bank.start_session(self.call_id, self.caller_number, self.channel)
        self.interaction_id = session.interaction_id
        greeting = GREETING[ReplyLanguage.HINGLISH]
        if (preferred := from_preference(session.preferred_language)) is not None:
            self.lang = LanguageTracker(preferred)
            self._use_language()
            greeting = await self.localise(GREETING[ReplyLanguage.ENGLISH])
        self.guard.add_server_sentence(greeting)
        self.messages = [
            {"role": "system", "content": system_prompt()},
            {"role": "system", "content": call_note(session.recognised)},
            {"role": "assistant", "content": greeting},
        ]
        self.turns.append(Turn(caller=None, keypad=False, reply=greeting))
        return greeting

    async def end(self, disposition: Disposition | None = None) -> None:
        if disposition is None:
            disposition = (
                Disposition.TRANSFERRED if self.state.transfer_requested else (Disposition.ANSWERED)
            )
        # The transcript goes to the console at the end, so it never slows a measured turn.
        for t in self.turns:
            if t.caller:
                await self.bank.turn(self.call_id, "caller", t.caller)
            elif t.keypad:
                await self.bank.turn(self.call_id, "caller", "(keypad entry)")
            if t.reply:
                await self.bank.turn(self.call_id, "agent", t.reply)
        await self.bank.end_session(
            self.call_id, disposition, languages=sorted(self.lang.seen or {self.lang.current.value})
        )

    # --- caller input ----------------------------------------------------------
    async def say(self, text: str) -> str:
        """One spoken caller turn (in text mode: one typed line)."""
        red = redact(text, strict=self.state.awaiting_keypad)
        red.text = right_names(red.text)
        if red.changed:
            await self.bank.event(
                self.call_id,
                "secret.redacted",
                {"count": red.secrets + red.long_numbers, "kinds": red.kinds},
            )
        self.state.last_user_transcript = red.text
        self.guard.note_caller(red.text)
        self.state.last_keypad_digit = None
        first_turn = self.state.detected_language is None
        # Typed, not heard: the script stands in for the language a caller would be heard in.
        code = written_language(red.text)
        heard = heard_language(code, 1.0, red.text, self.lang.current) if code else None
        if self.lang.observe(red.text, heard) or first_turn:
            self._use_language()
            self.messages.append({"role": "system", "content": self.lang.note})
            await self.bank.event(self.call_id, "language.set", {"language": self.lang.current})
        if pace := pace_request(red.text):
            self.messages.append({"role": "system", "content": NOTES[pace]})
        if self.state.take_repeat_asked():
            self.messages.append({"role": "system", "content": ASKED_ALREADY_NOTE})
        again = self.state.attempts.heard(red.text)
        self.guard.known = self.state.attempts.section
        both = self.state.attempts.yes_to_both(red.text)
        for note in filter(None, [*hints(red.text), again, both]):
            self.messages.append({"role": "system", "content": note})
        self.state.detected_language = self.lang.current.value
        self.messages.append({"role": "user", "content": self.lang.in_reply_script(red.text)})
        turn = Turn(caller=red.text, keypad=False, reply="", redacted=red.changed)
        turn.reply = await self._respond(turn)
        self.turns.append(turn)
        return turn.reply

    async def keypad(self, digits: str) -> str:
        """Keypad digits. Verification digits and codes go to the bank only, never the LLM."""
        turn = Turn(caller=None, keypad=True, reply="")
        if digits.strip("#") in ("1", "2") and self.state.readback_text:
            self.state.last_keypad_digit = digits.strip("#")
            self.messages.append(
                {
                    "role": "system",
                    "content": f"The caller pressed {self.state.last_keypad_digit} "
                    "on the keypad in reply to the read-back. Call confirm_card_action.",
                }
            )
            turn.reply = await self._respond(turn)
            self.turns.append(turn)
            return turn.reply

        resp = await self.bank.keypad(self.call_id, digits, self.lang.current.value)
        spoken = await self.localise(resp.say or "")
        if spoken:
            self.guard.add_server_sentence(spoken)
            self.messages.append({"role": "assistant", "content": spoken})
        if resp.auth_level is not None and resp.auth_level > self.state.auth_level:
            self._raise_level(resp.auth_level)
        if resp.accepted or resp.status in KEYPAD_OVER:
            self.state.keypad_settled()
        if resp.accepted:
            if resp.auth_level == 3:
                self.messages.append({"role": "system", "content": STEP_UP_NOTE})
            more = await self._respond(turn)
            turn.reply = f"{spoken} {more}".strip()
        else:
            self.messages.append(
                {
                    "role": "system",
                    "content": f"Keypad entry not accepted ({resp.status}). The "
                    "caller has been told. If verification is locked, offer our team.",
                }
            )
            turn.reply = spoken or await self._respond(turn)
        self.turns.append(turn)
        return turn.reply

    # --- the loop --------------------------------------------------------------
    async def _respond(self, turn: Turn) -> str:
        self._pending_says = []
        self._read_back = False
        hindi = self.lang.current is not ReplyLanguage.ENGLISH
        fallback = await self.localise(FALLBACK_EN) if is_preview(self.lang.current) else None
        reply = self.lang.reply_text(await self._llm_loop(turn))
        if self.state.verification_due(reply):
            await self._run_tool(ToolName.START_VERIFICATION, {}, turn, alone=False)
            reply = " ".join([reply, *self._pending_says])
        elif not turn.tools and promises_a_look(reply):
            self.messages += [
                {"role": "assistant", "content": reply},
                {"role": "system", "content": PROMISE_NOTE},
            ]
            kept = self.lang.reply_text(await self._llm_loop(turn))
            reply = f"{reply} {kept}".strip()
        outcome = self.guard.check(self._enforce_server_sentences(reply), hindi, fallback)
        if outcome.blocked:
            turn.blocked = outcome.blocked
            reasons = sorted({r for _, rs in outcome.blocked for r in rs})
            await self.bank.event(
                self.call_id, "guard.blocked", {"count": len(outcome.blocked), "reasons": reasons}
            )
            # One repair attempt: the draft is never shown to the caller or kept in context.
            self.messages.append(
                {"role": "system", "content": repair_note(outcome.blocked, self.guard)}
            )
            retry = self.guard.check(
                self._enforce_server_sentences(self.lang.reply_text(await self._llm_loop(turn))),
                hindi,
                fallback,
            )
            if not retry.blocked:
                outcome = retry
            else:
                turn.blocked += retry.blocked
        text = await self._in_call_language(outcome.text)
        self._mark_delivered(text)
        self.state.attempts.we_said(text)
        self.state.repeat_asked = asks_to_repeat(text)
        self.messages.append({"role": "assistant", "content": text})
        return text

    async def _in_call_language(self, text: str) -> str:
        """The LLM's own sentences in the language of the call; the bank's stay as written."""
        if not is_preview(self.lang.current):
            return text
        said = []
        for sentence in split_sentences(text):
            fit = "fits" if self.guard.from_server(sentence) else self.lang.check_reply(sentence)
            if fit == "strayed":
                sentence = await self.localise(sentence)
            elif fit == "moved":
                self._use_language()
                self.state.detected_language = self.lang.current.value
                self.messages.append({"role": "system", "content": self.lang.note})
                await self.bank.event(self.call_id, "language.set", {"language": self.lang.current})
            said.append(sentence)
        return " ".join(said)

    async def _llm_loop(self, turn: Turn) -> str:
        """LLM calls until it answers in words; tool calls in between go through the bank."""
        text = ""
        for _ in range(MAX_TOOL_ROUNDS):
            reply = await self.llm.complete(self.messages, tools_for(self.state.stage))
            turn.llm_ms.append(reply.latency_ms)
            turn.prompt_tokens += reply.prompt_tokens
            turn.cached_tokens += reply.cached_tokens
            if not reply.tool_calls:
                text = reply.text
                break
            self.messages.append(
                {
                    "role": "assistant",
                    "content": reply.text or None,
                    "tool_calls": [
                        {
                            "id": c.id,
                            "type": "function",
                            "function": {"name": c.name, "arguments": c.raw_arguments},
                        }
                        for c in reply.tool_calls
                    ],
                }
            )
            alone = len(reply.tool_calls) == 1
            self._answered = False
            for call in reply.tool_calls:
                content = await self._run_tool(call.name, call.arguments, turn, alone)
                self.messages.append({"role": "tool", "tool_call_id": call.id, "content": content})
            if self._answered:
                break  # the bank's sentence is the whole answer
        return text

    async def _run_tool(self, name: str, args: dict[str, Any], turn: Turn, alone: bool) -> str:
        try:
            tool = ToolName(name)
        except ValueError:
            return json.dumps({"status": "denied", "reason": "UNKNOWN_TOOL"})
        if tool not in {s.name for s in specs_for_stage(self.state.stage)}:
            return json.dumps({"status": "denied", "reason": "TOOL_NOT_AVAILABLE_NOW"})
        if tool is ToolName.PREPARE_CARD_ACTION:
            if self._read_back:
                return json.dumps(ONE_AT_A_TIME)
            self.state.note_card_request()
            self.state.readback_text, self.state.readback_completed = None, False
        if tool is ToolName.CONFIRM_CARD_ACTION and self.state.pending_id:
            # Code supplies the ID; the LLM never has to copy it correctly.
            args = {**args, "pending_id": self.state.pending_id}

        self.guard.note_looked_up()
        result = await self.bank.call_tool(self.call_id, tool, args, self.state.evidence())
        if tool is ToolName.CONFIRM_CARD_ACTION:
            result = self.state.request_reminder(result)
        result, self._answered = bank_answer(tool, result, alone, self.lang.current)
        if result.say and not is_readback(tool, result):  # read-backs stay as the bank wrote
            result = result.model_copy(update={"say": await self.localise(result.say)})
        turn.tools.append(
            ToolEvent(
                name,
                args,
                result.status.value,
                result.reason.value if result.reason else None,
                result.data,
            )
        )
        self.guard.add_facts(result.facts)
        self.guard.note_card(result.data)
        if tool is ToolName.GET_PAST_REQUESTS and result.status is ResultStatus.OK:
            self.guard.past_requests = True
        for passage in result.data.get("passages", []):
            self.guard.add_passage_text(passage.get("text", ""))
        if result.say:
            self.guard.add_server_sentence(result.say)
            self._pending_says.append(result.say)

        if is_readback(tool, result):
            self._read_back = True
            self.guard.successful_actions = 0  # the one before says nothing about this one
            self.state.readback_text = result.say
            self.state.pending_id = result.data.get("pending_id")
            # Consent must come after the read-back: the request itself ("block kar do") is
            # not an answer to it (security review, 22 Dec 2026).
            self.state.last_user_transcript, self.state.last_keypad_digit = None, None
        self._track_verification(tool.value, result)
        if tool is ToolName.CONFIRM_CARD_ACTION:
            self.state.last_keypad_digit = None
            if (
                result.reason
                and result.reason.value == "READBACK_INCOMPLETE"
                and (self.state.readback_text)
            ):
                self._pending_says.append(self.state.readback_text)  # read it again, in full
            if result.status is ResultStatus.OK and result.data.get("done"):
                self.guard.successful_actions += 1
            if result.status is not ResultStatus.NOT_CONFIRMED or (
                result.reason and (result.reason.value in ("CALLER_DECLINED", "PENDING_EXPIRED"))
            ):
                self.state.readback_text, self.state.readback_completed = None, False
        if result.data.get("verified") and self.state.auth_level < 2:
            self._raise_level(2)
        if result.data.get("step_up") and self.state.auth_level < 3:
            self._raise_level(3)
        if result.data.get("transfer_pending"):
            self.state.transfer_requested = True
        if tool is ToolName.END_CALL and result.status is ResultStatus.OK:
            self.state.ended = True
        return for_llm(result)

    def _track_verification(self, tool: str, result) -> None:
        reason = result.reason.value if result.reason else None
        self.state.track_keypad(tool, result.data, reason)
        if reason == "ALREADY_DONE":
            self.guard.already_done = True

    # --- preview languages ---------------------------------------------------------
    async def localise(self, text: str) -> str:
        """A server sentence in the caller's preview language (English if that fails)."""
        if not text or self.translator is None or not is_preview(self.lang.current):
            return text
        return await self.translator.to(text, self.lang.current)

    def _use_language(self) -> None:
        preview = self.lang.preview
        self.guard.use_language(preview.chars if preview else "", preview is not None)

    def _raise_level(self, level: int) -> None:
        self.state.auth_level = level
        if level >= 2 and self.state.stage is ToolStage.PUBLIC:
            self.state.stage = ToolStage.VERIFIED
            self.messages.append({"role": "system", "content": VERIFIED_NOTE})

    def _enforce_server_sentences(self, text: str) -> str:
        """Every server sentence from this turn is spoken verbatim. If the LLM left one out
        or reworded it, the server sentences replace the LLM's text."""
        if not self._pending_says:
            return text
        spoken = normalise(text)
        if all(normalise(s) in spoken for s in self._pending_says):
            return text
        return " ".join(dict.fromkeys(self._pending_says))

    def _mark_delivered(self, spoken: str) -> None:
        if self.state.readback_text and normalise(self.state.readback_text) in normalise(spoken):
            self.state.readback_completed = True
