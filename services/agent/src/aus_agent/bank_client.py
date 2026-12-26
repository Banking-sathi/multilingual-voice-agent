"""HTTP client for the bank service. The agent's only route to bank data."""

import contextlib
from typing import Any

import httpx

from aus_shared.api import (
    AgentEventRequest,
    DialResultRequest,
    KeypadRequest,
    KeypadResponse,
    SessionEndRequest,
    SessionStartRequest,
    SessionStartResponse,
    ToolCallRequest,
    TransferLineRequest,
    TransferLineResponse,
    TransferTarget,
    TurnEvidence,
    TurnRequest,
    WebClaimRequest,
)
from aus_shared.envelope import ReasonCode, ResultStatus, ToolResult
from aus_shared.events import CallChannel, Disposition
from aus_shared.tools import ToolName


class BankClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        timeout: float = 3.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """`transport` lets tests and the text chat run the bank app in-process."""
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def event(self, call_id: str, type: str, summary: dict[str, Any]) -> None:
        """Best effort: a failed audit post must never break the call."""
        body = AgentEventRequest(call_id=call_id, type=type, summary=summary)
        with contextlib.suppress(httpx.HTTPError):
            await self._http.post("/session/event", json=body.model_dump(mode="json"))

    async def claim_web_call(self, call_id: str, token: str) -> bool:
        """A demo page ticket: valid once. False if unknown, used or expired."""
        body = WebClaimRequest(call_id=call_id, token=token)
        try:
            r = await self._http.post("/session/web-claim", json=body.model_dump())
        except httpx.HTTPError:
            return False
        return r.status_code == 204

    async def start_session(
        self, call_id: str, caller_number: str | None, channel: CallChannel
    ) -> SessionStartResponse:
        body = SessionStartRequest(call_id=call_id, caller_number=caller_number, channel=channel)
        payload = body.model_dump(mode="json")
        try:
            r = await self._http.post("/session/start", json=payload)
            r.raise_for_status()
        except httpx.HTTPError:  # one more try: starting the same call twice is safe
            r = await self._http.post("/session/start", json=payload)
            r.raise_for_status()
        return SessionStartResponse.model_validate(r.json())

    async def end_session(
        self,
        call_id: str,
        disposition: Disposition,
        *,
        first_response_ms: int | None = None,
        latency: dict[str, float] | None = None,
        languages: list[str] | None = None,
        cost_parts: dict[str, float] | None = None,
    ) -> None:
        body = SessionEndRequest(
            call_id=call_id,
            disposition=disposition,
            first_response_ms=first_response_ms,
            latency=latency or {},
            languages=languages or [],
            cost_inr=round(sum(cost_parts.values()), 2) if cost_parts else None,
            cost_parts=cost_parts or {},
        )
        r = await self._http.post("/session/end", json=body.model_dump(mode="json"))
        r.raise_for_status()

    async def turn(
        self,
        call_id: str,
        speaker: str,
        text: str,
        language: str | None = None,
        stage_ms: dict[str, float] | None = None,
    ) -> None:
        """A transcript line for the console. Best effort: never breaks the call."""
        body = TurnRequest(call_id=call_id, speaker=speaker, text=text[:2000],
                           language=language, stage_ms=stage_ms or {})  # fmt: skip
        with contextlib.suppress(httpx.HTTPError):
            await self._http.post("/session/turn", json=body.model_dump(mode="json"))

    async def keypad(
        self, call_id: str, digits: str, language: str | None = None
    ) -> KeypadResponse:
        body = KeypadRequest(call_id=call_id, digits=digits, language=language)
        r = await self._http.post("/session/keypad", json=body.model_dump())
        r.raise_for_status()
        return KeypadResponse.model_validate(r.json())

    async def call_tool(
        self, call_id: str, name: ToolName, args: dict[str, Any], evidence: TurnEvidence
    ) -> ToolResult:
        """Any transport failure becomes `unavailable`: the agent must never guess a result."""
        result = await self._call_tool(call_id, name, args, evidence)
        if name is ToolName.CONFIRM_CARD_ACTION and result.data.get("no_answer"):
            # The bank may have changed the card and only its answer was lost. Asking again is
            # safe: an action that ran returns its stored result, and one that did not runs on
            # the same yes. "Nothing was changed" is then true when the caller hears it.
            result = await self._call_tool(call_id, name, args, evidence)
        if result.data.pop("no_answer", False) and name is ToolName.CONFIRM_CARD_ACTION:
            result.data["note"] = (
                "The bank did not answer, so it is not known whether the change was made. Do not "
                "say it was done, and do not say nothing changed. Say you could not confirm it "
                "and offer the cards team."
            )
        return result

    async def _call_tool(
        self, call_id: str, name: ToolName, args: dict[str, Any], evidence: TurnEvidence
    ) -> ToolResult:
        body = ToolCallRequest(call_id=call_id, args=args, evidence=evidence)
        lost = {"no_answer": True}
        try:
            r = await self._http.post(f"/tools/{name}", json=body.model_dump(mode="json"))
            r.raise_for_status()
            return ToolResult.model_validate(r.json())
        except httpx.TimeoutException:
            return ToolResult.refused(ResultStatus.UNAVAILABLE, ReasonCode.BANK_TIMEOUT, data=lost)
        except httpx.HTTPError:
            return ToolResult.refused(ResultStatus.UNAVAILABLE, ReasonCode.BANK_ERROR, data=lost)

    # --- moving the phone line to a person (telephony code only, never the LLM) -----------
    async def transfer_line(self, call_id: str, language: str | None) -> TransferLineResponse:
        """A failure here is a failed transfer: the caller hears the bank's fallback, if any."""
        body = TransferLineRequest(call_id=call_id, language=language)
        try:
            r = await self._http.post("/session/transfer", json=body.model_dump(), timeout=8.0)
            r.raise_for_status()
            return TransferLineResponse.model_validate(r.json())
        except httpx.HTTPError:
            return TransferLineResponse(moved=False)

    async def transfer_target(self, handoff_id: str, call_id: str) -> TransferTarget | None:
        try:
            r = await self._http.get(
                "/session/transfer-target", params={"handoff_id": handoff_id, "call_id": call_id}
            )
            r.raise_for_status()
            return TransferTarget.model_validate(r.json())
        except httpx.HTTPError:
            return None

    async def transfer_result(self, call_id: str, handoff_id: str, dial_status: str) -> None:
        body = DialResultRequest(call_id=call_id, handoff_id=handoff_id, dial_status=dial_status)
        with contextlib.suppress(httpx.HTTPError):
            await self._http.post("/session/transfer-result", json=body.model_dump())
