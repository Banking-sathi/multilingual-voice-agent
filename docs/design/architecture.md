# Architecture

How a phone call becomes a controlled banking interaction. For why each component was picked, see [decisions.md](../plan/decisions.md); for the rules the control layer enforces, see [control-layer.md](control-layer.md).

## Components

```mermaid
flowchart TB
  caller([Caller's phone]) -- "PSTN" --> plivo[Plivo India number<br/>mu-law 8 kHz stream + keypad events]
  browser([Browser call<br/>backup channel]) -.-> plivo
  plivo -- "Answer URL: caller number, call ID" --> agent
  plivo <-- "WebSocket audio" --> agent

  subgraph agent["Agent service (Pipecat, Python)"]
    direction LR
    stt[Speech to text<br/>Sarvam Saaras v4] --> red[Input redaction] --> llm[LLM<br/>tool calling]
    llm --> guard[Pre-speech checks] --> norm[Number and script<br/>normaliser] --> tts[Text to speech<br/>Sarvam Bulbul v4 Flash]
    dtmf[Keypad router]
  end

  subgraph bank["Bank service (FastAPI)"]
    direction TB
    gw[Control layer<br/>sessions, policy, confirmation, masking]
    core[Mock AU Core Banking<br/>SIMULATED]
    kb[Knowledge service<br/>rates table + approved passages]
    gw --> core
  end

  llm -- "tool calls" --> gw
  llm -- "tool calls" --> kb
  dtmf -- "digits, never via LLM" --> gw
  gw --> pg[(PostgreSQL<br/>bank data, control state,<br/>audit log, interactions)]
  agent -- "turn events, latency" --> pg
  gw -- "transfer request" --> plivo
  plivo -- "transferred call" --> human([Human agent's phone])

  console[Ops console<br/>live call, agent desk, analytics] --> pg
  worker[Post-call worker<br/>summary, intents, friction] --> pg
  evals[Eval harness<br/>text and audio modes] --> agent
```

Four deployable pieces: the **agent service**, the **bank service**, the **console**, and **PostgreSQL**. The eval harness and post-call worker are scripts that run against them.

## Stack

| Layer | Pick | Backup | Status |
| --- | --- | --- | --- |
| Orchestration | Pipecat 1.18 (Python 3.12) | LiveKit Agents 1.9 | Confirmed by research |
| Phone line | Plivo India number, bidirectional mu-law 8 kHz stream | Exotel Voicebot applet (start KYC on day 1) | Confirmed |
| Speech to text | Sarvam `saaras:v4` realtime, `mode="codemix"` | Deepgram `flux-general-multi` | In use; results in the [evaluation report](../../evals/reports/benchmark-report.md) |
| LLM | OpenAI GPT-5.6 Luna (reasoning none); Phase 4 text evals compare it with Gemini 3.6 Flash | Gemini, used only if `LLM_FALLBACK` is set; off on the demo server | Decision 50 |
| Text to speech | Sarvam `bulbul:v4-flash`, the banking voice Simran | Cartesia `sonic-3.6` | In use |
| Post-call analysis and eval judge | A larger OpenAI or Gemini model, chosen in Phase 7 | The other vendor | Off the live path |
| Bank and control layer | FastAPI + Supabase PostgreSQL (Mumbai), via the session pooler | In-memory stores for unit tests | — |
| Console | React single-page app served by the bank service | — | Low-stakes choice |
| Hosting | One EC2 instance in AWS ap-south-1 (Mumbai), systemd services behind Nginx, no Docker | Pipecat Cloud `ap-south` for the agent | — |

## Call lifecycle

```mermaid
sequenceDiagram
  participant P as Plivo
  participant A as Agent service
  participant G as Control layer
  P->>A: Answer URL (CallUUID, From, To)
  A->>G: session.start(call id, caller number)
  G-->>A: session at L0 or L1, preferred language if known
  A-->>P: Stream XML (bidirectional, mu-law 8 kHz, keepCallAlive)
  P->>A: WebSocket opens (call id, stream id)
  A->>P: Greeting audio: AI disclosure, language invitation
  loop Each turn
    P->>A: Caller audio
    A->>A: Transcript, LLM, checks
    A->>G: Tool call (if needed)
    G-->>A: Result envelope
    A->>P: Agent audio
  end
  A->>G: session.end(disposition)
  A->>P: Hang up, or transfer first then close the stream
```

Details that research showed are easy to get wrong:

- **Caller number.** Plivo's stream `start` event carries no phone number. The Answer URL handler stores `CallUUID → From` and the WebSocket handler looks it up. The number goes to the control layer directly; the LLM is only told whether the caller was recognised.
- **Sample rates.** Plivo, Pipecat and Sarvam are all set to 8 kHz explicitly. Sarvam text-to-speech defaults to 24 kHz and ignores the pipeline setting, so it takes `sample_rate=8000` on its constructor.
- **Hang-up versus transfer.** Pipecat's Plivo serializer hangs up the call when the pipeline ends. We set `auto_hang_up=False`, hang up explicitly on normal endings, and for a transfer call Plivo's Transfer API first and close the stream second.
- **Answer XML** ends with a `<Wait>` so a transferred or orphaned call never runs off the end of its instructions.
- **Webhook security.** The answer, transfer and dial-status URLs check Plivo's V3 signature (`X-Plivo-Signature-V3`, HMAC-SHA256 over `PUBLIC_BASE_URL` plus the path, query and form, checked against the SDK's own test vectors) and answer 403 without it. The audio WebSocket checks the signature when Plivo sends one, accepts only a call that the Answer URL has just answered, and takes at most five phone calls at a time.

## Inside the agent service

Pipeline order, with our own processors in bold:

`phone audio in` → **keypad router** → `speech to text` → **input redaction** → `user turn aggregator` → `LLM` → **pre-speech checks** → **number and script normaliser** → `text to speech` → `phone audio out` → `assistant aggregator`

| Processor | Job |
| --- | --- |
| **Keypad router** | While the control layer is expecting keypad input, digits go to it and nowhere else. Otherwise a keypress such as 1 or 2 during a confirmation becomes a confirmation signal. |
| **Input redaction** | Removes spoken OTP, PIN, CVV and long card-number digits from the transcript before the LLM and the logs see it. |
| **Pre-speech checks** | The four checks in [control-layer.md](control-layer.md): grounded numbers, no unearned success claim, no long digit strings, no secrets. |
| **Number and script normaliser** | Turns "ending 4821" into spaced digits, and applies any amount or date formatting the voice does not handle well on its own. |

Observers record per-stage timings for every turn and write them to the interaction record.

### One agent, two tool sets

Callers jump between topics: a rate question, then a balance, then a card block. A rigid step-by-step flow would fight that, so there is one conversational agent with one system prompt. What changes is the tool list:

| Stage | Tools the LLM can see |
| --- | --- |
| **Public** (L0, L1) | `get_rate`, `search_knowledge`, `start_verification`, `submit_verification`, `transfer_to_human`, `end_call` |
| **Verified** (L2, L3) | All of the above plus the seven data tools, `prepare_card_action`, `confirm_card_action`, `request_step_up` |

The swap happens once, when verification passes. Hiding tools improves accuracy; the control layer still checks every call, because visibility is not a security control. Pipecat Flows (now `pipecat.flows`) was considered and is the fallback if the single prompt proves unreliable.

Tool handlers that change bank state are registered so that a caller interruption does not cancel them mid-flight (`cancel_on_interruption=False` with a timeout).

### Turn-taking

The values in use (`services.py`, `voice/call.py` and `voice/turns.py`):

| Setting | Value | Why |
| --- | --- | --- |
| End of speech | Sarvam server-side detection, `silence_duration_ms=400`, `min_speech_duration_ms=200`, `threshold=0.7` | Sarvam's default is 1000 ms, which alone would break the latency target. These apply at connect time only. |
| Turn stop | `PatientExternalStopStrategy(timeout=0.3, wait_for_transcript=True)`, with our own voice detection as a fallback | Lets the speech model decide, then waits for the final text. An unfinished sentence gets a little longer |
| Barge-in | Two real words or one stop word (`BackchannelAwareStartStrategy`), or 0.8 s of speech | "Haan" or "achha" alone does not cut the agent off |
| Greeting | Caller muted until the first agent sentence completes | Line noise at pickup does not interrupt the disclosure |
| Read-back | Caller muted for the duration of the read-back | Consent must follow a sentence the caller actually heard. Muting is used because a known Pipecat bug lets Plivo's `clearAudio` cut "uninterruptible" speech. |
| Silence | 15 s, up to two gentle prompts, then a polite close | A silent line does not stay open |
| Noise | Test Plivo `noiseCancellation` and Krisp on our own clips before enabling either | Vendor data shows noise filters can hurt single-speaker audio |

If server-side detection cuts callers off while they read out numbers, the fallback is manual endpointing with Silero and Smart Turn v3.2, which supports Hindi.

### Language handling

- Speech to text runs with `mode="codemix"`, so Hinglish comes out with Hindi in Devanagari and English in Latin script.
- A small language tracker in code decides the reply language. It switches only on a substantive utterance in another language or an explicit request, never on a single borrowed word.
- A caller who simply speaks one of the seven preview languages is moved to it without asking (decision 136). While they talk, up to four short pieces of their audio go to Sarvam's one-shot speech-to-text, which names the language and how sure it is. The call moves only at 0.9 or more and, for Marathi, Punjabi and Gujarati, only when the line has an everyday word that Hindi does not have. Keypad entry, read-backs and the answers to them are never checked. `LANGUAGE_DETECTION=false` turns this off.
- The bank's sentences and the agent's fixed lines are written out in all seven languages (decision 135). Machine translation is only for what is left, such as an English sentence from the LLM on a Tamil call.
- In a preview language, naming another language is enough to switch, because speech-to-text often rewrites the caller's Hindi into that language. Each reply is checked against the call's language before it is spoken (decision 109).
- The LLM writes Hindi in Devanagari, English in Latin script and every number in digits. Sarvam's voices lose quality on romanised Hindi.
- The reply language sets the voice's language code. English, Hindi and Hinglish are the benchmarked tier; the seven others are a preview.

## Knowledge answers

Two paths, both through the bank service ([knowledge-base.md](knowledge-base.md)):

- **Rates and charges** come from a structured table through `get_rate`, so a quoted figure can be checked against the tool result for that turn.
- **Everything else** comes from approved passages. Whether they sit in the cached system prompt or behind `search_knowledge` is decided by measurement once we have the documents.

## Latency budget

Time from the caller's last word to the agent's first sound, on a direct-answer turn:

| Stage | Budget | Lever |
| --- | --- | --- |
| End-of-speech detection | 400–500 ms | Silence window; the largest single slice |
| Final transcript | 100–150 ms | `stream_type="fast"` |
| LLM first token | about 550 ms | Thinking off, prompt caching, stable tool list, one early request while the greeting plays (decision 146) |
| First sentence ready | 100–200 ms | Replies open with a short clause |
| Voice first audio | about 250 ms | Persistent socket, `min_buffer_size=30` |
| Phone network | 100–150 ms | Everything in Mumbai |
| **Total** | **about 1.5–1.8 s** | **Target: p50 ≤ 1.5 s, p95 ≤ 2.5 s** |

This is slower than the v1 plan's 1.1–1.5 s because that plan assumed a 250–400 ms silence window that Sarvam does not recommend for phone lines. None of the LLM figures were measured from Mumbai, so the first real measurement on day 2 replaces this table.

Turns that need a tool add a second LLM pass (about 600 ms) plus the bank call (under 50 ms). If the answer has not started 1.2 s after the lookup began, code plays a short acknowledgement such as "जी, एक second" (decision 114). Fillers never imply that something succeeded.

Before that, a thinking sound may fill the silence: a "हम्म", "अच्छा" or "okay" in the agent's own voice, 0.1 s after the caller's turn ends (decision 142, `voice/thinking.py`). The clips are files in `voice/sounds/<voice>/`, sent straight to the line. The pipeline does not treat them as speech, so read-backs, the silence timer, the measured reply time and the LLM's context are unaffected. If the caller's microphone returns the sound, its transcript is dropped.

For the simplest questions there is no second pass: the bank writes the whole sentence and the agent speaks it (decision 103). Since 26 December this covers card charges, card overviews, "tell me more" about a card and fixed deposit rates too (decisions 141 and 144).

## Failure handling

| Failure | Behaviour |
| --- | --- |
| LLM errors or stalls | If `LLM_FALLBACK` is set, the call moves to the second LLM (`LLMSwitcher`). It is not set on the demo server |
| Speech to text or text to speech drops | If Sarvam refuses the first key, a second key takes over (decision 192). There is no second speech vendor, so calls fail if Sarvam is down |
| Bank service slow or down | Tool returns `unavailable`; the agent says so, offers a retry or a transfer, and claims nothing |
| Agent process dies mid-call | Plivo's `<Wait>` and stream status callback route the caller to a human queue |
| Caller goes silent | One prompt, then a polite close with disposition `abandoned` |

A fault-injection switch in the mock bank (delay, error, timeout) lets us demonstrate and test the "unavailable service" behaviour the brief asks for.

## Channels

| Channel | Use | Notes |
| --- | --- | --- |
| Phone call to the Plivo number | Primary, and the stage demo | The mobile network avoids venue Wi-Fi |
| Plivo Browser SDK call into the same Plivo application | Faithful backup | Same 8 kHz pipeline, transfer and keypad; needs a day-1 check that `<Stream>` works for browser-originated calls |
| Pipecat's built-in browser client (SmallWebRTC) | Development, and last resort if Plivo is down | Wideband audio, so not a true copy of the phone experience |

The bot is written once against a transport-neutral entry point, so the same code serves the Plivo WebSocket, the development browser client and Pipecat's eval runner.

## Deployment

- **Production-like:** one AWS ap-south-1 instance runs the agent and the bank as systemd services behind Nginx, which handles TLS. The database is Supabase. GitHub Actions deploys it: see [infra/deploy](../../infra/deploy/README.md). Plivo webhooks use the Mumbai origin (`#er=mumbai`).
- **Development:** both services run on a laptop through `uv run poe`, with ngrok exposing the Answer URL and WebSocket to Plivo.
- **Concurrency:** one process with a task per call is enough for the hackathon. The scale story for the pitch is one agent container per N calls behind a load balancer, with the bank service and database scaled separately.
- **Data location:** Plivo anchors Indian calls in Mumbai, and Sarvam runs on Azure Central India. GPT-5.6 Luna has an India-only Bedrock profile, which matters for production and is worth stating in the pitch.

## Cost per call

Estimate for a 3-minute call, list prices as of December 2026:

| Item | Assumption | Cost |
| --- | --- | --- |
| Speech to text | 3 min × ₹0.49 | ₹1.47 |
| Text to speech | about 1,500 characters × ₹2 per 1,000 | ₹3.00 |
| LLM | about 12 requests, mostly cached input, about 700 output tokens | about ₹0.20 |
| Phone line | 3 min × ₹0.38 | ₹1.14 |
| **Total** | | **about ₹5.80, roughly ₹2 a minute** |

This was the design estimate. From six phone calls, 25 to 27 December 2026, we now estimate ₹6.77 a call, or ₹2.26 a minute, at standard prices ([decisions.md](../plan/decisions.md), row 168).

Text to speech is about half the bill, so short answers save money as well as time. A transferred call adds an outbound leg at ₹0.38 a minute. Measured averages are in the [evaluation report](../../evals/reports/benchmark-report.md); each call record holds its own estimate.
