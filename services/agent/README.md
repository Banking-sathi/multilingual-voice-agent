# Agent service

The voice side: the Plivo endpoints, the Pipecat pipeline, the speech and LLM services, and our own pipeline processors. It holds no database credentials; its only route to data is the bank service's tool endpoints.

Design: [architecture.md](../../docs/design/architecture.md), [conversation-design.md](../../docs/design/conversation-design.md). API notes and a current code skeleton: [orchestration-pipecat.md](../../docs/research/orchestration-pipecat.md).

## Modules

Paths are inside `src/aus_agent/`.

| Module | Responsibility |
| --- | --- |
| `server.py` | FastAPI app and entry point (`uv run poe agent`) |
| `bot.py` | Runs a voice call on a given transport: phone or browser |
| `voice/call.py` | One voice call: session, tool handlers, the Pipecat pipeline and its lifecycle |
| `voice/` | Also turn-taking, hearing the language, pronunciation, thinking sounds and cost per call |
| `brain/` | The agent without audio: prompt, LLM client and turn loop. Used by the text chat and the evals |
| `processors/` | Keypad routing, input redaction, checks before speech, text shaping for the voice |
| `safety/` | Redaction, figures that must match the bank, and false claims, in all ten languages |
| `services.py` | Speech and LLM service construction |
| `speech_keys.py` | The Sarvam key in use, and the backup that takes over when it is refused |
| `tools.py` | Tool definitions the LLM sees |
| `bank_client.py` | HTTP client for the bank service, the agent's only route to bank data |
| `language.py` | Reply-language tracker |
| `heard_names.py`, `hints.py` | Put misheard product names right; short notes for turns that are easily misread |
| `prompts/system.md` | The system prompt |
| `telemetry.py` | Per-turn stage timings |

## Settings to get right

- Plivo XML: `bidirectional="true"`, `keepCallAlive="true"`, `contentType="audio/x-mulaw;rate=8000"`, followed by a `<Wait>`.
- `PlivoFrameSerializer` with `auto_hang_up=False`; hang up explicitly; for transfers call the Transfer API before closing the stream.
- `SarvamRealtimeSTTService` with `sample_rate=8000` and `endpointing="vad"` on the constructor; `model`, `mode="codemix"` and `stream_type="fast"` in `Settings`.
- `SarvamTTSService` with `sample_rate=8000` on the constructor; `model="bulbul:v4-flash"` and `min_buffer_size=30` in `Settings`.
- Our own start and stop strategies in `voice/turns.py`, built on Pipecat's: "haan" and "hmm" do not stop the agent, and an unfinished sentence gets longer.
- State-changing tool handlers: `cancel_on_interruption=False` with a timeout.
- `PipelineWorker(processor_unusable_policy=ProcessorUnusablePolicy.CONTINUE)`. With `END` a refused key cut the call without a word; now the agent says sorry first (`_service_gone`).
