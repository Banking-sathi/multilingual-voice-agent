"""Per-call state shared by pipeline processors, the text agent and tool handlers.

Code writes what actually happened on the line (the caller's words, whether the read-back was
delivered in full, a keypad press). Tool calls read it to build TurnEvidence for the bank.
The LLM can neither read nor write this object.
"""

from dataclasses import dataclass, field

from aus_agent.attempts import Attempts
from aus_agent.promises import promises_verification
from aus_shared.api import TurnEvidence
from aus_shared.envelope import ToolResult
from aus_shared.tools import ToolStage


@dataclass
class TurnState:
    call_id: str
    stage: ToolStage = ToolStage.PUBLIC
    auth_level: int = 0
    last_user_transcript: str | None = None
    detected_language: str | None = None
    readback_text: str | None = None  # the server's read-back for the pending action
    readback_completed: bool = False  # set only when that exact text was delivered
    readback_phase: str | None = None  # voice: "queued" -> "speaking" -> None when heard in full
    card_request: str | None = None  # the caller's words that asked for the card action(s)
    answer_words: str | None = None  # the caller's words that answered the last read-back
    pending_id: str | None = None  # from prepare; attached to confirm by code, not the LLM
    last_keypad_digit: str | None = None
    awaiting_keypad: bool = False  # a verification entry or a one-time code: strict redaction
    keypad_length: int = 0  # digits that complete the entry: 8 for a birth date, 6 for a code
    last_words_at: float = 0.0  # voice: monotonic time of the caller's last transcript
    caller_speaking: bool = False  # voice: sound from the caller right now (our own VAD)
    last_sound_at: float = 0.0  # voice: when it last started or stopped
    # voice: 'queued' with the goodbye, 'asked' while one 1-5 key is awaited, 'given' after
    rating_phase: str | None = None
    agent_speaking: bool = False  # voice: our audio is playing on the line right now
    humming: bool = False  # voice: and it is only a "hmm" (voice/thinking.py)
    agent_sound_at: float = 0.0  # voice: when it last started or stopped
    repeat_asked: bool = False  # our last reply asked the caller to say it again
    attempts: Attempts = field(default_factory=Attempts)  # the same question, asked again
    transfer_requested: bool = False
    ended: bool = False
    closing_phase: str | None = None  # voice: "queued" -> "speaking" while the goodbye plays
    said_bye: bool = False  # voice: the caller said goodbye after ours: don't wait for a rating
    closings: int = 0  # voice: goodbyes begun; a hang-up timer belongs to one of them
    transfer_phase: str | None = None  # phone: "queued" -> "speaking" -> "moving" to a person

    def note_card_request(self) -> None:
        """Before an action is prepared. The next of several is prepared right after the answer
        to the one before; that answer is not a new request."""
        said = self.last_user_transcript
        if said and said != self.answer_words:
            self.card_request = said

    def request_reminder(self, result: ToolResult) -> ToolResult:
        """An action was done or declined: the caller's own request goes with the result, so a
        second action in it is not forgotten (about one time in three in evals, 25 Dec 2026)."""
        self.answer_words = self.last_user_transcript
        if result.data.get("named_another"):  # "yes, credit card": that answer is the request
            self.card_request = self.last_user_transcript
        if "next" not in result.data or not self.card_request:
            return result
        data = result.data | {"the_caller_asked": self.card_request}
        return result.model_copy(update={"data": data})

    def verification_due(self, reply: str) -> bool:
        """The agent has said it is verifying the caller, but nothing was started."""
        idle = not (self.awaiting_keypad or self.transfer_requested or self.ended)
        return idle and self.stage is ToolStage.PUBLIC and promises_verification(reply)

    def take_repeat_asked(self) -> bool:
        asked, self.repeat_asked = self.repeat_asked, False
        return asked

    def begin_closing(self, rating: bool = False) -> None:
        self.ended, self.closing_phase = True, "queued"
        self.rating_phase = "queued" if rating else None
        self.said_bye = False
        self.closings += 1

    def reopen(self) -> None:
        """The caller has more to say: the goodbye did not count."""
        self.ended, self.closing_phase, self.rating_phase = False, None, None

    def still_closing(self, closing: int) -> bool:
        return self.ended and self.closings == closing

    def track_keypad(self, tool: str, data: dict, reason: str | None) -> None:
        """After a tool: is a keypad entry awaited now?"""
        if data.get("expect_keypad"):
            self.awaiting_keypad = True
            self.keypad_length = 6 if tool == "request_step_up" else 8
        if data.get("verified") or data.get("step_up") or reason == "VERIFICATION_LOCKED":
            self.keypad_settled()

    def keypad_settled(self) -> None:
        """The entry was accepted, or cannot be tried again. While one is awaited, every number
        and date the caller says is hidden; this used to stay on for the rest of the call, so
        "account ending 0018" reached the LLM as "[redacted]" (found 24 Dec 2026)."""
        self.awaiting_keypad, self.keypad_length = False, 0

    def evidence(self) -> TurnEvidence:
        return TurnEvidence(
            last_user_transcript=self.last_user_transcript,
            readback_completed=self.readback_completed,
            keypad_digit=self.last_keypad_digit,
            detected_language=self.detected_language,
        )
