"""Shared route dependencies."""

import hmac
import time
from collections import defaultdict
from typing import Annotated, Any

from fastapi import Depends, Header, HTTPException, Request, status

from aus_bank.audit.writer import AuditWriter
from aus_bank.config import BankSettings, get_settings
from aus_bank.control.policy import Policy, get_policy
from aus_bank.live import LiveBus


def require_agent_token(
    authorization: Annotated[str | None, Header()] = None,
    settings: BankSettings = Depends(get_settings),
) -> None:
    """The agent service authenticates with a shared secret. No token configured = no access."""
    expected = settings.agent_service_token.get_secret_value()
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not expected or not _same(supplied, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid service token")


def _same(supplied: str, expected: str) -> bool:
    """In constant time. As bytes: `compare_digest` raises on text that is not ASCII."""
    return hmac.compare_digest(supplied.encode(), expected.encode())


class WrongPasswords:
    """Wrong console passwords per address. The console is on the public internet and nothing
    limited the guesses (review, 26 Dec 2026). A browser that is signed in is never affected.
    In memory: one bank process."""

    LIMIT = 10
    WINDOW = 600.0  # seconds

    def __init__(self) -> None:
        self._at: dict[str, list[float]] = defaultdict(list)

    def _recent(self, client: str) -> list[float]:
        since = time.monotonic() - self.WINDOW
        self._at[client] = [t for t in self._at[client] if t > since]
        return self._at[client]

    def check(self, request: Request, supplied: str, expected: str) -> bool:
        client = request.client.host if request.client else "unknown"
        if len(self._recent(client)) >= self.LIMIT:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "too many wrong passwords; wait ten minutes"
            )
        if _same(supplied, expected):
            self._at.pop(client, None)
            return True
        if len(self._at) > 10_000:  # a flood of addresses must not fill the memory
            self._at.clear()
        self._at[client].append(time.monotonic())
        return False


wrong_passwords = WrongPasswords()


_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}
CONSOLE_COOKIE = "aus_console"


def console_cookie_value(password: str) -> str:
    """The login cookie holds a keyed hash of the password, never the password itself, so a
    copied cookie does not reveal it (security review, 22 Dec 2026)."""
    return hmac.new(password.encode(), b"aus-console-cookie-v1", "sha256").hexdigest()


def _check_password(request: Request, supplied_header: str | None, settings: BankSettings) -> None:
    """With no password configured, answer only on localhost, so an ngrok tunnel never exposes
    fault injection or customer bindings. The password comes in a header, or in the cookie
    POST /console/login sets (the browser's live feed cannot send headers)."""
    expected = settings.console_password.get_secret_value()
    if expected:
        if supplied_header is not None:
            ok = wrong_passwords.check(request, supplied_header, expected)
        else:
            cookie = request.cookies.get(CONSOLE_COOKIE) or ""
            ok = _same(cookie, console_cookie_value(expected))
        if not ok:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "console password required")
        return
    client = request.client.host if request.client else ""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded or client not in _LOCAL_HOSTS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "set CONSOLE_PASSWORD for remote access")


def require_console_access(
    request: Request,
    x_console_password: Annotated[str | None, Header()] = None,
    settings: BankSettings = Depends(get_settings),
) -> None:
    """Console routes (reading calls, the agent desk). CONSOLE_OPEN turns the check off for
    everyone: the hackathon site, where judges open the console without a password and all
    data is synthetic."""
    if settings.console_open:
        return
    _check_password(request, x_console_password, settings)


def require_demo_access(
    request: Request,
    x_console_password: Annotated[str | None, Header()] = None,
    settings: BankSettings = Depends(get_settings),
) -> None:
    """Demo controls: one-time codes, faults, bindings and resets. CONSOLE_OPEN does not open
    them: an open /demo/sms shows every live one-time code (security review, 22 Dec 2026).
    DEMO_OPEN does, for the hackathon site; the owner accepted that on 24 Dec (decision 100)."""
    if settings.demo_open:
        return
    _check_password(request, x_console_password, settings)


def get_sessions(request: Request) -> Any:
    return request.app.state.sessions


def get_audit(request: Request) -> AuditWriter:
    return request.app.state.audit


def get_db(request: Request):
    return request.app.state.db


def get_knowledge(request: Request):
    return request.app.state.knowledge


def get_keys(request: Request):
    return request.app.state.keys


def get_live(request: Request) -> LiveBus:
    bus = getattr(request.app.state, "live", None)
    if bus is None:
        bus = request.app.state.live = LiveBus()
    return bus


PolicyDep = Annotated[Policy, Depends(get_policy)]
SettingsDep = Annotated[BankSettings, Depends(get_settings)]
SessionsDep = Annotated[Any, Depends(get_sessions)]
AuditDep = Annotated[AuditWriter, Depends(get_audit)]
DbDep = Annotated[Any, Depends(get_db)]
KnowledgeDep = Annotated[Any, Depends(get_knowledge)]
KeysDep = Annotated[Any, Depends(get_keys)]
LiveDep = Annotated[LiveBus, Depends(get_live)]
