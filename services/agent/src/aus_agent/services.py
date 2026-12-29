"""Speech and LLM service construction.

Settings follow docs/design/architecture.md ("Turn-taking") and the Pipecat 1.18 rules in
docs/research/orchestration-pipecat.md: constructor-only values (sample_rate, endpointing,
keyterms) go on the constructor; model options go in Settings.
"""

from pipecat.pipeline.llm_switcher import LLMSwitcher
from pipecat.pipeline.service_switcher import ServiceSwitcherStrategyFailover
from pipecat.services.llm_service import LLMService
from pipecat.services.openai.llm import OpenAILLMService
from pipecat.services.sarvam.llm import SarvamLLMService
from pipecat.services.sarvam.stt import SarvamRealtimeSTTService
from pipecat.services.sarvam.tts import SarvamTTSService
from pipecat.transcriptions.language import Language

from aus_agent.brain.llm import GEMINI_OPENAI_BASE
from aus_agent.brain.prompt import system_prompt
from aus_agent.config import AgentSettings, LLMProvider
from aus_agent.language import ReplyLanguage, speech_code, voice_code
from aus_agent.speech_keys import TwoKeySTT, TwoKeyTTS, speech_keys
from aus_agent.voice.pronounce import spell_acronyms_transform

PHONE_SAMPLE_RATE = 8000

# Banking words the speech model should favour (Sarvam allows up to 50; ~10 recommended).
# Product names first: with only "Royale" listed, "Vetta" and even "AU" came out as "Royal"
# (finale demo, 22 Dec 2026). Common words it already hears well (balance, block) are left out.
# Never the bank's own name: speech recognition wrote it for "AU Planet First", four times in one
# live call (AU-20261226-008659), and for "AU CA", "AU Lite", "AU Traverse" and "Eternity".
# NOMO: written "LIXGO" and then "No more" while it was not listed (AU-20261227-008948).
# Every listed word can also be written when nobody said it ("NRE FD" came out as "LIT"), so a name
# is listed only if recognition got it wrong. Names it writes nearly right (Swadesh, SPONT, KOSMO,
# FCNR, BSBDA, the ABC cards) are left out: the prompt and heard_names.py read those correctly.
# SIF: written "SIP" and "SIS" while it was not listed. Listed, all 6 SIF and all 6 SIP sentences
# were written correctly (29 Dec 2026).
# LRD, LAP and LAV: written "LIT" while they were not listed; NACH "NomO" and ICSI "ixigo". Listed,
# they came out right, and so did 30 sentences with other short forms. "LIT credit card" in place
# of "LIT" made it worse.
KEYTERMS = [
    "Planet First",
    "COVID Shield",
    "Vetta",
    "Zenith",
    "Zenith+",
    "Altura",
    "Altura Plus",
    "LIT",
    "ixigo",
    "NOMO",
    "Xcite",
    "Traverse",
    "Ananta",
    "Laksya",
    "Royale",
    "Eternity",
    "Vikaas",
    "RuPay",
    "debit card",
    "credit card",
    "fixed deposit",
    "EMI",
    "e-commerce",
    "SIF",
    "LRD",
    "LAP",
    "LAV",
    "NACH",
    "ICSI",
]


class MissingKey(RuntimeError):
    pass


def _key(value, name: str) -> str:
    secret = value.get_secret_value()
    if not secret:
        raise MissingKey(f"{name} is not set in .env")
    return secret


def voice_for(s: AgentSettings, lang: ReplyLanguage) -> str:
    """The same voice in every language, so the caller never hears a different person. Measured
    15 Dec: Simran speaking each preview language transcribes back as accurately as that
    language's own Sarvam voice."""
    return s.sarvam_voice or "simran_enhi_banking_expressive"


def stt_switch(lang: ReplyLanguage) -> SarvamRealtimeSTTService.Settings:
    """Settings delta that moves speech-to-text to a language mid-call (a Sarvam
    `config.update`, applied from the next utterance; no reconnect)."""
    return SarvamRealtimeSTTService.Settings(language=Language(speech_code(lang)))


def tts_switch(s: AgentSettings, lang: ReplyLanguage) -> SarvamTTSService.Settings:
    """Settings delta for the language text-to-speech speaks (resent as config; the model is
    unchanged, so no reconnect). The voice is resent unchanged."""
    return SarvamTTSService.Settings(language=Language(voice_code(lang)), voice=voice_for(s, lang))


def tts_pace(s: AgentSettings, slow: bool) -> SarvamTTSService.Settings:
    """Settings delta for how fast the voice speaks (resent as config; no reconnect)."""
    return SarvamTTSService.Settings(pace=s.sarvam_slow_pace if slow else s.sarvam_pace)


def make_stt(
    s: AgentSettings,
    sample_rate: int = PHONE_SAMPLE_RATE,
    lang: ReplyLanguage = ReplyLanguage.HINGLISH,
) -> SarvamRealtimeSTTService:
    _key(s.sarvam_api_key, "SARVAM_API_KEY")
    return TwoKeySTT(
        speech_keys(s),
        endpointing="vad",
        sample_rate=sample_rate,
        keyterms=KEYTERMS,
        settings=SarvamRealtimeSTTService.Settings(
            model=s.sarvam_stt_model,
            language=Language(speech_code(lang)),
            mode="codemix",
            stream_type="fast",
            silence_duration_ms=s.stt_silence_ms,  # Sarvam default 1000 is far too slow
            min_speech_duration_ms=200,
            threshold=0.7,
        ),
    )


def make_tts(
    s: AgentSettings,
    sample_rate: int = PHONE_SAMPLE_RATE,
    lang: ReplyLanguage = ReplyLanguage.HINGLISH,
) -> SarvamTTSService:
    _key(s.sarvam_api_key, "SARVAM_API_KEY")
    return TwoKeyTTS(
        speech_keys(s),
        sample_rate=sample_rate,  # default is 24000 and ignores the pipeline rate
        # Spell acronyms for the voice only, unless a Sarvam pronunciation dictionary does it.
        text_transforms=None if s.sarvam_tts_dict_id else [("*", spell_acronyms_transform)],
        settings=SarvamTTSService.Settings(
            model=s.sarvam_tts_model,
            voice=voice_for(s, lang),
            language=Language(voice_code(lang)),
            enable_preprocessing=True,
            pace=s.sarvam_pace,
            min_buffer_size=30,
            dict_id=s.sarvam_tts_dict_id or None,
        ),
    )


def _make_one_llm(s: AgentSettings, provider: LLMProvider) -> LLMService:
    prompt = system_prompt()
    if provider is LLMProvider.GOOGLE:  # Gemini through its OpenAI-compatible endpoint
        return OpenAILLMService(
            api_key=_key(s.google_api_key, "GOOGLE_API_KEY"),
            base_url=GEMINI_OPENAI_BASE,
            settings=OpenAILLMService.Settings(
                model=s.google_model,
                system_instruction=prompt,
                max_completion_tokens=200,
                extra={"reasoning_effort": s.google_reasoning_effort},
            ),
        )
    if provider is LLMProvider.SARVAM:
        return SarvamLLMService(
            api_key=_key(s.sarvam_api_key, "SARVAM_API_KEY"),
            settings=SarvamLLMService.Settings(
                model=s.sarvam_llm_model,
                system_instruction=prompt,
                max_tokens=200,
                temperature=0.3,
            ),
        )
    return OpenAILLMService(
        api_key=_key(s.openai_api_key, "OPENAI_API_KEY"),
        # An answer that has not begun in 4 s is asked for again; the caller is hearing silence.
        retry_on_timeout=True,
        retry_timeout_secs=4.0,
        settings=OpenAILLMService.Settings(
            model=s.openai_model,
            system_instruction=prompt,
            max_completion_tokens=200,
            # Function tools on chat completions need reasoning off for the Luna models; the
            # API default (medium) rejects tools. Same setting as the text agent.
            extra=dict(s.openai_extra),
        ),
    )


def make_llm(s: AgentSettings) -> LLMService | LLMSwitcher:
    """Primary LLM, wrapped in an automatic failover switcher when a fallback is configured."""
    primary = _make_one_llm(s, s.llm_primary)
    if s.llm_fallback is None or s.llm_fallback is s.llm_primary:
        return primary
    fallback = _make_one_llm(s, s.llm_fallback)
    return LLMSwitcher(llms=[primary, fallback], strategy_type=ServiceSwitcherStrategyFailover)
