"""What one call costs, from measured usage at list prices.

An estimate for the interaction record and the evaluation report, not a bill. Sources are in
docs/research/speech-models.md and docs/research/telephony.md, and decision 98 for the LLM.
"""

from dataclasses import dataclass, field

from openai.types import CompletionUsage
from pipecat.metrics.metrics import LLMUsageMetricsData, MetricsData, TTSUsageMetricsData

from aus_shared.events import CallChannel

# List prices, December 2026.
STT_PER_MINUTE = 0.49  # Sarvam Saaras v4 realtime, rupees
TTS_PER_1000_CHARS = 2.00  # Sarvam Bulbul v4 Flash, rupees
PHONE_PER_MINUTE = 0.38  # Plivo inbound in India, rupees; browser calls have no line cost
LLM_USD_PER_MILLION = {  # OpenAI GPT-5.6 Luna: (input, cached input, output)
    "standard": (0.20, 0.02, 1.20),
    "fast": (0.40, 0.04, 2.40),
}
RUPEES_PER_USD = 92.0  # decision 167; earlier calls were recorded at 88


@dataclass
class Usage:
    prompt_tokens: int = 0
    cached_tokens: int = 0
    completion_tokens: int = 0
    tts_characters: int = 0
    llm_calls: int = 0
    language_check_seconds: float = 0.0  # caller speech sent a second time (voice/ear.py)
    _seen: set[int] = field(default_factory=set, repr=False)

    def add(self, frame_id: int, data: list[MetricsData]) -> None:
        """Usage from one metrics frame. A frame seen twice counts once."""
        if frame_id in self._seen:
            return
        self._seen.add(frame_id)
        for d in data:
            if isinstance(d, LLMUsageMetricsData):
                self.llm_calls += 1
                self.prompt_tokens += d.value.prompt_tokens
                self.cached_tokens += d.value.cache_read_input_tokens or 0
                self.completion_tokens += d.value.completion_tokens
            elif isinstance(d, TTSUsageMetricsData):
                self.tts_characters += d.value

    def add_request(self, usage: CompletionUsage) -> None:
        """An LLM request made outside the pipeline, so in no metrics frame."""
        self.llm_calls += 1
        self.prompt_tokens += usage.prompt_tokens
        self.completion_tokens += usage.completion_tokens
        if details := usage.prompt_tokens_details:
            self.cached_tokens += details.cached_tokens or 0


def cost_parts(usage: Usage, seconds: float, channel: CallChannel, tier: str) -> dict[str, float]:
    """Rupees by service. OpenAI counts cached tokens inside the prompt tokens."""
    fresh, cached, out = LLM_USD_PER_MILLION.get(tier, LLM_USD_PER_MILLION["standard"])
    usd = (
        (usage.prompt_tokens - usage.cached_tokens) * fresh
        + usage.cached_tokens * cached
        + usage.completion_tokens * out
    ) / 1_000_000
    minutes = seconds / 60
    parts = {
        "speech_to_text": (minutes + usage.language_check_seconds / 60) * STT_PER_MINUTE,
        "text_to_speech": usage.tts_characters / 1000 * TTS_PER_1000_CHARS,
        "language_model": usd * RUPEES_PER_USD,
        "phone_line": minutes * PHONE_PER_MINUTE if channel is CallChannel.PHONE else 0.0,
    }
    return {k: round(v, 3) for k, v in parts.items()}
