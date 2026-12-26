"""Make the agent's thinking sounds (services/agent/src/aus_agent/voice/thinking.py).

    uv run python scripts/thinking_sounds.py takes FOLDER    # several takes of every sound
    uv run python scripts/thinking_sounds.py keep FILE NAME  # trim, level and install one take

The voice says a short word differently each time, and now and then adds a syllable or ends it
like a question. So: make takes, listen to them, keep the good ones. `keep takes/hmm-3.wav hmm-1`
installs a take as `hmm-1.wav`; `hmm-2.wav` is a second "hmm". To drop a sound, delete its file.
All the takes together cost about 300 characters of text-to-speech.
"""

import asyncio
import base64
import io
import sys
import warnings
import wave
from pathlib import Path

import httpx

from aus_agent.config import get_settings
from aus_agent.language import ReplyLanguage
from aus_agent.services import voice_for
from aus_agent.voice.thinking import FOLDER, RATE

with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    import audioop  # in the standard library until Python 3.13

# What is sent to the voice service. "..." draws a word out; "।" and "." let it fall.
WORDS = {
    "hmm": ("हम्म...", "Hmmm..."),
    "achha": ("अच्छा।", "अच्छा, "),
    "okay": ("Okay...", "Okay, "),
    "haan": ("हाँ, ", "हाँ..."),
    "ji": ("जी...", "जी, "),
    "ek-second": ("एक second।", "एक second, "),
    "one-second": ("One second, ", "One second..."),
    "let-me-see": ("Let me see, ", "Let me see."),
}
TAKES = 3
WINDOW = RATE // 100 * 2  # bytes in 10 ms
CHUNK = RATE // 25 * 2  # bytes in 40 ms: the line plays whole ones only
QUIET_AFTER = 2 * CHUNK  # a small gap before an answer that is already waiting
# Loudness. A thought is said a little softer than an answer (about 6500 in this voice). A hum
# sits where a phone line is weakest, so it is kept as loud as the voice made it.
LEVEL, HUM_LEVEL = 4900, 8000


async def make_takes(folder: Path) -> None:
    s = get_settings()
    headers = {"api-subscription-key": s.sarvam_api_key.get_secret_value()}
    voice = voice_for(s, ReplyLanguage.HINGLISH)
    limit = asyncio.Semaphore(6)

    async with httpx.AsyncClient(timeout=60, headers=headers) as client:

        async def one(name: str, text: str, pace: float, number: int) -> None:
            body = {
                "text": text, "target_language_code": "hi-IN", "model": s.sarvam_tts_model,
                "speaker": voice, "speech_sample_rate": RATE, "pace": pace,
            }  # fmt: skip
            async with limit:
                reply = await client.post("https://api.sarvam.ai/text-to-speech", json=body)
            reply.raise_for_status()
            (folder / f"{name}-{number}.wav").write_bytes(
                base64.b64decode(reply.json()["audios"][0])
            )

        jobs = []
        for name, texts in WORDS.items():
            wanted = [(text, pace) for text in texts for pace in (0.9, 1.0)] * TAKES
            jobs += [one(name, *w, number) for number, w in enumerate(wanted, 1)]
        await asyncio.gather(*jobs)
    print(f"{len(jobs)} takes in {folder}: listen, then keep the good ones")


def finished(audio: bytes, level: int) -> bytes:
    """Silence cut off both ends, loudness set, soft edges, whole chunks."""
    windows = [audio[i : i + WINDOW] for i in range(0, len(audio) - WINDOW, WINDOW)]
    loud = [audioop.rms(w, 2) for w in windows]
    heard = [i for i, r in enumerate(loud) if r > max(80, max(loud) * 0.04)]
    audio = audio[max(0, heard[0] - 1) * WINDOW : (heard[-1] + 2) * WINDOW]
    gain = min(level / audioop.rms(audio, 2), 30000 / audioop.max(audio, 2))
    audio = audioop.mul(audio, 2, gain)
    steps = [audio[i : i + WINDOW // 2] for i in range(0, len(audio), WINDOW // 2)]  # 5 ms
    steps[0] = audioop.mul(steps[0], 2, 0.4)
    for back in range(1, 7):
        steps[-back] = audioop.mul(steps[-back], 2, back / 7)
    audio = b"".join(steps) + bytes(QUIET_AFTER)
    return audio + bytes(-len(audio) % CHUNK)


def keep(take: Path, name: str) -> None:
    with wave.open(io.BytesIO(take.read_bytes())) as clip:
        if (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) != (RATE, 1, 2):
            raise SystemExit(f"{take} is not {RATE} Hz 16-bit mono")
        audio = clip.readframes(clip.getnframes())
    audio = finished(audio, HUM_LEVEL if name.startswith("hmm") else LEVEL)
    folder = FOLDER / voice_for(get_settings(), ReplyLanguage.HINGLISH)
    folder.mkdir(parents=True, exist_ok=True)
    with wave.open(str(folder / f"{name}.wav"), "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(RATE)
        clip.writeframes(audio)
    print(f"{name}.wav: {(len(audio) - QUIET_AFTER) / 2 / RATE:.2f} s")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["takes", folder]:
            Path(folder).mkdir(parents=True, exist_ok=True)
            asyncio.run(make_takes(Path(folder)))
        case ["keep", take, name]:
            keep(Path(take), name)
        case _:
            print(__doc__)
