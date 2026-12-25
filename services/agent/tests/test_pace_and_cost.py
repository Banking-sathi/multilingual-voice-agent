"""Slower speech on request, bank-written answers, and the cost of a call."""

import pytest
from pipecat.metrics.metrics import LLMTokenUsage, LLMUsageMetricsData, TTSUsageMetricsData

from aus_agent.brain.agent import bank_answer
from aus_agent.config import AgentSettings
from aus_agent.language import ReplyLanguage
from aus_agent.pace import pace_request
from aus_agent.services import tts_pace
from aus_agent.voice.cost import Usage, cost_parts
from aus_shared.envelope import ToolResult
from aus_shared.events import CallChannel
from aus_shared.tools import ToolName


@pytest.mark.parametrize(
    "said",
    [
        "Please speak slowly.",
        "Can you talk a bit slower?",
        "Thoda dheere boliye",
        "Itna tez mat boliye",
        "Aap bahut tez bol rahe ho",
        "ज़रा धीरे बोलिए",
        "आराम से बताइए",
        "You are speaking too fast",
    ],
)
def test_slower_when_asked(said):
    assert pace_request(said) == "slow"


@pytest.mark.parametrize("said", ["Speak faster please", "Itna dheere mat boliye", "थोड़ा तेज़ बोलिए"])
def test_normal_again_when_asked(said):
    assert pace_request(said) == "normal"


@pytest.mark.parametrize(
    "said",
    [
        "The app is very slow, please help",
        "What is my balance?",
        "Card jaldi block karo",
        "Mujhe jaldi loan chahiye, batao",
        "Please block my card fast",
        "जल्दी बताइए मेरा बैलेंस",
    ],
)
def test_other_talk_does_not_change_the_voice(said):
    assert pace_request(said) is None


def test_the_slow_voice_is_really_slower():
    s = AgentSettings(_env_file=None)
    assert tts_pace(s, slow=True).pace < tts_pace(s, slow=False).pace


def test_bank_sentence_is_the_reply_only_when_it_stands_alone():
    result = ToolResult.ok({"balance": 1}, say="Your account has ₹1.")
    tool, english = ToolName.GET_ACCOUNT_BALANCE, ReplyLanguage.ENGLISH
    assert bank_answer(tool, result, True, english) == (result, True)
    dropped, answered = bank_answer(tool, result, False, english)
    assert dropped.say is None
    assert not answered
    assert bank_answer(tool, result, True, ReplyLanguage.TAMIL)[0].say is None
    # Other tools keep their sentence, and the LLM still replies.
    assert bank_answer(ToolName.START_VERIFICATION, result, True, english) == (result, False)


def test_cost_adds_up_from_usage():
    usage = Usage()
    tokens = LLMTokenUsage(
        prompt_tokens=10_000, completion_tokens=100, total_tokens=10_100,
        cache_read_input_tokens=9_000,
    )  # fmt: skip
    data = [
        LLMUsageMetricsData(processor="llm", value=tokens),
        TTSUsageMetricsData(processor="tts", value=500),
    ]
    usage.add(1, data)
    usage.add(1, data)  # the same frame seen again
    assert (usage.llm_calls, usage.tts_characters) == (1, 500)
    parts = cost_parts(usage, 60, CallChannel.PHONE, "fast")
    assert parts["speech_to_text"] == 0.49
    assert parts["text_to_speech"] == 1.0
    assert parts["phone_line"] == 0.38
    assert parts["language_model"] == pytest.approx(0.088, abs=0.001)
    assert cost_parts(usage, 60, CallChannel.BROWSER, "fast")["phone_line"] == 0
