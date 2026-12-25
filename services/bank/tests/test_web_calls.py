"""The public demo page's call tickets: limits, one claim per ticket, and the secret."""

import time

import pytest
from fastapi.testclient import TestClient

from aus_bank import web_calls
from aus_bank.api.deps import get_audit, get_sessions
from aus_bank.api.try_call import _holds
from aus_bank.config import get_settings
from aus_bank.main import create_app
from aus_bank.web_calls import Busy, WebCallDesk


def test_calls_at_once_are_limited():
    desk = WebCallDesk()
    for n in range(web_calls.MAX_LIVE):
        desk.issue(None, f"1.1.1.{n}")
    with pytest.raises(Busy, match="in progress"):
        desk.issue(None, "3.3.3.3")


def test_one_call_per_demo_customer_at_a_time():
    desk = WebCallDesk()
    first = desk.issue("CIF100012", "1.1.1.1")
    with pytest.raises(Busy, match="this customer"):
        desk.issue("CIF100012", "2.2.2.2")
    desk.ended(first.call_id)
    desk.issue("CIF100012", "2.2.2.2")


def test_one_address_is_limited_per_hour():
    desk = WebCallDesk()
    for _ in range(web_calls.PER_IP_PER_HOUR):
        desk.ended(desk.issue(None, "1.1.1.1").call_id)
    with pytest.raises(Busy, match="last hour"):
        desk.issue(None, "1.1.1.1")
    desk.issue(None, "2.2.2.2")


def test_a_ticket_is_claimed_once_with_its_secret():
    desk = WebCallDesk()
    t = desk.issue("CIF100025", "1.1.1.1")
    assert desk.claimed(t.call_id) is None
    assert not desk.claim(t.call_id, "wrong-secret")
    assert desk.claim(t.call_id, t.token)
    assert not desk.claim(t.call_id, t.token)
    assert desk.claimed(t.call_id) is t
    assert desk.get(t.call_id, "wrong-secret") is None


def test_an_unclaimed_ticket_expires(monkeypatch):
    desk = WebCallDesk()
    t = desk.issue(None, "1.1.1.1")
    later = time.monotonic() + web_calls.CLAIM_WITHIN + 1
    monkeypatch.setattr(web_calls.time, "monotonic", lambda: later)
    assert not desk.claim(t.call_id, t.token)
    assert desk.live_count() == 0  # no longer holds one of the two places


def test_a_cancelled_ticket_frees_the_customer_at_once():
    desk = WebCallDesk()
    t = desk.issue("CIF100025", "1.1.1.1")
    assert not desk.cancel(t.call_id, "wrong-secret")
    assert desk.cancel(t.call_id, t.token)
    assert not desk.claim(t.call_id, t.token)  # a cancelled ticket cannot be used
    assert desk.issue("CIF100025", "1.1.1.1")  # the same customer is free again


def test_a_claimed_call_cannot_be_cancelled():
    desk = WebCallDesk()
    t = desk.issue("CIF100025", "1.1.1.1")
    assert desk.claim(t.call_id, t.token)
    assert not desk.cancel(t.call_id, t.token)
    assert desk.live_count() == 1


def test_a_claimed_call_frees_its_place_after_the_time_limit(monkeypatch):
    desk = WebCallDesk()
    t = desk.issue(None, "1.1.1.1")
    desk.claim(t.call_id, t.token)
    assert desk.live_count() == 1
    later = time.monotonic() + web_calls.MAX_SECONDS + 31
    monkeypatch.setattr(web_calls.time, "monotonic", lambda: later)
    assert desk.live_count() == 0


@pytest.fixture
def page(settings, sessions, audit, monkeypatch):
    monkeypatch.setattr(web_calls, "desk", WebCallDesk())
    import aus_bank.api.session as session_api
    import aus_bank.api.try_call as try_api

    monkeypatch.setattr(try_api, "web_calls", web_calls.desk)
    monkeypatch.setattr(session_api, "web_calls", web_calls.desk)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_sessions] = lambda: sessions
    app.dependency_overrides[get_audit] = lambda: audit
    with TestClient(app) as client:
        yield client, settings.agent_service_token.get_secret_value()


def test_page_ticket_is_claimed_by_the_agent_once(page):
    client, token = page
    r = client.post("/try/call", json={"customer": None})
    assert r.status_code == 200
    call = r.json()
    assert call["max_seconds"] == web_calls.MAX_SECONDS
    claim = {"call_id": call["call_id"], "token": call["token"]}
    # Only the agent may claim: the claim route needs the service token.
    assert client.post("/session/web-claim", json=claim).status_code == 401
    auth = {"Authorization": f"Bearer {token}"}
    assert client.post("/session/web-claim", json=claim, headers=auth).status_code == 204
    assert client.post("/session/web-claim", json=claim, headers=auth).status_code == 403


def test_page_reads_only_with_the_secret(page):
    client, _ = page
    call = client.post("/try/call", json={"customer": None}).json()
    assert client.get(f"/try/call/{call['call_id']}", params={"t": "x" * 16}).status_code == 404
    r = client.get(f"/try/call/{call['call_id']}", params={"t": call["token"]})
    assert r.status_code == 200
    assert r.json() == {"interaction_id": None, "ended": False, "record": None}
    assert client.get(f"/try/sms/{call['call_id']}", params={"t": call["token"]}).json() == []


def test_page_refuses_a_customer_who_is_not_a_demo_customer(page):
    client, _ = page
    assert client.post("/try/call", json={"customer": "CIF100019"}).status_code == 404


def test_dropdown_says_what_each_customer_holds():
    row = {"accounts": 2, "fd": True, "loan": False, "credit": "1234", "debit": "5678"}
    assert _holds(row) == "2 accounts, FD, both cards"
    assert _holds({**row, "accounts": 1, "fd": False}) == "1 account, both cards"
    assert _holds({**row, "credit": None}) == "2 accounts, FD, debit card"


def test_page_says_why_when_the_line_is_busy(page):
    client, _ = page
    for _ in range(web_calls.MAX_LIVE):
        assert client.post("/try/call", json={"customer": None}).status_code == 200
    r = client.post("/try/call", json={"customer": None})
    assert r.status_code == 429
    assert "in progress" in r.json()["detail"]


def test_page_cancel_frees_the_place(page):
    client, _ = page
    new_call = {"customer": None}
    calls = [client.post("/try/call", json=new_call).json() for _ in range(web_calls.MAX_LIVE)]
    assert client.post("/try/call", json={"customer": None}).status_code == 429
    first = calls[0]
    path = f"/try/call/{first['call_id']}/cancel"
    assert client.post(path, params={"t": "x" * 16}).status_code == 404
    assert client.post(path, params={"t": first["token"]}).status_code == 204
    assert client.post("/try/call", json={"customer": None}).status_code == 200


def test_a_call_sees_only_its_own_codes():
    """Security review, 22 Dec 2026: the demo page read every code for its customer."""
    from aus_bank.sms_inbox import SmsInbox

    box = SmsInbox()
    box.send("CIF100012", "code for the phone call", 300, call_id="phone-call")
    box.send("CIF100012", "code for the page", 300, call_id="page-call")
    assert [m.body for m in box.for_call("page-call")] == ["code for the page"]
