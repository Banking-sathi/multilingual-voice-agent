from fastapi.testclient import TestClient
from pydantic import SecretStr

from aus_bank.api.deps import (
    WrongPasswords,
    console_cookie_value,
    get_audit,
    get_sessions,
    wrong_passwords,
)
from aus_bank.config import get_settings
from aus_bank.main import create_app


def _client(settings, sessions, audit, raise_errors: bool = True) -> TestClient:
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_sessions] = lambda: sessions
    app.dependency_overrides[get_audit] = lambda: audit
    # No database in unit tests: a route that reaches it answers 500, after the access check.
    return TestClient(app, raise_server_exceptions=raise_errors)


def test_health_reports_simulated_and_database_state(settings, sessions, audit):
    with _client(settings, sessions, audit) as client:
        body = client.get("/health").json()
        assert body["label"] == "Mock AU Core Banking (SIMULATED)"
        assert body["database"] == "down"
        assert client.get("/ready").status_code == 503


def test_tools_need_the_service_token(settings, sessions, audit):
    with _client(settings, sessions, audit) as client:
        r = client.post("/tools/get_rate", json={"call_id": "call-anon"})
        assert r.status_code == 401


def test_unknown_tool_is_404(settings, sessions, audit):
    with _client(settings, sessions, audit) as client:
        r = client.post(
            "/tools/transfer_money",
            json={"call_id": "call-anon"},
            headers={"Authorization": f"Bearer {settings.agent_service_token.get_secret_value()}"},
        )
        assert r.status_code == 404


def test_tool_call_returns_envelope(settings, sessions, audit):
    with _client(settings, sessions, audit) as client:
        r = client.post(
            "/tools/get_account_balance",
            json={"call_id": "call-anon", "args": {}},
            headers={"Authorization": f"Bearer {settings.agent_service_token.get_secret_value()}"},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "needs_verification"
        assert r.json()["simulated"] is True


def test_tool_call_cannot_smuggle_identity(settings, sessions, audit):
    """Extra top-level fields such as cif_id are ignored; the session decides who the caller is."""
    with _client(settings, sessions, audit) as client:
        r = client.post(
            "/tools/get_account_balance",
            json={"call_id": "call-anon", "cif_id": "CIF100012", "auth_level": 3},
            headers={"Authorization": f"Bearer {settings.agent_service_token.get_secret_value()}"},
        )
        assert r.json()["status"] == "needs_verification"


def test_demo_routes_are_local_only_without_password(settings, sessions, audit):
    with _client(settings, sessions, audit) as client:
        assert client.delete("/demo/faults").status_code == 200
        r = client.delete("/demo/faults", headers={"X-Forwarded-For": "203.0.113.9"})
        assert r.status_code == 403


def test_open_console_needs_no_password(settings, sessions, audit):
    settings.console_open = True
    settings.console_password = SecretStr("demo-pass")
    with _client(settings, sessions, audit, raise_errors=False) as client:
        r = client.get("/console/live-calls", headers={"X-Forwarded-For": "203.0.113.9"})
        assert r.status_code != 401


def test_open_console_still_guards_demo_controls_and_codes(settings, sessions, audit):
    """Security review, 22 Dec 2026: with CONSOLE_OPEN, /demo/sms showed every live one-time
    code and /demo/faults could break every call. Reads of the console stay open; /demo needs
    the password."""
    settings.console_open = True
    settings.console_password = SecretStr("demo-pass")
    remote = {"X-Forwarded-For": "203.0.113.9"}
    with _client(settings, sessions, audit, raise_errors=False) as client:
        assert client.get("/demo/sms", headers=remote).status_code == 401
        assert client.delete("/demo/faults", headers=remote).status_code == 401
        ok = client.delete("/demo/faults", headers={**remote, "X-Console-Password": "demo-pass"})
        assert ok.status_code == 200


def test_fault_size_is_capped(settings, sessions, audit):
    with _client(settings, sessions, audit) as client:
        r = client.post("/demo/faults", json={"mode": "error", "count": 1000000})
        assert r.status_code == 422
        r = client.post("/demo/faults", json={"mode": "slow", "delay_seconds": 600})
        assert r.status_code == 422
        assert client.delete("/demo/faults").status_code == 200


def test_login_cookie_is_not_the_password(settings, sessions, audit):
    """Security review, 22 Dec 2026: the cookie held the password in clear and was never Secure."""
    settings.console_password = SecretStr("demo-pass")
    with _client(settings, sessions, audit, raise_errors=False) as client:
        r = client.post("/console/login", json={"password": "demo-pass"})
        assert r.status_code == 204
        cookie = r.headers["set-cookie"]
        assert "demo-pass" not in cookie and "HttpOnly" in cookie and "Secure" not in cookie
        assert client.delete("/demo/faults").status_code == 200  # the cookie alone lets it in
        client.cookies.clear()
        client.cookies.set("aus_console", "demo-pass")  # the password itself is not a cookie
        assert client.delete("/demo/faults").status_code == 401
    with _client(settings, sessions, audit, raise_errors=False) as secure:
        secure.base_url = "https://testserver"
        r = secure.post("/console/login", json={"password": "demo-pass"})
        assert "Secure" in r.headers["set-cookie"]


def test_rating_event_takes_only_one_to_five(settings, sessions, audit):
    """The one keypad digit the agent passes on: a rating after the goodbye."""
    headers = {"Authorization": f"Bearer {settings.agent_service_token.get_secret_value()}"}
    with _client(settings, sessions, audit) as client:

        def post(rating):
            body = {
                "call_id": "call-anon",
                "type": "feedback.received",
                "summary": {"rating": rating},
            }
            return client.post("/session/event", json=body, headers=headers).status_code

        assert post(4) == 204
        assert post(9) == 422 and post("5") == 422
    assert [e["result_summary"] for e in audit.events if e["type"] == "feedback.received"] == [
        {"rating": 4}
    ]


def test_demo_controls_open_only_with_their_own_setting(settings, sessions, audit):
    settings.console_password = SecretStr("demo-pass")
    remote = {"X-Forwarded-For": "203.0.113.9"}
    for demo_open, status in ((False, 401), (True, 200)):
        settings.demo_open = demo_open
        with _client(settings, sessions, audit, raise_errors=False) as client:
            assert client.delete("/demo/faults", headers=remote).status_code == status


def test_demo_page_shows_the_number_from_the_settings(monkeypatch):
    monkeypatch.setenv("PLIVO_INBOUND_NUMBER", "+91 22 6998 1236")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as client:
            assert client.get("/demo/line").json() == {"number": "+912269981236"}
    finally:
        get_settings.cache_clear()


def test_customer_data_needs_console_access_and_selects_no_secrets(settings, sessions, audit):
    from aus_bank.api.customers import CUSTOMERS_SQL, TRANSACTIONS_SQL

    settings.console_password = SecretStr("demo-pass")
    remote = {"X-Forwarded-For": "203.0.113.9"}
    with _client(settings, sessions, audit, raise_errors=False) as client:
        assert client.get("/console/customers", headers=remote).status_code == 401
        assert client.post("/console/customers", headers=remote).status_code == 405  # view only
    for sql in (CUSTOMERS_SQL, TRANSACTIONS_SQL):
        assert not any(word in sql for word in ("dob", "_enc", "_hash", "card_account_no"))
        assert sql.count("account_no") == sql.count("right(account_no, 4)")


def test_wrong_console_passwords_are_limited_per_address(settings, sessions, audit):
    """Review, 26 Dec 2026: nothing limited the guesses. The right password is refused too
    while the address waits, or it would tell the guesser which one was right."""
    settings.console_password = SecretStr("the-right-one")
    wrong_passwords._at.clear()
    with _client(settings, sessions, audit, raise_errors=False) as client:
        for n in range(WrongPasswords.LIMIT):
            if n % 2:
                r = client.post("/console/login", json={"password": f"guess-{n}"})
            else:  # the header is checked by the same counter
                r = client.get("/console/analytics", headers={"x-console-password": f"guess-{n}"})
            assert r.status_code == 401
        assert client.post("/console/login", json={"password": "the-right-one"}).status_code == 429
        # Someone already signed in from that address keeps working.
        client.cookies.set("aus_console", console_cookie_value("the-right-one"))
        assert client.get("/console/analytics").status_code == 200
    wrong_passwords._at.clear()


def test_a_password_that_is_not_ascii_is_wrong_not_an_error(settings, sessions, audit):
    settings.console_password = SecretStr("the-right-one")
    wrong_passwords._at.clear()
    with _client(settings, sessions, audit, raise_errors=False) as client:
        assert client.post("/console/login", json={"password": "पासवर्ड"}).status_code == 401
    wrong_passwords._at.clear()
