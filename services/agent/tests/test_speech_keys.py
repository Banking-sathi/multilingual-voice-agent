"""A refused Sarvam key: every speech service goes on with the backup (decision 192)."""

import asyncio
import base64
import json

import httpx
import pytest
from pipecat.frames.frames import EndFrame, TTSAudioRawFrame, TTSSpeakFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.frame_processor import FrameProcessor
from pipecat.workers.runner import WorkerRunner
from pydantic import SecretStr
from websockets.asyncio.server import serve

from aus_agent.config import AgentSettings
from aus_agent.language import ReplyLanguage
from aus_agent.services import make_stt, make_tts
from aus_agent.speech_keys import SpeechKeys, speech_keys
from aus_agent.translate import Translator
from aus_agent.voice.ear import SpeechCheck

NO_CREDIT = {"message": "Credits exhausted.", "code": 402}


def settings(main: str, backup: str) -> AgentSettings:
    return AgentSettings(
        _env_file=None, sarvam_api_key=SecretStr(main), sarvam_api_key_backup=SecretStr(backup)
    )


def test_the_backup_takes_over_and_stays():
    keys = SpeechKeys("main", "backup")
    assert keys.after_refusal("main", 402) == "backup"
    assert keys.current == "backup"
    # Another service that was still on the main key moves too, without a second change.
    assert keys.after_refusal("main", 402) == "backup"
    # Both refused: no going round in circles.
    assert keys.after_refusal("backup", 402) is None
    assert keys.current == "backup"


@pytest.mark.parametrize("backup", ["", "main"])
def test_without_a_second_key_nothing_changes(backup):
    keys = SpeechKeys("main", backup)
    assert keys.after_refusal("main", 402) is None
    assert keys.current == "main"


def test_the_next_call_starts_on_the_key_that_works():
    speech_keys(settings("a1", "b1")).after_refusal("a1", 402)
    assert speech_keys(settings("a1", "b1")).current == "b1"
    assert make_stt(settings("a1", "b1"))._api_key == "b1"
    assert make_tts(settings("a1", "b1"))._api_key == "b1"


def one_shot(used: list[str], good: dict) -> httpx.AsyncClient:
    def answer(request: httpx.Request) -> httpx.Response:
        used.append(request.headers["api-subscription-key"])
        return httpx.Response(402 if used[-1] == "main" else 200, json=good)

    return httpx.AsyncClient(transport=httpx.MockTransport(answer))


async def test_the_language_check_and_translation_ask_again():
    used: list[str] = []
    heard = {"language_code": "ta-IN", "language_probability": 1.0, "transcript": "வணக்கம்"}
    check = SpeechCheck("main", "m", one_shot(used, heard), keys=SpeechKeys("main", "backup"))
    assert (await check.hear(b"\0\0" * 800, 8000)).code == "ta-IN"
    assert used == ["main", "backup"]

    used.clear()
    client = one_shot(used, {"translated_text": "உங்கள் அட்டை"})
    translator = Translator("main", client=client, keys=SpeechKeys("main", "backup"))
    assert await translator.to("Something we never wrote.", ReplyLanguage("ta-IN")) == "உங்கள் அட்டை"
    assert used == ["main", "backup"]


class Sound(FrameProcessor):
    def __init__(self) -> None:
        super().__init__()
        self.audio = b""
        self.arrived = asyncio.Event()

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, TTSAudioRawFrame):
            self.audio += frame.audio
            self.arrived.set()
        await self.push_frame(frame, direction)


@pytest.mark.parametrize("when", ["at once", "after the text", "handshake", "hung up"])
async def test_the_first_sentence_is_still_spoken(when):
    said: dict[str, list[str]] = {"main-" + when: [], "backup-" + when: []}
    main, backup = said

    async def sarvam(ws):
        key = ws.request.headers["api-subscription-key"]
        if key == main and when in ("at once", "hung up"):
            await ws.send(json.dumps({"type": "error", "data": NO_CREDIT}))
            if when == "hung up":
                return
        async for raw in ws:
            msg = json.loads(raw)
            if msg["type"] != "text":
                continue
            said[key].append(msg["data"]["text"])
            if key == main:
                await ws.send(json.dumps({"type": "error", "data": NO_CREDIT}))
            else:
                sound = base64.b64encode(b"\1\0" * 800).decode()
                await ws.send(json.dumps({"type": "audio", "data": {"audio": sound}}))

    def gate(connection, request):
        if when == "handshake" and request.headers["api-subscription-key"] == main:
            return connection.respond(403, "no")

    async with serve(sarvam, "127.0.0.1", 0, process_request=gate) as server:
        tts = make_tts(settings(main, backup))
        tts._websocket_url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        send_settings = tts._send_config

        async def late() -> None:  # Sarvam has hung up before our settings go out
            await asyncio.sleep(0.1 if tts._api_key == main else 0)
            await send_settings()

        if when == "hung up":
            tts._send_config = late
        sound = Sound()
        worker = PipelineWorker(
            Pipeline([tts, sound]), params=PipelineParams(audio_out_sample_rate=8000)
        )
        runner = WorkerRunner(handle_sigint=False)
        await runner.add_workers(worker)
        running = asyncio.create_task(runner.run())
        await worker.queue_frame(TTSSpeakFrame("Your balance is ready."))
        try:
            await asyncio.wait_for(sound.arrived.wait(), 5)
        finally:
            await worker.queue_frame(EndFrame())
            await asyncio.wait_for(running, 10)
    assert len(said[backup]) == 1  # once, not twice
    assert sound.audio
    assert tts._api_key == backup


async def test_listening_goes_on_with_the_backup():
    keys_seen: list[str] = []
    begun = asyncio.Event()

    async def sarvam(ws):
        keys_seen.append(ws.request.headers["api-subscription-key"])
        if keys_seen[-1] == "main-stt":
            refusal = {"event": "error", "code": "quota_exceeded", "is_fatal": True}
            await ws.send(json.dumps({**refusal, "status_code": 402, "message": "no credit"}))
            await ws.close(1003, "no credit")
            return
        await ws.send(json.dumps({"event": "session.begin", "session_id": "s"}))
        begun.set()
        async for _ in ws:
            pass

    async with serve(sarvam, "127.0.0.1", 0) as server:
        stt = make_stt(settings("main-stt", "backup-stt"))
        stt._base_url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        worker = PipelineWorker(Pipeline([stt]), params=PipelineParams(audio_in_sample_rate=8000))
        runner = WorkerRunner(handle_sigint=False)
        await runner.add_workers(worker)
        running = asyncio.create_task(runner.run())
        try:
            await asyncio.wait_for(begun.wait(), 5)
            assert stt.is_usable
        finally:
            await worker.queue_frame(EndFrame())
            await asyncio.wait_for(running, 10)
    assert keys_seen == ["main-stt", "backup-stt"]
