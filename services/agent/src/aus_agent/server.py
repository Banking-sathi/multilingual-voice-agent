"""Agent service entry point: `uv run poe agent`.

Phone flow (docs/design/architecture.md, "Call lifecycle"), Plivo-style streaming (Plivo and
Vobiz speak the same protocol):
  1. The provider calls /plivo/answer with CallUUID, From, To -> we record the caller and
     return Stream XML
  2. The provider opens /plivo/ws -> we look up the caller by call ID and run the voice call
  3. The call ends: we close the bank session. For a transfer, the provider's transfer API is
     called first and the stream closed after (auto_hang_up=False).
"""

import asyncio
import contextlib
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from loguru import logger
from pipecat.frames.frames import EndFrame
from pipecat.runner.utils import parse_telephony_websocket
from pipecat.serializers.plivo import PlivoFrameSerializer
from pipecat.transports.websocket.fastapi import (
    FastAPIWebsocketParams,
    FastAPIWebsocketTransport,
)

from aus_agent.bank_client import BankClient
from aus_agent.bot import run_call
from aus_agent.call_registry import CallInfo, registry
from aus_agent.config import get_settings
from aus_agent.plivo_signature import valid_v3
from aus_agent.plivo_xml import (
    after_dial_xml,
    answer_xml,
    busy_xml,
    stream_url_for,
    transfer_xml,
)
from aus_agent.services import PHONE_SAMPLE_RATE
from aus_agent.voice.call import VoiceCall
from aus_shared.events import CallChannel


def quiet_logs(level: str) -> None:
    """Pipecat logs at DEBUG by default, including the whole LLM context: caller words,
    verification answers and balances (security review, 22 Dec 2026). Keep INFO and above,
    and never write the LLM context, whatever the level."""
    os.environ.setdefault("PIPECAT_LOG_LLM_CONTEXT", "off")
    logger.remove()
    logger.add(sys.stderr, level=level.upper())


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    s = get_settings()
    quiet_logs(s.log_level)
    if not getattr(app.state, "bank", None):  # tests and the simulator may inject their own
        app.state.bank = BankClient(s.bank_service_url, s.agent_service_token.get_secret_value())
    yield
    await app.state.bank.aclose()


app = FastAPI(title="AU Saathi agent", version="0.5.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"service": "agent"}


# --- Plivo request signatures (security review, 22 Dec 2026) ---------------------------
# Every Plivo webhook is signed with the account's auth token; we check it before trusting
# CallUUID or From. The in-process simulator and tests set app.state.trust_unsigned; nothing
# outside the process can.
MAX_PHONE_CALLS = 5  # the box is small; a flood of sockets must not starve the live call
HANDSHAKE_SECONDS = 5  # Plivo sends its start message at once; a silent socket is not Plivo
_phone_calls = 0


async def _handshake(websocket: WebSocket) -> dict | None:
    """The call and stream IDs from the first messages, or None (and closed) without them."""
    try:
        _, data = await asyncio.wait_for(parse_telephony_websocket(websocket), HANDSHAKE_SECONDS)
        if data.get("call_id") and data.get("stream_id"):
            return data
    except (TimeoutError, ValueError, KeyError, WebSocketDisconnect):
        pass
    logger.warning("Audio socket without a proper start message: closed")
    with contextlib.suppress(RuntimeError):  # already closed by the other side
        await websocket.close(code=1008)
    return None


def _trusted(target: Request | WebSocket) -> bool:
    return bool(getattr(target.app.state, "trust_unsigned", False))


def _public_url(path: str, query: str, websocket: bool = False) -> str:
    """The URL Plivo called: it signs the public address, not ours behind Nginx."""
    base = get_settings().public_base_url.rstrip("/")
    if websocket:
        base = stream_url_for(base).removesuffix("/plivo/ws")
    return base + path + (f"?{query}" if query else "")


async def _signed_params(request: Request) -> dict[str, str] | None:
    """Query and form fields, or None when Plivo's signature does not match."""
    form = {}
    if request.method == "POST":
        form = {k: str(v) for k, v in (await request.form()).items()}
    if not _trusted(request):
        ok = valid_v3(
            request.method,
            _public_url(request.url.path, request.url.query),
            request.headers.get("x-plivo-signature-v3-nonce"),
            get_settings().plivo_auth_token.get_secret_value(),
            request.headers.get("x-plivo-signature-v3"),
            form,
        )
        if not ok:
            logger.warning(f"Unsigned or wrongly signed {request.url.path}: rejected")
            return None
    return {**dict(request.query_params), **form}


def _forbidden() -> Response:
    return Response("signature required", status_code=403)


@app.api_route("/plivo/answer", methods=["GET", "POST"])
async def plivo_answer(request: Request) -> Response:
    params = await _signed_params(request)
    if params is None:
        return _forbidden()
    call_uuid = params.get("CallUUID", "")
    if not call_uuid:
        return Response("missing CallUUID", status_code=400)
    if _phone_calls + registry.waiting() >= MAX_PHONE_CALLS:
        logger.warning(f"Phone call limit reached: call {call_uuid} told the lines are busy")
        return _xml(busy_xml())
    registry.put(CallInfo(call_uuid, params.get("From"), params.get("To")))
    s = get_settings()
    xml = answer_xml(
        stream_url_for(s.public_base_url),
        status_callback_url=f"{s.public_base_url.rstrip('/')}/plivo/stream-status",
    )
    return Response(xml, media_type="application/xml")


@app.post("/plivo/hangup")
async def plivo_hangup(request: Request) -> Response:
    params = await _signed_params(request)
    if params is None:
        return _forbidden()
    logger.info(f"Call {params.get('CallUUID')} hung up: {params.get('HangupCause')}")
    return Response(status_code=200)


@app.post("/plivo/stream-status")
async def plivo_stream_status(request: Request) -> Response:
    params = await _signed_params(request)
    if params is None:
        return _forbidden()
    logger.info(f"Stream status {params.get('Event')} for call {params.get('CallUUID')}")
    return Response(status_code=200)


def _xml(body: str) -> Response:
    return Response(body, media_type="application/xml")


@app.api_route("/plivo/transfer", methods=["GET", "POST"])
async def plivo_transfer(request: Request) -> Response:
    """Plivo fetches this after the bank calls the Transfer API: ring the desk. The desk's
    number comes from the bank for this handoff and call only."""
    params = await _signed_params(request)
    if params is None:
        return _forbidden()
    call_uuid, handoff = params.get("CallUUID", ""), params.get("handoff", "")
    target = await request.app.state.bank.transfer_target(handoff, call_uuid)
    if target is None:
        logger.warning(f"Call {call_uuid}: no desk to ring for this handoff")
        return _xml(after_dial_xml(answered=False))
    base = get_settings().public_base_url.rstrip("/")
    logger.info(f"Call {call_uuid}: ringing the desk")
    return _xml(transfer_xml(target.desk_number, target.caller_id,
                             f"{base}/plivo/dial-status?handoff={handoff}"))  # fmt: skip


@app.api_route("/plivo/dial-status", methods=["GET", "POST"])
async def plivo_dial_status(request: Request) -> Response:
    """The desk call ended, or was never answered."""
    params = await _signed_params(request)
    if params is None:
        return _forbidden()
    call_uuid, status = params.get("CallUUID", ""), params.get("DialStatus", "")
    logger.info(f"Call {call_uuid}: desk dial {status} ({params.get('DialHangupCause', '')})")
    await request.app.state.bank.transfer_result(call_uuid, params.get("handoff", ""), status)
    return _xml(after_dial_xml(answered=status.lower() == "completed"))


@app.websocket("/web/ws")
async def web_ws(websocket: WebSocket, call: str = "", t: str = "") -> None:
    """A call from the public demo page. The browser speaks the same streaming protocol as
    Plivo (8 kHz mu-law, `media`, `dtmf`, `stop` in; `playAudio`, `clearAudio` out), so the
    call runs through exactly the phone pipeline. The bank issued the ticket (`call`, `t`) and
    recognises the caller from it; we only claim it. The call is cut at WEB_CALL_SECONDS."""
    bank = websocket.app.state.bank
    if not call or not t or not await bank.claim_web_call(call, t):
        await websocket.close(code=1008)  # policy violation: no valid ticket
        return
    await websocket.accept()
    call_data = await _handshake(websocket)
    if call_data is None:
        return
    if call_data["call_id"] != call:
        await websocket.close(code=1008)
        return
    transport = FastAPIWebsocketTransport(
        websocket=websocket,
        params=FastAPIWebsocketParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            add_wav_header=False,
            serializer=PlivoFrameSerializer(
                stream_id=call_data["stream_id"],
                call_id=call,
                params=PlivoFrameSerializer.InputParams(auto_hang_up=False),
            ),
        ),
    )
    voice = VoiceCall(bank, get_settings(), call, None, CallChannel.BROWSER,
                      sample_rate=PHONE_SAMPLE_RATE)  # fmt: skip
    limit = asyncio.create_task(_time_limit(voice))
    try:
        await run_call(voice, transport)
    finally:
        limit.cancel()


WEB_CALL_SECONDS = 300  # the bank's ticket allows the same (aus_bank.web_calls.MAX_SECONDS)


async def _time_limit(voice: VoiceCall) -> None:
    await asyncio.sleep(WEB_CALL_SECONDS)
    worker = getattr(voice, "worker", None)
    if worker is not None and not worker.has_finished():
        logger.info(f"Call {voice.call_id}: demo page time limit reached; hanging up")
        await worker.queue_frame(EndFrame())


@app.websocket("/plivo/ws")
async def plivo_ws(websocket: WebSocket) -> None:
    """The call's audio. Accepted only for a call that a signed /plivo/answer registered in
    the last two minutes, once: a forged socket has no such call. When Plivo signs the
    handshake as well, that signature must match too."""
    global _phone_calls
    header = websocket.headers.get("x-plivo-signature-v3")
    if header and not _trusted(websocket):
        url = _public_url(websocket.url.path, websocket.url.query, websocket=True)
        nonce = websocket.headers.get("x-plivo-signature-v3-nonce")
        token = get_settings().plivo_auth_token.get_secret_value()
        if not valid_v3("GET", url, nonce, token, header):
            logger.warning("Wrongly signed /plivo/ws: rejected")
            await websocket.close(code=1008)
            return
    if _phone_calls >= MAX_PHONE_CALLS:
        logger.warning("Phone call limit reached: socket refused")
        await websocket.close(code=1013)  # try again later
        return
    _phone_calls += 1  # counted before the first await, or two could pass the check at once
    try:
        await _phone_call(websocket)
    finally:
        _phone_calls -= 1


async def _phone_call(websocket: WebSocket) -> None:
    s = get_settings()
    await websocket.accept()
    call_data = await _handshake(websocket)
    if call_data is None:
        return
    call_id, stream_id = call_data["call_id"], call_data["stream_id"]
    info = registry.pop(call_id)  # the caller's number, captured at the signed Answer URL
    if info is None:
        logger.warning(f"Socket for unknown call {call_id}: no signed answer; closed")
        await websocket.close(code=1008)
        return
    serializer = PlivoFrameSerializer(
        stream_id=stream_id,
        call_id=call_id,
        auth_id=s.plivo_auth_id or None,
        auth_token=s.plivo_auth_token.get_secret_value() or None,
        params=PlivoFrameSerializer.InputParams(auto_hang_up=False),
    )
    transport = FastAPIWebsocketTransport(
        websocket=websocket,
        params=FastAPIWebsocketParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            add_wav_header=False,
            serializer=serializer,
        ),
    )
    call = VoiceCall(
        websocket.app.state.bank,
        s,
        call_id,
        info.caller_number,
        # The Plivo simulator sets this, so its calls are recorded as eval traffic.
        getattr(websocket.app.state, "call_channel", None) or CallChannel.PHONE,
        sample_rate=PHONE_SAMPLE_RATE,
    )
    await run_call(call, transport)
