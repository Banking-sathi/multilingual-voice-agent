import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from aus_agent import server
from aus_agent.call_registry import registry
from aus_agent.config import AgentSettings
from aus_agent.plivo_signature import signature, signed_url, valid_v3
from aus_agent.plivo_xml import after_dial_xml, answer_xml, stream_url_for, transfer_xml
from aus_agent.server import app
from aus_shared.api import TransferTarget


def test_answer_xml_is_bidirectional_mulaw_8k_and_hangs_up_after():
    root = ET.fromstring(answer_xml("wss://bot.example.com/plivo/ws"))
    stream = root.find("Stream")
    assert stream is not None
    assert stream.get("bidirectional") == "true"
    assert stream.get("keepCallAlive") == "true"
    assert stream.get("contentType") == "audio/x-mulaw;rate=8000"
    assert stream.text == "wss://bot.example.com/plivo/ws"
    assert root[-1].tag == "Hangup"  # no silent wait once the agent ends the call


def test_transfer_xml_rings_the_desk_and_reports_back():
    root = ET.fromstring(transfer_xml("919800000000", "+918000000000", "https://x/d?h=1&c=2"))
    dial = root.find("Dial")
    assert dial is not None and dial.find("Number").text == "919800000000"
    assert dial.get("callerId") == "+918000000000"
    assert dial.get("action") == "https://x/d?h=1&c=2"
    assert root.find("Speak") is None  # the agent already said 'connecting you'


def test_after_dial_apologises_only_when_nobody_answered():
    answered = ET.fromstring(after_dial_xml(answered=True))
    missed = ET.fromstring(after_dial_xml(answered=False))
    assert answered.find("Speak") is None and answered[-1].tag == "Hangup"
    assert missed.find("Speak") is not None and missed[-1].tag == "Hangup"


class _DeskBank:
    """Stands in for the bank: one known handoff on one known call."""

    def __init__(self) -> None:
        self.results: list[tuple[str, str, str]] = []

    async def transfer_target(self, handoff_id: str, call_id: str) -> TransferTarget | None:
        if (handoff_id, call_id) == ("h-1", "uuid-9"):
            return TransferTarget(desk_number="919800000000", caller_id="918000000000")
        return None

    async def transfer_result(self, call_id: str, handoff_id: str, dial_status: str) -> None:
        self.results.append((call_id, handoff_id, dial_status))

    async def aclose(self) -> None:
        pass


@pytest.fixture
def unsigned_ok():
    """Stands in for the in-process simulator: unsigned requests are trusted."""
    app.state.trust_unsigned = True
    yield
    app.state.trust_unsigned = False


def test_transfer_webhook_dials_only_a_known_handoff(unsigned_ok):
    bank = _DeskBank()
    app.state.bank = bank
    try:
        with TestClient(app) as client:
            ok = client.post("/plivo/transfer?handoff=h-1", data={"CallUUID": "uuid-9"})
            dial = ET.fromstring(ok.text).find("Dial")
            assert dial is not None and dial.find("Number").text == "919800000000"
            assert "/plivo/dial-status?handoff=h-1" in dial.get("action")

            wrong_call = client.post("/plivo/transfer?handoff=h-1", data={"CallUUID": "other"})
            assert ET.fromstring(wrong_call.text).find("Dial") is None

            done = client.post(
                "/plivo/dial-status?handoff=h-1",
                data={"CallUUID": "uuid-9", "DialStatus": "no-answer"},
            )
            assert ET.fromstring(done.text).find("Speak") is not None
        assert bank.results == [("uuid-9", "h-1", "no-answer")]
    finally:
        app.state.bank = None


@pytest.mark.parametrize(
    ("base", "expected"),
    [
        ("https://abc.ngrok.app", "wss://abc.ngrok.app/plivo/ws"),
        ("http://localhost:8000/", "ws://localhost:8000/plivo/ws"),
    ],
)
def test_stream_url(base, expected):
    assert stream_url_for(base) == expected


def test_answer_endpoint_records_caller_by_call_uuid(unsigned_ok):
    with TestClient(app) as client:
        r = client.post(
            "/plivo/answer",
            data={"CallUUID": "uuid-1", "From": "919812345678", "To": "918000000000"},
        )
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/xml")
    info = registry.pop("uuid-1")
    assert info is not None and info.caller_number == "919812345678"


def test_answer_without_call_uuid_is_rejected(unsigned_ok):
    with TestClient(app) as client:
        assert client.post("/plivo/answer", data={}).status_code == 400


# --- request signatures (security review, 22 Dec 2026) ---------------------------------
# Test vectors from the official SDK: plivo-python tests/resources/test_signature.py.
NONCE, TOKEN = "12345678901234567890", "test-auth-token"
CALL = {"CallUUID": "abc", "From": "14155550100"}


@pytest.mark.parametrize(
    ("method", "uri", "sig", "params"),
    [
        ("GET", "https://example.com/answer?b=2&a=1",
         "HluExHgAFlS85zbkyPGdu74LyNEfFDqs60mE34TFbdQ=", None),
        ("POST", "https://example.com/answer?b=2&a=1",
         "ZzLkHpmvSRaYNUSnpb5wXY5X9Y+RD572Fu5BPX8nVsM=", CALL),
        ("POST", "http://example.com/answer", "Fu/TqrInsE+jdOWvNgZVOs71Yq4gJ/JCzPUoDNA4pF8=", CALL),
        ("GET", "wss://example.com/media/stream?tenant=42&env=prod",
         "Ni6eSQI9zg/LjUt95Nlt5nTYA7FpL6CQuY2F+Yy3jyc=", None),
        ("GET", "wss://example.com/media/stream", "paNuAIW+AAlyCT4lFH8ZrCvzj3gkNuvrX0r877mN3nM=", None),  # noqa: E501 - an SDK test vector
        ("GET", "ws://example.com/media/stream?tenant=42&env=prod",
         "De3cjnXuPrS4pSTyrva6wFEYh9CpRgvlyaQ1gct9auo=", None),
        ("GET", "ws://example.com/media/stream", "jix7ENJwUDNYvxC3AU548c2sk/+8ZDdTt+sFPs1+jg4=", None),  # noqa: E501 - an SDK test vector
        ("GET", "wss://example.com/media/stream",
         "bm90LXRoZS1zaWduYXR1cmU=,paNuAIW+AAlyCT4lFH8ZrCvzj3gkNuvrX0r877mN3nM=", None),
        ("GET", "wss://example.com/s?name=Jos%C3%A9", "j0fffZVummAvqXtvGPkEVhnNDmDeFaTPXDP4CedUaow=",  # noqa: E501 - an SDK test vector
         None),
        ("GET", "wss://example.com/s?a=2&a=1", "L3nTXJ+EYdX1+hp/Zmyki567JbD+y0J4G3FyU24D0nM=", None),  # noqa: E501 - an SDK test vector
        ("GET", "wss://example.com/s?a=2&a=3", "L3nTXJ+EYdX1+hp/Zmyki567JbD+y0J4G3FyU24D0nM=", None),  # noqa: E501 - an SDK test vector
        ("POST", "https://example.com/answer?a=2&a=1",
         "t1DwgD2WYK82ZVMDyYtajnAuGvefKL6IYWnlK8Ry5jI=", CALL),
        ("GET", "wss://example.com/my%20stream/ws?id=1",
         "5hGH/IknEopkorKviPg1OTVLJvkZ/oqs3GBHF9Si4mw=", None),
        ("GET", "wss://example.com/caf%C3%A9", "mispoT1dAorWDPXcJvWI5ogE/6nWutLBytMtzXAwP28=", None),  # noqa: E501 - an SDK test vector
    ],
)  # fmt: skip
def test_v3_signature_matches_the_sdk(method, uri, sig, params):
    assert valid_v3(method, uri, NONCE, TOKEN, sig, params)


def test_v3_signature_fails_closed():
    sig = "paNuAIW+AAlyCT4lFH8ZrCvzj3gkNuvrX0r877mN3nM="
    assert not valid_v3("GET", "wss://example.com/media/stream", NONCE, "other-auth-token", sig)
    assert not valid_v3("GET", "ftp://example.com/media/stream", NONCE, TOKEN, sig)
    assert not valid_v3("GET", "wss://example.com/media/stream", None, TOKEN, sig)
    assert not valid_v3("GET", "wss://example.com/media/stream", NONCE, "", sig)
    assert not valid_v3("GET", "wss://example.com/media/stream", NONCE, TOKEN, None)


def _signed_settings():
    return AgentSettings(
        _env_file=None, public_base_url="https://bank.example", plivo_auth_token=TOKEN
    )


def test_unsigned_answer_is_refused(monkeypatch):
    """Security review, 22 Dec 2026: a forged answer registered any caller number."""
    monkeypatch.setattr(server, "get_settings", _signed_settings)
    with TestClient(app) as client:
        r = client.post("/plivo/answer", data={"CallUUID": "forged", "From": "919812345678"})
        assert r.status_code == 403
        bad = client.post(
            "/plivo/answer",
            data={"CallUUID": "forged", "From": "919812345678"},
            headers={"X-Plivo-Signature-V3": "bm90LXRoZS1zaWduYXR1cmU=",
                     "X-Plivo-Signature-V3-Nonce": NONCE},
        )  # fmt: skip
        assert bad.status_code == 403
    assert registry.pop("forged") is None


def test_signed_answer_is_accepted(monkeypatch):
    monkeypatch.setattr(server, "get_settings", _signed_settings)
    form = {"CallUUID": "uuid-signed", "From": "919812345678", "To": "918000000000"}
    url = signed_url("POST", "https://bank.example/plivo/answer", form)
    headers = {"X-Plivo-Signature-V3": signature(TOKEN, url, NONCE),
               "X-Plivo-Signature-V3-Nonce": NONCE}  # fmt: skip
    with TestClient(app) as client:
        assert client.post("/plivo/answer", data=form, headers=headers).status_code == 200
    info = registry.pop("uuid-signed")
    assert info is not None and info.caller_number == "919812345678"


def test_socket_for_a_call_nobody_answered_is_closed():
    """A forged socket names a call ID that no signed answer registered."""
    from starlette.websockets import WebSocketDisconnect

    start = {"event": "start", "start": {"callId": "never-answered", "streamId": "s-1"}}
    with TestClient(app) as client, client.websocket_connect("/plivo/ws") as ws:
        ws.send_json(start)
        ws.send_json({"event": "media", "media": {"payload": ""}})  # the parser reads two
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_text()
        assert closed.value.code == 1008


# --- full lines and broken sockets (review, 26 Dec 2026) --------------------------------


def test_a_caller_is_told_when_every_line_is_busy(unsigned_ok, monkeypatch):
    """The call used to connect, find the socket refused, and end in silence."""
    monkeypatch.setattr(server, "_phone_calls", server.MAX_PHONE_CALLS)
    with TestClient(app) as client:
        r = client.post("/plivo/answer", data={"CallUUID": "one-too-many", "From": "919812345678"})
    assert "lines are busy" in r.text and "<Hangup/>" in r.text and "<Stream" not in r.text
    assert registry.pop("one-too-many") is None


def test_calls_answered_but_not_yet_connected_hold_a_line(unsigned_ok):
    with TestClient(app) as client:
        replies = [
            client.post("/plivo/answer", data={"CallUUID": f"ring-{i}"}).text
            for i in range(server.MAX_PHONE_CALLS + 1)
        ]
    for i in range(server.MAX_PHONE_CALLS + 1):
        registry.pop(f"ring-{i}")
    assert all("<Stream" in r for r in replies[:-1]) and "lines are busy" in replies[-1]


def test_a_socket_that_says_nothing_is_closed_and_frees_its_line(monkeypatch):
    from starlette.websockets import WebSocketDisconnect

    monkeypatch.setattr(server, "HANDSHAKE_SECONDS", 0.05)
    with TestClient(app) as client, client.websocket_connect("/plivo/ws") as ws:
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_text()
        assert closed.value.code == 1008
    assert server._phone_calls == 0


@pytest.mark.parametrize("path", ["/plivo/hangup", "/plivo/stream-status"])
def test_unsigned_callbacks_are_refused(path, monkeypatch):
    monkeypatch.setattr(server, "get_settings", _signed_settings)
    with TestClient(app) as client:
        assert client.post(path, data={"CallUUID": "forged"}).status_code == 403


async def test_starting_a_call_is_tried_twice():
    """One lost answer from the bank must not drop a caller."""
    import httpx

    from aus_agent.bank_client import BankClient
    from aus_shared.events import CallChannel

    seen = []

    def bank(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(503)

    client = BankClient("http://bank", "t", transport=httpx.MockTransport(bank))
    with pytest.raises(httpx.HTTPError):
        await client.start_session("c-1", None, CallChannel.PHONE)
    await client.aclose()
    assert seen == ["/session/start"] * 2


@pytest.mark.parametrize(("lost", "asked", "sure"), [(1, 2, True), (2, 2, False)])
async def test_a_lost_confirm_is_asked_for_again(lost, asked, sure):
    """The bank may have blocked the card and only its answer was lost. "Nothing was changed"
    was then false (review, 26 Dec 2026)."""
    import httpx

    from aus_agent.bank_client import BankClient
    from aus_shared.api import TurnEvidence
    from aus_shared.envelope import ResultStatus, ToolResult
    from aus_shared.tools import ToolName

    seen = []

    def bank(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if len(seen) <= lost:
            raise httpx.ReadTimeout("lost")
        return httpx.Response(200, json=ToolResult.ok({"done": True}).model_dump(mode="json"))

    client = BankClient("http://bank", "t", transport=httpx.MockTransport(bank))
    result = await client.call_tool("c1", ToolName.CONFIRM_CARD_ACTION, {}, TurnEvidence())
    await client.aclose()
    assert len(seen) == asked
    if sure:
        assert result.status is ResultStatus.OK
    else:
        assert "do not say nothing changed" in result.data["note"]
        assert "no_answer" not in result.data
