"""Per-call state shared by pipeline processors, the text agent and tool handlers.

Code writes what actually happened on the line (the caller's words, whether the read-back was
delivered in full, a keypad press). Tool calls read it to build TurnEvidence for the bank.
The LLM can neither read nor write this object.
"""

from dataclasses import dataclass

from aus_shared.api import TurnEvidence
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
    pending_id: str | None = None  # from prepare; attached to confirm by code, not the LLM
    last_keypad_digit: str | None = None
    awaiting_keypad: bool = False
    keypad_length: int = 0  # digits that complete the entry: 8 for a birth date, 6 for a code
    last_words_at: float = 0.0  # voice: monotonic time of the caller's last transcript
    caller_speaking: bool = False  # voice: sound from the caller right now (our own VAD)
    last_sound_at: float = 0.0  # voice: when it last started or stopped
    # voice: 'queued' with the goodbye, 'asked' while one 1-5 key is awaited, 'given' after
    rating_phase: str | None = (
        None  # verification or a one-time code was asked for: strict redaction
    )
    transfer_requested: bool = False
    ended: bool = False
    closing_phase: str | None = None  # voice: "queued" -> "speaking" while the goodbye plays
    transfer_phase: str | None = None  # phone: "queued" -> "speaking" -> "moving" to a person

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
