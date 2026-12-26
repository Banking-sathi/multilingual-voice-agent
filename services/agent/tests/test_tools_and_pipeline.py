from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from aus_agent.bank_client import BankClient
from aus_agent.config import AgentSettings
from aus_agent.tools import SPECS, specs_for_stage, to_json_schema
from aus_agent.voice.call import VoiceCall, schemas
from aus_shared.events import CallChannel
from aus_shared.tools import ToolName, ToolStage, tools_for_stage

FORBIDDEN_ARG_WORDS = ("cif", "customer_id", "token", "auth", "level", "confirmed", "said_yes")


def test_every_tool_has_a_schema():
    assert set(SPECS) == set(ToolName)


@pytest.mark.parametrize("stage", list(ToolStage))
def test_stage_lists_match_shared_contract(stage):
    assert {s.name for s in specs_for_stage(stage)} == tools_for_stage(stage)


def test_no_tool_argument_can_carry_identity_or_consent():
    for spec in SPECS.values():
        for arg in spec.properties:
            assert not any(word in arg.lower() for word in FORBIDDEN_ARG_WORDS), (spec.name, arg)


def test_schemas_are_stable_and_closed():
    a = [to_json_schema(s) for s in specs_for_stage(ToolStage.VERIFIED)]
    b = [to_json_schema(s) for s in specs_for_stage(ToolStage.VERIFIED)]
    assert a == b
    assert all(s["parameters"]["additionalProperties"] is False for s in a)


def test_pipecat_function_schemas_build():
    assert len(schemas(ToolStage.PUBLIC).standard_tools) == len(tools_for_stage(ToolStage.PUBLIC))


class _FakeTransport:
    """Stands in for a Plivo or browser transport; build_worker only needs input()/output()."""

    def __init__(self) -> None:
        from pipecat.processors.frame_processor import FrameProcessor

        self._in, self._out = FrameProcessor(name="fake-in"), FrameProcessor(name="fake-out")

    def input(self):
        return self._in

    def output(self):
        return self._out


@pytest.mark.parametrize(("fallback", "rate"), [(None, 8000), ("google", 16000)])
async def test_pipeline_builds_with_dummy_keys(fallback, rate):
    """Constructs every service with today's Pipecat API. Nothing connects until the worker runs."""
    settings = AgentSettings(
        _env_file=None,
        sarvam_api_key=SecretStr("dummy"),
        openai_api_key=SecretStr("dummy"),
        google_api_key=SecretStr("dummy"),
        llm_fallback=fallback,
    )
    bank = BankClient("http://localhost:1", "t")
    try:
        call = VoiceCall(bank, settings, "c1", None, CallChannel.BROWSER, sample_rate=rate)
        worker = call.build(_FakeTransport())
        assert worker is not None and call.worker is worker
    finally:
        await bank.aclose()


async def test_the_llm_is_asked_once_while_the_greeting_plays(monkeypatch):
    """A call's first request is its slowest (decision 146). The early one has the same prompt
    and tools as the call, is counted in its cost, and may fail without harm."""
    from openai.types import CompletionUsage
    from pipecat.services.openai.llm import OpenAILLMService

    asked = []

    async def answers(service, context):
        asked.append((service, context))

        async def chunks():
            yield SimpleNamespace(usage=None)
            yield SimpleNamespace(
                usage=CompletionUsage(
                    prompt_tokens=20_000, completion_tokens=9, total_tokens=20_009
                )
            )

        return chunks()

    monkeypatch.setattr(OpenAILLMService, "get_chat_completions", answers)
    keys = {"sarvam_api_key": SecretStr("dummy"), "openai_api_key": SecretStr("dummy")}
    bank = BankClient("http://localhost:1", "t")
    try:
        call = VoiceCall(bank, AgentSettings(_env_file=None, **keys), "c1", None, CallChannel.PHONE)
        call.build(_FakeTransport())
        await call._warm_up(call._llm)
        ((service, context),) = asked
        assert service is call._llm  # the call's own connection
        assert [t.name for t in context.tools.standard_tools] == [
            t.name for t in schemas(ToolStage.PUBLIC).standard_tools
        ]
        assert context.messages[:-1] == call._opening_notes()
        assert (call.usage.prompt_tokens, call.usage.llm_calls) == (20_000, 1)

        async def fails(service, context):
            raise RuntimeError("no network")

        monkeypatch.setattr(OpenAILLMService, "get_chat_completions", fails)
        await call._warm_up(call._llm)
    finally:
        await bank.aclose()


def test_sarvam_answers_with_openai_standing_by():
    """Speed trial, 24 Dec 2026: Sarvam's model first, OpenAI if it fails during a call."""
    from pipecat.pipeline.llm_switcher import LLMSwitcher
    from pipecat.services.openai.llm import OpenAILLMService
    from pipecat.services.sarvam.llm import SarvamLLMService

    from aus_agent.config import AgentSettings, LLMProvider
    from aus_agent.services import make_llm

    s = AgentSettings(
        _env_file=None, sarvam_api_key="x", openai_api_key="y",
        llm_primary=LLMProvider.SARVAM, llm_fallback=LLMProvider.OPENAI,
    )  # fmt: skip
    llm = make_llm(s)
    assert isinstance(llm, LLMSwitcher)
    first, second = llm.llms
    assert isinstance(first, SarvamLLMService)
    assert isinstance(second, OpenAILLMService) and not isinstance(second, SarvamLLMService)
