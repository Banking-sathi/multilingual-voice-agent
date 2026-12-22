"""Plivo request signatures (V3), checked before we trust any field of a webhook.

A port of `plivo.utils.validate_v3_signature` from the official SDK (plivo-python 4.64.0,
plivo/utils/signature_v3.py), so we need not install the SDK. Checked against the SDK's own
test vectors in tests/test_plivo.py.

    signature = base64(HMAC-SHA256(auth_token, "<url>.<nonce>"))

<url> is the URL Plivo called, with its query keys sorted; for a POST, the form fields follow,
sorted, each as key and value with no separator. The X-Plivo-Signature-V3 header may hold
several comma-separated signatures (one per token while a token is being rotated).

Security review, 22 Dec 2026: without this, anyone could post a fake call "from" a customer's
registered mobile and open the audio socket as them.
"""

import base64
import hashlib
import hmac
from urllib.parse import parse_qs, unquote, urlparse, urlunparse


def _first(value: str | list[str]) -> str:
    return value[0] if isinstance(value, list) else value


def _get_url(uri: str, params: dict[str, str | list[str]], empty_post_params: bool = True) -> str:
    p = urlparse(uri)
    base = urlunparse((p.scheme, p.netloc, unquote(p.path, errors="replace"), "", "", ""))
    merged = {**params, **parse_qs(p.query, keep_blank_values=True)}
    query = "&".join(f"{k}={_first(merged[k])}" for k in sorted(merged))
    if query or not empty_post_params:
        base += "?" + query
    if query and not empty_post_params:
        base += "."
    return base


def _post_body(params: dict[str, str | list[str]]) -> str:
    parts = []
    for key in sorted(params):
        value = params[key]
        if isinstance(value, list):
            parts.append("".join(f"{key}{v}" for v in sorted(value)))
        else:
            parts.append(f"{key}{value}")
    return "".join(parts)


def signed_url(method: str, uri: str, params: dict[str, str | list[str]] | None = None) -> str:
    params = params or {}
    if method.upper() == "GET":
        return _get_url(uri, params)
    return _get_url(uri, {}, empty_post_params=len(params) == 0) + _post_body(params)


def signature(auth_token: str, url: str, nonce: str) -> str:
    digest = hmac.new(auth_token.encode(), f"{url}.{nonce}".encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def valid_v3(
    method: str,
    uri: str,
    nonce: str | None,
    auth_token: str,
    header: str | None,
    params: dict[str, str | list[str]] | None = None,
) -> bool:
    """True when one of the header's signatures matches. Fails closed on anything missing."""
    if not (nonce and auth_token and header):
        return False
    if urlparse(uri).scheme not in ("http", "https", "ws", "wss"):
        return False
    expected = signature(auth_token, signed_url(method, uri, params), nonce)
    return any(hmac.compare_digest(expected, s.strip()) for s in header.split(","))
