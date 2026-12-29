"""One voice call: session, tool handlers, the Pipecat pipeline and its lifecycle.

Shares the text agent's prompt, tool schemas, safety checks and language tracker. Differences
that come from audio:
- Server-written sentences (`say`) are spoken by code straight to text-to-speech, verbatim;
  the LLM is told they were already spoken.
- A read-back counts as completed only when it finished playing (SpeechMonitor), and the caller
  is muted while it plays.
- Keypad digits go to the bank from the KeypadRouter, never to the LLM.
"""

import asyncio
import time
from typing import Any

from loguru import logger
from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import (
    EndFrame,
    FunctionCallResultProperties,
    LLMMessagesAppendFrame,
    LLMRunFrame,
    LLMSetToolsFrame,
    OutputAudioRawFrame,
    TTSSpeakFrame,
)
from pipecat.observers.user_bot_latency_observer import UserBotLatencyObserver
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker, ProcessorUnusablePolicy
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.processors.frame_processor import FrameProcessor
from pipecat.services.llm_service import FunctionCallParams, LLMService
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.settings import ServiceSettings
from pipecat.services.stt_service import STTService
from pipecat.transports.base_transport import BaseTransport
from pipecat.turns.empty_user_turn import EmptyUserTurnConfig
from pipecat.turns.user_mute import FunctionCallUserMuteStrategy
from pipecat.turns.user_turn_strategies import (
    StrategyMode,
    UserTurnStrategies,
    UserTurnStrategiesParams,
)

from aus_agent.bank_client import BankClient
from aus_agent.brain.agent import (
    GREETING,
    KEYPAD_OVER,
    ONE_AT_A_TIME,
    STEP_UP_NOTE,
    STRAY_KEYS_NOTE,
    VERIFIED_NOTE,
    bank_answer,
    repair_note,
)
from aus_agent.brain.agent import is_readback as _is_readback
from aus_agent.brain.prompt import call_note, content_guard
from aus_agent.clarity import ASKED_ALREADY_NOTE, NOT_HEARD
from aus_agent.config import AgentSettings
from aus_agent.hints import hints
from aus_agent.language import (
    LanguageTracker,
    ReplyLanguage,
    asks_to_wait,
    from_preference,
    has_more_to_say,
    is_preview,
    says_goodbye,
    speech_code,
    voice_code,
)
from aus_agent.pace import NOTES as PACE_NOTES
from aus_agent.pace import SLOW, pace_request
from aus_agent.promises import PROMISE_NOTE
from aus_agent.safety.grounding import normalise, repeats
from aus_agent.safety.redaction import Redaction
from aus_agent.services import (
    PHONE_SAMPLE_RATE,
    make_llm,
    make_stt,
    make_tts,
    stt_switch,
    tts_pace,
    tts_switch,
    voice_for,
)
from aus_agent.tools import SPECS, specs_for_stage
from aus_agent.translate import translator_for
from aus_agent.turn_state import TurnState
from aus_agent.voice.cost import Usage, cost_parts
from aus_agent.voice.ear import LanguageEar
from aus_agent.voice.processors import (
    GOODBYE,
    HANDOVER,
    READBACK,
    InputRedaction,
    KeypadRouter,
    PreSpeechChecks,
    ReadbackMuteStrategy,
    SpeechMonitor,
    fallback_sentence,
)
from aus_agent.voice.thinking import RATE as SOUND_RATE
from aus_agent.voice.thinking import Thinking
from aus_agent.voice.turns import (
    ASSENT,
    BackchannelAwareStartStrategy,
    ListeningAwareVADStartStrategy,
    PatientExternalStopStrategy,
    PatientTimeoutStopStrategy,
    only_listening,
    question_seconds,
    unfinished,
    words_of,
)
from aus_shared.envelope import ResultStatus
from aus_shared.events import CallChannel, Disposition
from aus_shared.formatting import today_in_india
from aus_shared.tools import ToolName, ToolStage

VOICE_NOTE = (
    "This is a live phone call. When a tool result contains `already_spoken`, that exact text "
    "has already been played to the caller: never repeat or rephrase it. After such a result, "
    "say nothing more unless one short follow-up is truly needed."
)
# Short acknowledgements when an answer is slow, used in turn. They never imply success or
# failure.
_FILLERS_HI = ("जी, एक second।", "जी, अभी देख रही हूँ।", "बस एक पल।")
FILLERS = {
    ReplyLanguage.ENGLISH: ("One moment.", "Let me check.", "Just a second."),
    ReplyLanguage.HINDI: _FILLERS_HI,
    ReplyLanguage.HINGLISH: _FILLERS_HI,
}
REOPENED_NOTE = (
    "The caller spoke during the goodbye and has more to ask, so the call continues. Answer what "
    "they say now. Do not mention the goodbye."
)
NOT_OFFERED_NOTE = (
    "The caller is speaking {}, which is not available yet. Say so in one short, simple sentence, "
    "name two or three languages you do speak, and still help with what they asked if you can."
)
EMPTY_REPLY_NOTE = (
    "Your reply was empty, and the caller is waiting. Answer their last words now, in one or two "
    "short sentences."
)
# A silent caller (Pipecat's idle event, 15 s after the agent stops speaking). Twice "are you
# there?", then a polite close. Before, nothing happened: the line stayed open in silence.
IDLE_PROMPTS = 2
IDLE_SECONDS = 15.0
STILL_THERE = {
    ReplyLanguage.ENGLISH: "Are you still there? I'm listening.",
    ReplyLanguage.HINDI: "क्या आप line पर हैं? मैं सुन रही हूँ।",
    ReplyLanguage.HINGLISH: "क्या आप line पर हैं? मैं सुन रही हूँ।",
}
STILL_THERE_KEYPAD = {
    ReplyLanguage.ENGLISH: "Please type the digits on your keypad, then press hash.",
    ReplyLanguage.HINDI: "कृपया अंक keypad पर डालिए, फिर hash दबाइए।",
    ReplyLanguage.HINGLISH: "कृपया अंक keypad पर डालिए, फिर hash दबाइए।",
}
# After the goodbye the line waits a few seconds for one key, as the bank's sample calls do.
# Seconds after a read-back before asking for the answer: normally, when the caller spoke over
# its end, and after any sound (their words are still being transcribed).
ANSWER_WAIT, ANSWER_WAIT_EARLY, ANSWER_WAIT_WORDS = 6.0, 1.5, 2.5
ANSWER_POLL = 0.2
SAY_YES_OR_NO = {
    ReplyLanguage.ENGLISH: "Please say yes or no now, or press 1 for yes and 2 for no.",
    ReplyLanguage.HINDI: "अब हाँ या ना बोलिए, या yes के लिए 1 और no के लिए 2 दबाइए।",
    ReplyLanguage.HINGLISH: "अब हाँ या ना बोलिए, या yes के लिए 1 और no के लिए 2 दबाइए।",
}
CANNOT_ANSWER = {
    ReplyLanguage.ENGLISH: "Sorry, I couldn't get that answer just now. You can ask me again, or "
    "I can connect you to our team.",
    ReplyLanguage.HINDI: "माफ़ कीजिए, मैं यह अभी नहीं बता पाई। आप दोबारा पूछ सकते हैं, या मैं आपको "
    "अपनी team से जोड़ सकती हूँ।",
    ReplyLanguage.HINGLISH: "माफ़ कीजिए, मैं यह अभी नहीं बता पाई। आप दोबारा पूछ सकते हैं, या मैं आपको "
    "अपनी team से जोड़ सकती हूँ।",
}
RATING_THANKS = {
    ReplyLanguage.ENGLISH: "Thank you for your rating. Have a good day!",
    ReplyLanguage.HINDI: "Rating देने के लिए धन्यवाद। आपका दिन शुभ रहे!",
    ReplyLanguage.HINGLISH: "Rating देने के लिए धन्यवाद। आपका दिन शुभ रहे!",
}
VERIFICATION_STARTED_NOTE = (
    "start_verification has been called for you, and its instructions were played to the caller."
)
IDLE_GOODBYE = {
    ReplyLanguage.ENGLISH: "I can't hear anything, so I'll end this call now. Please call again "
    "any time. Have a good day!",
    ReplyLanguage.HINDI: "मुझे आपकी आवाज़ नहीं आ रही, इसलिए मैं यह call अभी समाप्त कर रही हूँ। "
    "आप कभी भी दोबारा call कर सकते हैं। आपका दिन शुभ रहे!",
    ReplyLanguage.HINGLISH: "मुझे आपकी आवाज़ नहीं आ रही, इसलिए मैं यह call अभी समाप्त कर रही हूँ। "
    "आप कभी भी दोबारा call कर सकते हैं। आपका दिन शुभ रहे!",
}
# Something was heard over an answer but no words came of it (noise, a cough): carry on. Pipecat's
# own prompt asked the caller to repeat, and the second time in a row nothing was said for 20 s.
NOTHING_HEARD_NOTE = (
    "A sound interrupted your last reply, but no words were recognised. Say the rest of that "
    "answer again from where it was cut off, in one or two short sentences. Do not mention the "
    "sound and do not greet."
)
NO_WORDS_SECONDS = 3.5  # how long a turn that only had sound is kept open for its words
# A read-back that makes no sound for this long is played once more, then given up.
READBACK_LOST, READBACK_POLL = 6.0, 0.25
KEYPAD_LOST = {
    ReplyLanguage.ENGLISH: "Sorry, that didn't reach me. Please type it once more.",
    ReplyLanguage.HINDI: "माफ़ कीजिए, वह मुझे नहीं मिला। कृपया एक बार फिर type कीजिए।",
    ReplyLanguage.HINGLISH: "माफ़ कीजिए, वह मुझे नहीं मिला। कृपया एक बार फिर type कीजिए।",
}
# A speech or language service has failed for good: say so before the line closes.
LINE_FAILED = {
    ReplyLanguage.ENGLISH: "I'm sorry, this line has a technical problem, so I have to end the "
    "call. Please call again in a few minutes.",
    ReplyLanguage.HINDI: "माफ़ कीजिए, इस line पर एक technical समस्या आ गई है, इसलिए मुझे यह call समाप्त "
    "करनी होगी। कृपया कुछ मिनट बाद फिर call कीजिए।",
    ReplyLanguage.HINGLISH: "माफ़ कीजिए, इस line पर एक technical समस्या आ गई है, इसलिए मुझे यह call "
    "समाप्त करनी होगी। कृपया कुछ मिनट बाद फिर call कीजिए।",
}
HOLD_WAIT = 75.0  # "ek minute rukiye": how long the line stays quiet for them
AFTER_BYE = 0.5  # seconds from the words of the caller's last "bye" to hanging up
# A "haan" over our own question is an answer when it came this close to our stopping. Its words
# arrive about 0.7 s after it was said, and we count as stopped 0.35 s after the last sound.
# For a longer question it is the whole question (voice/turns.py).
YES_WITHIN = 2.0
WORDS_ARRIVE = 1.0  # seconds from a word to its transcript, at most
PIECES_WITHIN = 8.0  # seconds between two pieces of one sentence, at most
FILLER_TOOLS = {
    ToolName.GET_ACCOUNT_BALANCE,
    ToolName.GET_FIXED_DEPOSIT,
    ToolName.GET_LOAN_DETAILS,
    ToolName.GET_CREDIT_CARD,
    ToolName.GET_DEBIT_CARD_STATUS,
    ToolName.GET_RECENT_TRANSACTIONS,
    ToolName.GET_RELATIONSHIP_SUMMARY,
    ToolName.GET_RATE,
    ToolName.SEARCH_KNOWLEDGE,
}
# "One moment" is said only when this many seconds after a lookup began the answer has still not
# started, and never for two lookups in a row. Live call, 25 Dec 2026: it was said on nearly every
# lookup, nine times in one call and three times in seven seconds.
FILLER_AFTER = 1.2
WARM_UP_SECONDS = 6.0  # the early request to the LLM is given up after this
THINK_AFTER = 0.1  # seconds from the end of the caller's turn to a "hmm" (voice/thinking.py)
STATE_CHANGING = {ToolName.CONFIRM_CARD_ACTION, ToolName.TRANSFER_TO_HUMAN}
# Channels with a Plivo line to move on transfer (eval_audio = the Plivo simulator).
PHONE_LINE = {CallChannel.PHONE, CallChannel.EVAL_AUDIO}
# Lines a transfer is handed over on once 'connecting you' has played. On the demo page the
# bank answers with a sentence instead (no desk phone to move a browser call to).
HANDOVER_LINES = PHONE_LINE | {CallChannel.BROWSER}


def schemas(stage: ToolStage) -> ToolsSchema:
    return ToolsSchema(
        standard_tools=[
            FunctionSchema(
                name=s.name.value,
                description=s.description,
                properties=s.properties,
                required=list(s.required),
            )
            for s in specs_for_stage(stage)
        ]
    )


class VoiceCall:
    def __init__(
        self,
        bank: BankClient,
        settings: AgentSettings,
        call_id: str,
        caller_number: str | None,
        channel: CallChannel,
        sample_rate: int = PHONE_SAMPLE_RATE,
    ) -> None:
        self.bank, self.settings = bank, settings
        self.call_id, self.caller_number, self.channel = call_id, caller_number, channel
        self.sample_rate = sample_rate
        self.state = TurnState(call_id=call_id)
        self.lang = LanguageTracker()
        self.guard = content_guard()
        self.guard.add_facts([today_in_india().isoformat()])  # the call note gives today's date
        self.translator = translator_for(settings)
        # Speech settings to send after a language switch (taken by InputRedaction).
        # Speech-to-text only when it changes too: it hears Hindi and English alike.
        self._speech_switch: tuple[ServiceSettings | None, ServiceSettings] | None = None
        self._pace_change: ServiceSettings | None = None  # "please speak slowly", likewise
        self.slow = False
        self._calls_in_reply = 1  # tool calls the LLM made together
        self._filler_task: asyncio.Task | None = None  # "one moment", if the answer is slow
        self._fillers_said = 0
        self._filler_last_time = False  # the lookup before this one had one
        # "Hmm", "अच्छा" while the LLM works (voice/thinking.py).
        hums = settings.thinking_sounds and sample_rate == SOUND_RATE
        self.thinking = Thinking(voice_for(settings, self.lang.current) if hums else "")
        self._line_out: FrameProcessor | None = None
        self._llm: OpenAILLMService | None = None  # sent one request early (see _warm_up)
        self._preparing = False  # a card action is being prepared: one read-back at a time
        self.usage = Usage()
        self._started_at: float | None = None
        self.worker: PipelineWorker | None = None
        self.recognised = False
        self.interaction_id: str | None = None
        self.latencies_ms: list[float] = []
        self._first_words = True
        self._idle_count = 0  # "are you there?" prompts since the caller last spoke
        self._not_heard_asked = False  # "I couldn't hear that" said since their last words
        self.last_key_at = 0.0  # monotonic time of the last keypad press
        self._recoveries = 0  # failed replies since the caller last spoke
        self._answered = False  # something was said to the caller since they last spoke
        self._tools_called_at = 0.0
        self._readback_replayed = False
        self._hold_until = 0.0  # the caller asked us to wait
        self._unanswered: tuple[str, float] | None = None  # said over us, too short to stop us
        self._last_line = ""  # what the agent said last: a question?
        self._line_failed = False
        self._told_not_offered = False
        self._abandoned = False
        self._spoken_this_turn: list[str] = []  # server sentences played since the caller spoke
        # Transcript lines for the console, sent in order by one background task.
        self._turn_queue: asyncio.Queue | None = None
        self._turn_sender: asyncio.Task | None = None
        self._agent_lines: list[str] = []
        self._turn_latency_ms: float | None = None
        self.first_response_ms: float | None = None

    # --- lifecycle -----------------------------------------------------------------
    async def start_session(self) -> None:
        session = await self.bank.start_session(self.call_id, self.caller_number, self.channel)
        self.recognised, self.interaction_id = session.recognised, session.interaction_id
        self._started_at = time.monotonic()
        if (preferred := from_preference(session.preferred_language)) is not None:
            # The customer's record names a preview language: start the call in it.
            self.lang = LanguageTracker(preferred)
            self._use_language()
        logger.info(
            f"Call {self.call_id}: interaction {self.interaction_id}, recognised={self.recognised}"
            f", language {self.lang.current.value}"
        )

    async def end_session(self) -> None:
        disposition = (
            Disposition.TRANSFERRED
            if self.state.transfer_requested
            else Disposition.ABANDONED
            if self._abandoned
            else Disposition.ANSWERED
        )
        await self._close_transcript()
        latency: dict[str, float] = {}
        if self.latencies_ms:
            ordered = sorted(self.latencies_ms)
            latency = {
                "p50_ms": round(ordered[len(ordered) // 2]),
                "p95_ms": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]),
                "max_ms": round(ordered[-1]),
                "turns": len(ordered),
            }
            logger.info(
                f"Call {self.call_id} latency: p50 {latency['p50_ms']:.0f} ms, "
                f"max {latency['max_ms']:.0f} ms over {len(ordered)} turns"
            )
        seconds = time.monotonic() - self._started_at if self._started_at else 0.0
        tier = self.settings.openai_service_tier or "standard"
        try:
            await self.bank.end_session(
                self.call_id,
                disposition,
                first_response_ms=round(self.first_response_ms) if self.first_response_ms else None,
                latency=latency,
                languages=sorted(self.lang.seen or {self.lang.current.value}),
                cost_parts=cost_parts(self.usage, seconds, self.channel, tier),
            )
        except Exception as exc:  # the call is over either way; never raise on hang-up
            logger.warning(f"end_session failed: {exc}")
        await self.translator.close()

    # --- transcript for the console --------------------------------------------------
    def _post_turn(self, speaker: str, text: str, stage_ms: dict[str, float] | None = None) -> None:
        if not text.strip():
            return
        if self._turn_queue is None:
            self._turn_queue = asyncio.Queue()
            self._turn_sender = asyncio.create_task(self._send_turns(self._turn_queue))
        language = self.state.detected_language or self.lang.current.value
        self._turn_queue.put_nowait((speaker, text, language, stage_ms))

    async def _send_turns(self, queue: asyncio.Queue) -> None:
        while (item := await queue.get()) is not None:
            speaker, text, language, stage_ms = item
            await self.bank.turn(self.call_id, speaker, text, language, stage_ms)

    def note_agent_text(self, text: str) -> None:
        """A sentence sent to text-to-speech (LLM sentences after the checks, server
        sentences, fillers). Posted as one agent line when the bot stops speaking."""
        self._agent_lines.append(text.strip())
        self.state.attempts.we_said(text)
        self._last_line = text

    def flush_agent_turn(self) -> None:
        if not self._agent_lines:
            return
        stage = {"user_to_bot": round(self._turn_latency_ms)} if self._turn_latency_ms else None
        self._post_turn("agent", " ".join(self._agent_lines), stage)
        self._agent_lines, self._turn_latency_ms = [], None

    async def _close_transcript(self) -> None:
        self.flush_agent_turn()
        if self._turn_queue is None or self._turn_sender is None:
            return
        self._turn_queue.put_nowait(None)
        try:
            await asyncio.wait_for(self._turn_sender, timeout=5.0)
        except TimeoutError:
            logger.warning(f"Call {self.call_id}: transcript lines still unsent at hang-up")

    async def greet(self) -> None:
        greeting = GREETING[ReplyLanguage.HINGLISH]
        if is_preview(self.lang.current):
            greeting = await self.localise(GREETING[ReplyLanguage.ENGLISH])
        self.guard.add_server_sentence(greeting)
        self.note_agent_text(greeting)
        await self.worker.queue_frame(TTSSpeakFrame(greeting))
        if self._llm is not None:
            self.worker.create_task(self._warm_up(self._llm), name="llm-warm-up")

    async def _warm_up(self, llm: OpenAILLMService) -> None:
        """One small request while the greeting plays, with the same prompt and tools. The first
        request of a call is slower than the ones after it, so the caller's first question should
        not be the one that waits for it (decision 146)."""
        context = LLMContext(
            messages=[*self._opening_notes(), {"role": "user", "content": "Hello"}],
            tools=schemas(ToolStage.PUBLIC),
        )
        try:
            async with asyncio.timeout(WARM_UP_SECONDS):
                async for chunk in await llm.get_chat_completions(context):
                    if chunk.usage:
                        self.usage.add_request(chunk.usage)
        except Exception as exc:  # the call does not need it
            logger.info(f"Call {self.call_id}: LLM warm-up did not finish: {type(exc).__name__}")

    def _opening_notes(self) -> list[dict[str, str]]:
        return [
            {"role": "system", "content": call_note(self.recognised)},
            {"role": "system", "content": VOICE_NOTE},
        ]

    # --- pipeline ------------------------------------------------------------------
    def build(self, transport: BaseTransport) -> PipelineWorker:
        stt = make_stt(self.settings, self.sample_rate, self.lang.current)
        tts = make_tts(self.settings, self.sample_rate, self.lang.current)
        llm = make_llm(self.settings)
        for spec in SPECS.values():
            llm.register_function(
                spec.name.value,
                self._handler,
                cancel_on_interruption=spec.name not in STATE_CHANGING,
                timeout_secs=8.0,
            )

        services = getattr(llm, "llms", [llm])
        for service in services:
            self._count_calls(service)
        self._llm = services[0] if isinstance(services[0], OpenAILLMService) else None

        def answer_due() -> bool:
            return self.state.readback_completed and bool(self.state.readback_text)

        context = LLMContext(messages=self._opening_notes(), tools=schemas(ToolStage.PUBLIC))
        user_agg, assistant_agg = LLMContextAggregatorPair(
            context,
            user_params=LLMUserAggregatorParams(
                # Barge-in: about a second of caller speech (local VAD) or two
                # transcribed words stops the agent, even during the greeting.
                vad_analyzer=SileroVADAnalyzer(
                    params=VADParams(start_secs=self.settings.barge_in_seconds, stop_secs=0.4)
                ),
                user_turn_strategies=UserTurnStrategies(
                    start=[
                        ListeningAwareVADStartStrategy(answer_due=answer_due),
                        # Two real words, or one stop word; 'haan', 'hmm' do not count.
                        BackchannelAwareStartStrategy(
                            min_words=2,
                            use_interim=True,
                            answer_due=answer_due,
                            humming=lambda: self.state.humming,
                            ignored=self.on_ignored_words,
                        ),
                    ],
                    stop=[
                        # Both give an unfinished sentence a little longer.
                        PatientExternalStopStrategy(timeout=0.3, wait_for_transcript=True),
                        # Fallback: if Sarvam's end-of-speech never arrives, our own VAD and
                        # the transcript end the turn. Observed 14 Dec: a turn stayed open
                        # 15 s, until the caller said "Hello" (AU-20261214-001124).
                        PatientTimeoutStopStrategy(user_speech_timeout=1.0),
                    ],
                ),
                # The first stop strategy to decide ends the turn (the default waits for all).
                user_turn_strategies_params=UserTurnStrategiesParams(stop_mode=StrategyMode.FIRST),
                # Read-backs stay uninterruptible; everything else can be cut off. Words said
                # while a tool runs are dropped, so they cannot start a second reply (observed
                # 14 Dec: an 'okay' during transfer_to_human announced the transfer twice).
                user_mute_strategies=[ReadbackMuteStrategy(self), FunctionCallUserMuteStrategy()],
                user_idle_timeout=IDLE_SECONDS,
                user_turn_stop_timeout=NO_WORDS_SECONDS,
                empty_user_turn=EmptyUserTurnConfig(
                    interrupted_prompt=NOTHING_HEARD_NOTE, max_consecutive_recoveries=3
                ),
            ),
        )

        @user_agg.event_handler("on_user_turn_started")
        async def _turn_begins(aggregator, strategy) -> None:
            self._unanswered = None  # they are speaking again, and that is answered

        @user_agg.event_handler("on_user_turn_stopped")
        async def _turn_over(aggregator, strategy, message) -> None:
            if (said := (message.content or "").strip()) == "":
                await self.on_no_words()
            else:
                await self.think(said)

        @user_agg.event_handler("on_user_turn_idle")
        async def _idle(aggregator) -> None:
            await self.on_idle()

        latency = UserBotLatencyObserver()

        @latency.event_handler("on_latency_breakdown")
        async def _breakdown(observer, breakdown) -> None:
            # Where a turn's time went, largest first: labels and durations, no caller words.
            lines = [line.strip() for line in breakdown.turn_contribution_lines(by_cost=True)]
            if lines:
                logger.info("turn time: " + " | ".join(lines[:5]))

        @latency.event_handler("on_latency_measured")
        async def _measured(observer, seconds) -> None:
            self.latencies_ms.append(seconds * 1000)
            self._turn_latency_ms = seconds * 1000
            if self.first_response_ms is None:
                self.first_response_ms = seconds * 1000
            logger.info(f"user -> bot latency {seconds * 1000:.0f} ms")

        self._line_out = transport.output()
        pipeline = Pipeline(
            [
                transport.input(),
                KeypadRouter(self),
                stt,
                LanguageEar(self),
                InputRedaction(self),
                user_agg,
                llm,
                PreSpeechChecks(self),
                tts,
                self._line_out,
                SpeechMonitor(self),
                assistant_agg,
            ]
        )
        self.worker = PipelineWorker(
            pipeline,
            params=PipelineParams(
                audio_in_sample_rate=self.sample_rate,
                audio_out_sample_rate=self.sample_rate,
                enable_metrics=True,
                enable_usage_metrics=True,
            ),
            observers=[latency],
            conversation_id=self.call_id,
            processor_unusable_policy=ProcessorUnusablePolicy.CONTINUE,  # see _service_gone
        )

        @self.worker.event_handler("on_pipeline_error")
        async def _error(worker, frame) -> None:
            processor = getattr(frame, "processor", None)
            if processor is not None and not processor.is_usable:
                await self._service_gone(processor)
            elif isinstance(processor, LLMService):
                logger.warning(f"Call {self.call_id}: LLM error; trying once more")
                await self.recover()

        return self.worker

    async def _service_gone(self, processor: Any) -> None:
        """A service can no longer do its job (a rejected key, no reconnection). Before 26 Dec
        2026 the call was cut without a word."""
        if isinstance(processor, LLMService) and self.settings.llm_fallback is not None:
            return  # the other LLM takes over
        if self._line_failed:
            return
        self._line_failed = self._abandoned = True
        logger.error(f"Call {self.call_id}: {type(processor).__name__} is gone; closing the call")
        if not isinstance(processor, LLMService | STTService):  # no voice left to say it with
            await self.worker.queue_frame(EndFrame())
            return
        self.state.readback_phase = self.state.transfer_phase = None
        self.state.begin_closing()
        self.worker.create_task(self._hang_up_anyway(), name="hang-up-fallback")
        line = LINE_FAILED.get(self.lang.current, LINE_FAILED[ReplyLanguage.ENGLISH])
        await self.speak(await self.localise(line), GOODBYE)

    def _count_calls(self, service: LLMService) -> None:
        """Note how many tools the LLM asked for together, before the first one runs. (Pipecat's
        own event is delivered by a separate task, so it can arrive after the tool.)"""
        run = service.run_function_calls

        async def counted(function_calls) -> None:
            self._calls_in_reply = len(function_calls)
            self._tools_called_at = time.monotonic()
            await run(function_calls)

        service.run_function_calls = counted

    async def think(self, said: str) -> None:
        """The caller's turn is over and the answer is a second or two away: now and then, a
        "hmm". It goes straight to the line as plain sound, so nothing takes it for speech."""
        state = self.state
        heard_at = state.last_words_at
        await asyncio.sleep(THINK_AFTER)
        busy = (
            self._answered
            or state.last_words_at != heard_at  # there was more: the end of that turn counts
            or state.caller_speaking
            or state.ended
            or state.transfer_phase
            or state.readback_phase
            or state.readback_text  # a yes or no is being acted on: not even an "okay"
            or state.awaiting_keypad
            or state.agent_speaking
        )
        if busy or (sound := self.thinking.sound_for(said, self.lang.current)) is None:
            return
        logger.info(f"thinking sound: {sound.name}")
        self.note_agent_text(sound.text)
        state.humming = True
        await self._line_out.queue_frame(OutputAudioRawFrame(sound.audio, SOUND_RATE, 1))

    def on_ignored_words(self, said: str) -> None:
        """Said while the agent spoke, and too short to stop it: kept for when it has."""
        before = self._unanswered[0] if self._unanswered else ""
        self._unanswered = f"{before} {said}".strip(), time.monotonic()

    async def after_speaking(self) -> None:
        """The agent has stopped. A word said over it is answered now: a "haan" only when it came
        at the end of our question, any other word ("balance", "senior?") whenever it came."""
        said, self._unanswered = self._unanswered, None
        state = self.state
        if said is None or state.ended or state.transfer_phase or state.readback_text:
            return
        text, at = said
        if only_listening(text):
            asked = self._last_line.rstrip()
            window = max(YES_WITHIN, question_seconds(asked) + WORDS_ARRIVE)
            late = time.monotonic() - at < window and asked.endswith("?")
            if not (late and ASSENT & set(words_of(text))):
                return  # only listening
        if state.awaiting_keypad or state.caller_speaking or state.last_words_at > at:
            return  # they are typing, or going on: that is answered instead
        logger.info(f"Call {self.call_id}: answering what was said over the agent")
        await self.worker.queue_frame(
            LLMMessagesAppendFrame([{"role": "user", "content": text}], run_llm=True)
        )
        await self.think(text)

    def answer_is_due(self, llm: LLMService) -> None:
        """A lookup began: if its answer is slow to start, say "one moment" (once)."""
        if self._filler_task and not self._filler_task.done():
            return  # a second lookup for the same answer
        if self._filler_last_time:
            self._filler_last_time = False  # not twice in a row
            return
        self._filler_task = asyncio.create_task(self._filler(llm))

    def answer_begins(self) -> None:
        """Something is about to be said, or the caller spoke: "one moment" is not needed."""
        self._answered = True
        if self._filler_task:
            self._filler_task.cancel()
            self._filler_task = None

    async def _filler(self, llm: LLMService) -> None:
        """Pushed from the LLM itself: sent through the start of the pipeline it once arrived
        after the answer (simulated call, 25 Dec 2026)."""
        await asyncio.sleep(FILLER_AFTER)
        self._filler_task = None  # being said: no longer something to cancel
        turn = self._fillers_said
        lines = FILLERS.get(self.lang.current, FILLERS[ReplyLanguage.ENGLISH])
        text = await self.localise(lines[turn % len(lines)])
        self._fillers_said, self._filler_last_time = turn + 1, True
        self.guard.add_server_sentence(text)
        self.note_agent_text(text)
        await llm.push_frame(TTSSpeakFrame(text, append_to_context=False))

    async def append_system(self, text: str, run_llm: bool = False) -> None:
        await self.worker.queue_frame(
            LLMMessagesAppendFrame([{"role": "system", "content": text}], run_llm=run_llm)
        )

    async def localise(self, text: str) -> str:
        """A server sentence in the caller's preview language (English if that fails). Applied
        once, where the bank's sentence arrives; speak() plays what it is given."""
        if not text or not is_preview(self.lang.current):
            return text
        return await self.translator.to(text, self.lang.current)

    def _use_language(self) -> None:
        preview = self.lang.preview
        self.guard.use_language(preview.chars if preview else "", preview is not None)

    def take_speech_switch(self) -> tuple[ServiceSettings | None, ServiceSettings] | None:
        """(speech-to-text, text-to-speech) settings for a language switch, once."""
        switch, self._speech_switch = self._speech_switch, None
        return switch

    def take_pace_change(self) -> ServiceSettings | None:
        change, self._pace_change = self._pace_change, None
        return change

    async def speak(self, text: str, mark: str | None = None) -> None:
        """A server-written sentence, played verbatim by code. `mark` names one whose playing the
        SpeechMonitor follows: the read-back, the goodbye, 'connecting you'."""
        self.answer_begins()
        self.guard.add_server_sentence(text)
        self._spoken_this_turn.append(normalise(text))
        self.note_agent_text(text)
        frame = TTSSpeakFrame(text, text_type=mark) if mark else TTSSpeakFrame(text)
        await self.worker.queue_frame(frame)

    async def _play_readback(self, text: str) -> None:
        self.state.readback_phase = "queued"
        self.worker.create_task(self._watch_readback(text), name="readback-watch")
        await self.speak(text, READBACK)

    async def _watch_readback(self, text: str) -> None:
        """The caller is muted until the read-back has played. If it makes no sound (the voice
        service dropped that one sentence), play it once more; then let the caller speak again.
        Found in review, 26 Dec 2026: the caller stayed muted for the rest of the call."""
        quiet = 0.0
        while self.state.readback_phase and self.state.readback_text == text:
            await asyncio.sleep(READBACK_POLL)
            quiet = 0.0 if self.state.agent_speaking else quiet + READBACK_POLL
            if quiet < READBACK_LOST or not self.state.readback_phase:
                continue
            logger.warning(f"Call {self.call_id}: the read-back made no sound")
            self.state.readback_phase = None
            if not self._readback_replayed:
                self._readback_replayed = True
                await self._play_readback(text)
                return
            self.state.readback_text, self._readback_replayed = None, False
            line = CANNOT_ANSWER.get(self.lang.current, CANNOT_ANSWER[ReplyLanguage.ENGLISH])
            await self.speak(await self.localise(line))
            return

    async def on_no_words(self) -> None:
        """The caller spoke for about a second (barge_in_seconds) and no words came of it: too
        soft, or a bad line. Only when we were waiting for them, and once until words arrive, so
        a television in the room is asked at most once. Everywhere else something already
        follows: the interrupted answer goes on, or the read-back or the keypad is asked for."""
        state, now = self.state, time.monotonic()
        busy = (
            state.ended
            or state.transfer_phase
            or state.readback_phase
            or state.readback_text
            or state.awaiting_keypad
            or state.agent_speaking
            or now < self._hold_until
        )
        our_turn = state.agent_sound_at > state.last_words_at  # nothing they said is unanswered
        if busy or not our_turn or self._not_heard_asked:
            return
        self._not_heard_asked = state.repeat_asked = True
        logger.info(f"Call {self.call_id}: speech without words; asking once")
        line = NOT_HEARD.get(self.lang.current, NOT_HEARD[ReplyLanguage.ENGLISH])
        await self.speak(await self.localise(line))

    async def _idle_later(self, wait: float) -> None:
        """Pipecat's idle event comes once after each time we speak, so a skipped one is made up
        for here, unless something has been said or typed since."""
        asked = time.monotonic()
        await asyncio.sleep(wait)
        latest = max(self.state.agent_sound_at, self.state.last_words_at, self.last_key_at)
        if latest <= asked and not self.state.caller_speaking:
            await self.on_idle()

    async def on_idle(self) -> None:
        """The caller has said nothing for a while after the agent finished speaking."""
        if self.state.ended or self.state.transfer_phase or self.state.readback_phase:
            return
        # Typing on the keypad, or "one minute please": not silence yet.
        now = time.monotonic()
        wait = max(self.last_key_at + IDLE_SECONDS, self._hold_until) - now
        if wait > 0:
            self.worker.create_task(self._idle_later(wait + 0.1), name="idle-later")
            return
        self._idle_count += 1
        lang = self.lang.current
        if self._idle_count <= IDLE_PROMPTS:
            table = STILL_THERE_KEYPAD if self.state.awaiting_keypad else STILL_THERE
            await self.speak(await self.localise(table.get(lang, table[ReplyLanguage.ENGLISH])))
            return
        logger.info(f"Call {self.call_id}: caller silent; closing the call")
        self._abandoned = True
        self.state.begin_closing()
        self.worker.create_task(self._hang_up_anyway(), name="hang-up-fallback")
        text = IDLE_GOODBYE.get(lang, IDLE_GOODBYE[ReplyLanguage.ENGLISH])
        await self.speak(await self.localise(text), GOODBYE)

    # --- events from processors ------------------------------------------------------
    def not_offered_note(self, language: str) -> str | None:
        """Said once: the caller is speaking a language we do not have."""
        if self._told_not_offered:
            return None
        self._told_not_offered = True
        return NOT_OFFERED_NOTE.format(language)

    async def on_caller_words(
        self, red: Redaction, heard: ReplyLanguage | None = None
    ) -> str | None:
        """Returns a language note to add before this utterance, if any. `heard` is a language
        they changed to without asking (voice/ear.py)."""
        if red.changed:
            await self.bank.event(
                self.call_id,
                "secret.redacted",
                {"count": red.secrets + red.long_numbers, "kinds": red.kinds},
            )
        notes = []
        if self._reopens(red.text):
            logger.info(f"Call {self.call_id}: the caller has more to say; the call goes on")
            self.state.reopen()
            self._abandoned = False
            notes.append(REOPENED_NOTE)
        elif self.state.ended and self.state.closing_phase and says_goodbye(red.text):
            self.state.said_bye = True
            if self.state.closing_phase == "done":
                self.worker.create_task(self._hang_up_after_bye(), name="hang-up-after-bye")
        if self.state.readback_phase is None:
            # Words said while a read-back plays are muted downstream; they are not an answer
            # to it either (security review, 22 Dec 2026).
            self.state.last_user_transcript = self._whole_sentence(red.text)
            self.guard.note_caller(self.state.last_user_transcript)
            self.state.last_keypad_digit = None
            # During a read-back the LLM may still repeat it, so what was just played stays
            # remembered (live call, 25 Dec 2026: a "yes" over the read-back had it play twice).
            self._spoken_this_turn = []
        self.answer_begins()
        self._idle_count = 0
        self._not_heard_asked = False
        self._recoveries = 0
        self._answered = False
        self.state.last_words_at = time.monotonic()
        self._hold_until = time.monotonic() + HOLD_WAIT if asks_to_wait(red.text) else 0.0
        before = self.lang.current
        changed = self.lang.observe(red.text, heard) or self._first_words
        self._first_words = False
        self._language_moved(before)
        self.state.detected_language = self.lang.current.value
        self.flush_agent_turn()  # anything the agent said before the caller spoke
        self._post_turn("caller", self.lang.in_reply_script(red.text))
        if changed:
            await self.bank.event(self.call_id, "language.set", {"language": self.lang.current})
            notes.append(self.lang.note)
        if pace := pace_request(red.text):
            if self.slow != (pace == SLOW):
                self.slow = pace == SLOW
                self._pace_change = tts_pace(self.settings, self.slow)
            notes.append(PACE_NOTES[pace])
        if self.state.take_repeat_asked():
            notes.append(ASKED_ALREADY_NOTE)
        whole = self.state.last_user_transcript or ""  # a question can come in two pieces
        notes += hints(whole if whole.endswith(red.text) else red.text)
        if again := self.state.attempts.heard(red.text):
            notes.append(again)
        if both := self.state.attempts.yes_to_both(red.text):
            notes.append(both)
        self.guard.known = self.state.attempts.section
        return "\n".join(notes) or None

    def _reopens(self, said: str) -> bool:
        """Words during the goodbye or the wait for a rating. Live call, 25 Dec 2026: a caller
        asking for Tamil over the goodbye was cut off."""
        if not self.state.ended or self.state.closing_phase is None:
            return False
        return bool(said.strip()) if self._abandoned else has_more_to_say(said)

    def _whole_sentence(self, said: str) -> str:
        """The bank decides from the caller's last words, so a sentence that came in pieces is
        put together again. A read-back clears the earlier words: only what follows it counts."""
        before = self.state.last_user_transcript
        recent = time.monotonic() - self.state.last_words_at < PIECES_WITHIN
        return f"{before} {said}" if before and recent and unfinished(before) else said

    def _language_moved(self, before: ReplyLanguage) -> None:
        """The checks and the speech services follow the call to its new language."""
        now = self.lang.current
        if now is before:
            return
        self._use_language()
        if (voice_code(now), voice_for(self.settings, now)) != (
            voice_code(before),
            voice_for(self.settings, before),
        ):
            # Two moves before either was sent: the first one's speech-to-text still counts.
            waiting = self._speech_switch is not None and self._speech_switch[0] is not None
            hears_anew = waiting or speech_code(now) != speech_code(before)
            self._speech_switch = (
                stt_switch(now) if hears_anew else None,
                tts_switch(self.settings, now),
            )
            logger.info(f"Call {self.call_id}: speech moves to {now.value}")

    async def in_call_language(self, sentence: str) -> str:
        """A checked LLM sentence, in the language of the call. Live call, 25 Dec 2026: the
        LLM moved to English while the call stayed in Tamil, so the caller heard both."""
        if self.guard.from_server(sentence):
            return sentence  # the bank's own words stay as written
        before = self.lang.current
        fit = self.lang.check_reply(sentence)
        if fit == "strayed":
            return await self.localise(sentence)
        if fit == "moved":
            self._language_moved(before)
            self.state.detected_language = self.lang.current.value
            await self.bank.event(self.call_id, "language.set", {"language": self.lang.current})
            await self.append_system(self.lang.note)
        return sentence

    def already_spoken(self, sentence: str) -> bool:
        """True if the sentence repeats a server sentence played since the caller last spoke."""
        return repeats(sentence, self._spoken_this_turn)

    async def on_keypad(self, digits: str) -> None:
        """Every outcome ends with the agent saying something: the bank's sentence and the next
        step, or a word about keys nobody asked for. Live call, 24 Dec 2026: after a correct
        one-time code the LLM was never run, and the caller sat in silence for 15 seconds."""
        self._idle_count = self._recoveries = 0
        try:
            resp = await self.bank.keypad(self.call_id, digits, self.lang.current.value)
        except Exception as exc:  # its text can hold the digits: never logged (rule 6)
            logger.warning(f"Call {self.call_id}: keypad entry lost ({type(exc).__name__})")
            line = KEYPAD_LOST.get(self.lang.current, KEYPAD_LOST[ReplyLanguage.ENGLISH])
            await self.speak(await self.localise(line))
            return
        if resp.accepted or resp.status in KEYPAD_OVER:
            self.state.keypad_settled()
        if resp.say:
            await self.speak(await self.localise(resp.say))
        if resp.accepted:
            verified_now = (resp.auth_level or 0) >= 2 and self.state.stage is ToolStage.PUBLIC
            if (resp.auth_level or 0) > self.state.auth_level:
                await self._raise_level(resp.auth_level, run_llm=True)
            if not verified_now:
                await self.append_system(STEP_UP_NOTE, run_llm=True)
        elif not resp.say:
            await self.append_system(STRAY_KEYS_NOTE, run_llm=True)
        else:
            await self.append_system(
                f"Keypad entry not accepted ({resp.status}). The caller has been told. If it "
                "cannot be tried again, offer a new code or our team.",
                run_llm=resp.status in KEYPAD_OVER,
            )

    async def start_verification(self) -> None:
        """The LLM said it was verifying the caller but did not start it: do it now, and play
        the bank's instructions."""
        logger.info(f"Call {self.call_id}: verification was announced but not started; starting")
        tool = ToolName.START_VERIFICATION
        try:
            result = await self.bank.call_tool(self.call_id, tool, {}, self.state.evidence())
        except Exception as exc:  # the next turn can still start it
            logger.warning(f"Call {self.call_id}: could not start it ({type(exc).__name__})")
            return
        self.state.track_keypad(
            tool.value, result.data, result.reason.value if result.reason else None
        )
        if result.say:
            await self.speak(await self.localise(result.say))
        await self.append_system(VERIFICATION_STARTED_NOTE)

    async def after_readback(self) -> None:
        """The read-back has played and an answer is due. A "yes" said while it was still
        playing does not count, and used to be met with silence: ask for it again soon. With no
        sound at all, ask once after a longer wait."""
        state, done = self.state, time.monotonic()
        self._readback_replayed = False
        text = state.readback_text
        due = done + (ANSWER_WAIT_EARLY if state.last_words_at > done - 6.0 else ANSWER_WAIT)
        while time.monotonic() < due or state.caller_speaking:
            await asyncio.sleep(ANSWER_POLL)
            if state.readback_text != text or not state.readback_completed or state.ended:
                return  # answered, declined, or the call moved on
            if state.last_words_at > done + 0.5 or state.last_keypad_digit:
                return  # an answer is in; the LLM is on it
            if state.last_sound_at > done:  # speaking now: give the words time to arrive
                due = max(due, state.last_sound_at + ANSWER_WAIT_WORDS)
        if text:
            line = SAY_YES_OR_NO.get(self.lang.current, SAY_YES_OR_NO[ReplyLanguage.ENGLISH])
            await self.speak(await self.localise(line))

    async def on_rating(self, key: str) -> None:
        """One key, 1 to 5, pressed after the goodbye. It goes to the bank's audit trail and
        nowhere else; then a short thanks plays and the line drops."""
        self.state.rating_phase = "given"
        await self.bank.event(self.call_id, "feedback.received", {"rating": int(key)})
        self.state.closing_phase = "queued"
        thanks = RATING_THANKS.get(self.lang.current, RATING_THANKS[ReplyLanguage.ENGLISH])
        await self.speak(await self.localise(thanks), GOODBYE)

    async def on_guard_blocked(self, blocked: list, nothing_kept: bool) -> None:
        reasons = sorted({r for _, rs in blocked for r in rs})
        await self.bank.event(
            self.call_id, "guard.blocked", {"count": len(blocked), "reasons": reasons}
        )
        note = repair_note(blocked, self.guard)
        if nothing_kept:
            # Not a wrong answer to take back: the right one follows, without a filler before it.
            await self.recover(note, quietly=reasons == ["we_have_this"])
        else:
            await self.append_system(note)

    async def on_empty_reply(self, began: float) -> None:
        """The LLM ended a reply without a word. That is right after the bank's own sentence, or
        when it called a tool; otherwise the caller would sit in silence."""
        if self._answered or self._tools_called_at >= began:
            return
        logger.warning(f"Call {self.call_id}: empty reply; trying once more")
        # Quietly: "I'll check that again" followed by "sorry, I didn't catch that" (live call,
        # 26 Dec 2026) sounds lost, and nothing has been said yet that needs explaining.
        await self.recover(EMPTY_REPLY_NOTE, quietly=True)

    async def on_promise_only(self) -> None:
        """ "I'll check", and no tool was called. The caller is waiting for what was found."""
        logger.warning(f"Call {self.call_id}: a promise to check, and no look-up; asking for it")
        self._filler_last_time = True  # "I'll check" was one: no "one moment" on top
        await self.recover(PROMISE_NOTE, quietly=True)

    async def recover(self, note: str | None = None, quietly: bool = False) -> None:
        """The turn produced nothing the caller can hear: a blocked reply or an LLM error. Try
        once more by itself, then say so and offer our team. Before 24 Dec the caller heard
        "I'll check that again" and then silence, or nothing at all."""
        if self.state.ended or self.state.transfer_phase or self.state.readback_phase:
            return
        self._recoveries += 1
        if self._recoveries > 1:
            line = CANNOT_ANSWER.get(self.lang.current, CANNOT_ANSWER[ReplyLanguage.ENGLISH])
            await self.speak(await self.localise(line))
            if note:
                await self.append_system(note)
            return
        if not quietly:
            await self.speak(await self.localise(fallback_sentence(self.lang.current)))
        if note:
            await self.append_system(note, run_llm=True)
        else:
            await self.worker.queue_frame(LLMRunFrame())

    async def _raise_level(self, level: int, run_llm: bool) -> None:
        self.state.auth_level = level
        if level >= 2 and self.state.stage is ToolStage.PUBLIC:
            self.state.stage = ToolStage.VERIFIED
            await self.worker.queue_frame(LLMSetToolsFrame(tools=schemas(ToolStage.VERIFIED)))
            await self.append_system(VERIFIED_NOTE, run_llm=run_llm)

    # --- tools ---------------------------------------------------------------------------
    async def _handler(self, params: FunctionCallParams) -> None:
        started = time.perf_counter()
        try:
            tool = ToolName(params.function_name)
        except ValueError:
            await params.result_callback({"status": "denied", "reason": "UNKNOWN_TOOL"})
            return
        if tool not in {s.name for s in specs_for_stage(self.state.stage)}:
            await params.result_callback({"status": "denied", "reason": "TOOL_NOT_AVAILABLE_NOW"})
            return
        if tool is ToolName.END_CALL and self.state.ended:
            await params.result_callback(  # our goodbye has been said: not a second time
                {"status": "ok"}, properties=FunctionCallResultProperties(run_llm=False)
            )
            return
        args: dict[str, Any] = dict(params.arguments)
        if tool is ToolName.PREPARE_CARD_ACTION:
            if self._preparing or self.state.readback_phase:
                await params.result_callback(
                    ONE_AT_A_TIME, properties=FunctionCallResultProperties(run_llm=False)
                )
                return
            self._preparing = True
            self.state.note_card_request()
            self.state.readback_text, self.state.readback_completed = None, False
        if tool is ToolName.CONFIRM_CARD_ACTION and self.state.pending_id:
            args["pending_id"] = self.state.pending_id

        self.guard.note_looked_up()
        if tool in FILLER_TOOLS:
            self.answer_is_due(params.llm)
        try:
            result = await self.bank.call_tool(self.call_id, tool, args, self.state.evidence())
        except BaseException:  # cut off by the caller, or failed
            self._preparing = False
            raise
        if tool is ToolName.CONFIRM_CARD_ACTION:
            result = self.state.request_reminder(result)
        alone = self._calls_in_reply == 1
        result, answered = bank_answer(tool, result, alone, self.lang.current)
        if result.say and not _is_readback(tool, result):  # read-backs stay as the bank wrote
            result = result.model_copy(update={"say": await self.localise(result.say)})
        self.guard.add_facts(result.facts)
        self.guard.note_card(result.data)
        if tool is ToolName.GET_PAST_REQUESTS and result.status is ResultStatus.OK:
            self.guard.past_requests = True
        for passage in result.data.get("passages", []):
            self.guard.add_passage_text(passage.get("text", ""))

        view = result.model_dump(mode="json", exclude_none=True, exclude={"facts", "simulated"})
        to_speak = result.say
        self._preparing = False
        reading_back = _is_readback(tool, result)
        if reading_back:
            self.state.readback_text = result.say
            self.state.pending_id = result.data.get("pending_id")
            self.state.readback_phase = "queued"
            self.guard.successful_actions = 0  # the one before says nothing about this one
            # Consent must come after the read-back: the request itself ("block kar do") is
            # not an answer to it (security review, 22 Dec 2026).
            self.state.last_user_transcript, self.state.last_keypad_digit = None, None
        reason_code = result.reason.value if result.reason else None
        self.state.track_keypad(tool.value, result.data, reason_code)
        if reason_code == "ALREADY_DONE":
            self.guard.already_done = True
        if tool is ToolName.CONFIRM_CARD_ACTION:
            self.state.last_keypad_digit = None
            reason = result.reason.value if result.reason else None
            if reason == "READBACK_INCOMPLETE" and self.state.readback_text:
                to_speak = self.state.readback_text  # play the read-back again, in full
                self.state.readback_phase = "queued"
                reading_back = True
            if result.status is ResultStatus.OK and result.data.get("done"):
                self.guard.successful_actions += 1
            if result.status is not ResultStatus.NOT_CONFIRMED or reason in (
                "CALLER_DECLINED",
                "PENDING_EXPIRED",
            ):
                self.state.readback_text = None
                self.state.readback_completed = False
        if result.data.get("verified") and self.state.auth_level < 2:
            await self._raise_level(2, run_llm=False)
        if result.data.get("step_up") and self.state.auth_level < 3:
            self.state.auth_level = 3
        if result.data.get("transfer_pending"):
            self.state.transfer_requested = True
        # On the phone, the line moves to a person once 'connecting you' has played.
        moving = (
            tool is ToolName.TRANSFER_TO_HUMAN
            and result.status is ResultStatus.OK
            and bool(result.data.get("transfer_pending"))
            and self.channel in HANDOVER_LINES
        )
        if moving:
            self.state.transfer_phase = "queued"
            self.worker.create_task(self._move_line_anyway(), name="transfer-fallback")
        closing = tool is ToolName.END_CALL and result.status is ResultStatus.OK
        if closing:
            # The server's goodbye is the last thing said; the line drops once it has played.
            rating = bool((result.data or {}).get("ask_rating"))
            self.state.begin_closing(rating)
            self.worker.create_task(
                self._hang_up_anyway(40.0 if rating else 15.0), name="hang-up-fallback"
            )

        if to_speak:
            view.pop("say", None)
            view["already_spoken"] = to_speak
            if reading_back:
                await self._play_readback(to_speak)
            else:
                await self.speak(to_speak, GOODBYE if closing else HANDOVER if moving else None)
        logger.info(
            f"tool {tool.value} -> {result.status.value} "
            f"in {(time.perf_counter() - started) * 1000:.0f} ms"
        )
        # Nothing more from the LLM after the goodbye or handover, when the bank's own sentence
        # was the whole answer, or after a read-back: the next words are the caller's.
        if closing or moving or answered or reading_back:
            await params.result_callback(
                view, properties=FunctionCallResultProperties(run_llm=False)
            )
        else:
            await params.result_callback(view)

    async def move_line(self) -> None:
        """'Connecting you' has played. The bank asks Plivo to transfer the call, then we close
        our audio stream at once: Plivo holds the transfer until the stream has ended, and only
        then fetches the transfer XML and rings the desk. Closing before the transfer request
        would run the answer XML on to <Hangup/>; closing after it is what moves the caller.
        Observed 14 Dec (AU-20261214-001124): waiting for Plivo to close the stream left the
        caller in silence for 30 s, until our fallback closed it and the desk rang."""
        self.state.transfer_phase = "moving"
        reply = await self.bank.transfer_line(self.call_id, self.state.detected_language)
        if reply.moved:
            logger.info(f"Call {self.call_id}: handed to the desk; closing our stream")
            self.state.ended = True
            await self.worker.queue_frame(EndFrame())
            return
        if self.channel is CallChannel.BROWSER:
            logger.info(f"Call {self.call_id}: demo page call; the handoff waits on the desk")
        else:
            logger.warning(f"Call {self.call_id}: transfer failed; telling the caller")
        self.state.transfer_phase, self.state.transfer_requested = None, False
        self.state.begin_closing()
        self.worker.create_task(self._hang_up_anyway(), name="hang-up-fallback")
        if reply.say:
            await self.speak(await self.localise(reply.say), GOODBYE)
        else:  # the bank itself is unreachable: there is no sentence we may say
            await self.worker.queue_frame(EndFrame())

    async def _move_line_anyway(self, after: float = 15.0) -> None:
        """If 'connecting you' never reports finishing, move the line anyway."""
        await asyncio.sleep(after)
        if self.state.transfer_phase in ("queued", "speaking"):
            logger.info(f"Call {self.call_id}: transfer sentence did not finish; moving anyway")
            await self.move_line()

    async def _hang_up_after_bye(self) -> None:
        """Both have said goodbye. Live call, 26 Dec 2026: the line stayed open 3.3 s after the
        caller's "bye", waiting for a rating key."""
        closing = self.state.closings
        await asyncio.sleep(AFTER_BYE)
        if self.state.still_closing(closing) and not self.state.caller_speaking:
            await self.worker.queue_frame(EndFrame())

    async def _hang_up_anyway(self, after: float = 15.0) -> None:
        """If the goodbye never reports finishing (lost frame, no audio), end the call anyway."""
        closing = self.state.closings
        await asyncio.sleep(after)
        if not self.state.still_closing(closing):
            return  # the caller had more to say after that goodbye
        if self.worker and not self.worker.has_finished():
            logger.info(f"Call {self.call_id}: closing line did not finish; hanging up")
            await self.worker.queue_frame(EndFrame())
