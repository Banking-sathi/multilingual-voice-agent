"""The Sarvam key in use, and the backup that takes over when it is refused (decision 192).

The live line went silent three times in December 2026 because the one Sarvam account had no
credit left. With SARVAM_API_KEY_BACKUP set, a refusal (no credit, a bad key, or too many requests)
moves every speech service to the other key, in the middle of a call too. The change holds for the
calls after it, until the service restarts or that key is refused as well.

Keys are never logged.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import TYPE_CHECKING, Any

import httpx
from loguru import logger
from pipecat.services.sarvam.stt import SarvamRealtimeSTTService
from pipecat.services.sarvam.tts import SarvamTTSService
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.protocol import State

if TYPE_CHECKING:
    from aus_agent.config import AgentSettings

REFUSED = (401, 402, 403, 429)
RETRY_AFTER = 60.0  # seconds before a refused key is worth another try


class SpeechKeys:
    """Two keys, one in use."""

    def __init__(self, primary: str, backup: str = "") -> None:
        self._keys = [k for k in dict.fromkeys((primary, backup)) if k]
        self._refused: dict[str, float] = {}
        self.current = self._keys[0] if self._keys else ""

    def after_refusal(self, key: str, reason: object) -> str | None:
        """The key to use now that `key` was refused, or None when there is no other."""
        self._refused[key] = time.monotonic()
        if key != self.current:
            return self.current  # another service of this call moved already
        for other in self._keys:
            last = self._refused.get(other)
            if other != key and (last is None or time.monotonic() - last > RETRY_AFTER):
                self.current = other
                which = "backup" if other == self._keys[-1] else "main"
                logger.error(f"Sarvam refused the key in use ({reason}); now on the {which} key")
                return other
        logger.error(f"Sarvam refused the key in use ({reason}) and there is no other to use")
        return None


_in_use: dict[tuple[str, str], SpeechKeys] = {}


def speech_keys(s: "AgentSettings") -> SpeechKeys:
    """One pair for the whole process, so a new call starts on the key that works."""
    pair = (s.sarvam_api_key.get_secret_value(), s.sarvam_api_key_backup.get_secret_value())
    return _in_use.setdefault(pair, SpeechKeys(*pair))


async def post_with(
    keys: SpeechKeys, send: Callable[[str], Awaitable[httpx.Response]]
) -> httpx.Response:
    """One HTTP request, sent again with the other key if the first is refused."""
    key = keys.current
    resp = await send(key)
    if resp.status_code in REFUSED and (other := keys.after_refusal(key, resp.status_code)):
        resp = await send(other)
    return resp


class _TwoKeys:
    """Shared by both websocket services: a handshake refused with 401-429 is tried again."""

    keys: SpeechKeys
    _api_key: str

    def _move(self, reason: object) -> bool:
        other = self.keys.after_refusal(self._api_key, reason)
        if other is None or other == self._api_key:
            return False
        self._api_key = other
        return True

    async def _websocket_connect(self, uri: str, **kwargs: Any):
        # Another service may have found out first. Every connection starts on the key in use.
        self._api_key = self.keys.current
        try:
            return await super()._websocket_connect(uri, **self._with_key(kwargs))
        except InvalidStatus as exc:
            status = exc.response.status_code
            if status not in REFUSED or not self._move(status):
                raise
        return await super()._websocket_connect(uri, **self._with_key(kwargs))

    def _with_key(self, kwargs: dict[str, Any]) -> dict[str, Any]:
        names = kwargs.get("additional_headers") or {}
        return {**kwargs, "additional_headers": dict.fromkeys(names, self._api_key)}


class TwoKeySTT(_TwoKeys, SarvamRealtimeSTTService):
    """Speech-to-text. Sarvam accepts the connection, sends one fatal error and closes it; the
    receive loop then connects again at once, with the other key."""

    def __init__(self, keys: SpeechKeys, **kwargs: Any) -> None:
        super().__init__(api_key=keys.current, **kwargs)
        self.keys = keys

    async def _handle_error(self, message: dict[str, Any]) -> None:
        status = message.get("status_code")
        if message.get("is_fatal") and status in REFUSED and self._move(status):
            return
        await super()._handle_error(message)


class _Watched:
    """The websocket, ending its messages where the key is refused."""

    def __init__(self, ws: Any, refused: Callable[[str | bytes], bool]) -> None:
        self._ws, self._refused = ws, refused
        self.send = ws.send

    async def __aiter__(self) -> AsyncIterator[str | bytes]:
        async for message in self._ws:
            if self._refused(message):
                return  # the receive loop connects again
            yield message


class TwoKeyTTS(_TwoKeys, SarvamTTSService):
    """Text-to-speech. The refusal comes as an error message, often after the first sentence was
    sent, so text that has not been heard yet is sent again on the new connection."""

    def __init__(self, keys: SpeechKeys, **kwargs: Any) -> None:
        super().__init__(api_key=keys.current, **kwargs)
        self.keys = keys
        self._unspoken: list[str] = []
        self._send_again = False
        self._connecting = asyncio.Lock()
        self._opened: tuple[str, dict[str, Any]] = ("", {})

    def _get_websocket(self) -> Any:
        return _Watched(super()._get_websocket(), self._is_refusal)

    def _is_refusal(self, message: str | bytes) -> bool:
        if not isinstance(message, str):
            return False
        msg = json.loads(message)
        if msg.get("type") != "error":
            if msg.get("type") in ("audio", "event"):
                self._unspoken.clear()
            return False
        status = (msg.get("data") or {}).get("code")
        self._send_again = status in REFUSED and self._move(status)
        return self._send_again

    async def _websocket_connect(self, uri: str, **kwargs: Any):
        self._opened = (uri, kwargs)
        return await super()._websocket_connect(uri, **kwargs)

    async def _send_config(self) -> None:
        # Sarvam hangs up right after a refusal, sometimes before our settings are sent. The
        # refusal is then still unread, and nothing would read it.
        ws = self._websocket
        if ws is not None and ws.state is not State.OPEN and await self._hung_up_on(ws):
            uri, kwargs = self._opened
            self._websocket = await self._websocket_connect(uri, **kwargs)
        await super()._send_config()

    async def _hung_up_on(self, ws: Any) -> bool:
        try:
            while not self._is_refusal(await asyncio.wait_for(ws.recv(), 1)):
                pass
        except (ConnectionClosed, TimeoutError):
            return False
        return True

    async def _send_text(self, text: str) -> None:
        self._unspoken.append(text)
        await super()._send_text(text)

    async def _handle_interruption(self, *args: Any, **kwargs: Any) -> None:
        self._unspoken.clear()  # the caller spoke over it
        await super()._handle_interruption(*args, **kwargs)

    async def _close_connection_contexts(self) -> None:
        # A new connection normally ends the sentence that was open. Ours is sent again.
        if not (self._send_again and self._unspoken):
            await super()._close_connection_contexts()

    async def _connect_websocket(self) -> None:
        async with self._connecting:  # a new sentence and the receive loop may both want one
            await super()._connect_websocket()
            if self._send_again and self._websocket:
                self._send_again = False
                waiting, self._unspoken = self._unspoken, []
                for text in waiting:
                    await self._send_text(text)
                if waiting:
                    await self.flush_audio()
