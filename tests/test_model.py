"""The model: a decision in, a pydantic-ai part out, with no process involved."""

import asyncio
from decimal import Decimal

import pytest
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelRequest,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.tools import ToolDefinition

from zrb_cli_model.drivers.base import Report
from zrb_cli_model.model import CliModel

BASH = ToolDefinition(
    name="bash",
    description="Run a shell command",
    parameters_json_schema={"type": "object"},
)

#: What pydantic-ai offers a shaped turn: the answer, as a tool call.
FINAL_RESULT = ToolDefinition(
    name="final_result",
    description="The answer, in the shape the turn asked for",
    parameters_json_schema={
        "type": "object",
        "properties": {"spoken": {"type": "string"}, "body": {"type": "string"}},
        "required": ["spoken", "body"],
    },
)


class Spoken(BaseModel):
    """An output type, in the shape zrb's voice turn asks for."""

    spoken: str
    body: str


class FakeDriver:
    """Stands in for a CLI: records what it was asked, returns what it decided."""

    name = "fake"

    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def build_argv(self, prompt, schema, system_prompt_file=None, model=None):
        self.calls.append({"prompt": prompt, "schema": schema})
        return ["fake", prompt]

    def parse(self, stdout):
        return Report(payload=self.payload)


class AnsweringDriver:
    """A CLI that answers in whatever shape the schema it was handed offers."""

    name = "answering"

    def __init__(self):
        self.schemas = []

    def build_argv(self, prompt, schema, system_prompt_file=None, model=None):
        self.schemas.append(schema)
        return ["answering"]

    def parse(self, stdout):
        offered = self.schemas[-1].get("properties", {}).get("tool", {}).get("enum", [])
        if offered == ["final_result"]:
            return Report(
                payload={
                    "tool": "final_result",
                    "arguments": {"spoken": "hi", "body": "there"},
                }
            )
        return Report(payload={"say": "hi"})


def _params(tools=(), output_tools=()):
    return ModelRequestParameters(
        function_tools=list(tools), output_tools=list(output_tools)
    )


def _ask(model, params, prompt="do the thing"):
    messages = [ModelRequest(parts=[UserPromptPart(prompt)])]
    return asyncio.run(model.request(messages, None, params))


def test_an_answer_becomes_a_text_part():
    model = CliModel(FakeDriver({"say": "hello"}), runner=lambda argv: "")
    response = _ask(model, _params())
    assert isinstance(response.parts[0], TextPart)
    assert response.parts[0].content == "hello"


def test_a_tool_call_becomes_a_tool_call_part():
    model = CliModel(
        FakeDriver({"tool": "bash", "arguments": {"cmd": "ls"}}), runner=lambda argv: ""
    )
    response = _ask(model, _params([BASH]))
    part = response.parts[0]
    assert isinstance(part, ToolCallPart)
    assert part.tool_name == "bash"
    assert part.args == {"cmd": "ls"}


def test_the_schema_offers_exactly_the_tools_zrb_declared():
    driver = FakeDriver({"say": "ok"})
    model = CliModel(driver, runner=lambda argv: "")
    _ask(model, _params([BASH]))
    assert driver.calls[0]["schema"]["properties"]["tool"]["enum"] == ["bash"]


def test_the_schema_offers_the_answer_shape_and_no_prose():
    driver = FakeDriver({"say": "ok"})
    model = CliModel(driver, runner=lambda argv: "")
    _ask(model, _params([BASH], [FINAL_RESULT]))
    schema = driver.calls[0]["schema"]
    assert schema["properties"]["tool"]["enum"] == ["bash", "final_result"]
    # A shaped turn's answer is a call: `say` is not an option to be taken.
    assert "say" not in schema["properties"]
    assert schema["required"] == ["tool"]


def test_a_call_to_the_answer_shape_is_read_as_a_tool_call():
    payload = {"tool": "final_result", "arguments": {"spoken": "hi", "body": "there"}}
    model = CliModel(FakeDriver(payload), runner=lambda argv: "")
    part = _ask(model, _params([], [FINAL_RESULT])).parts[0]
    assert isinstance(part, ToolCallPart)
    assert part.tool_name == "final_result"
    assert part.args == {"spoken": "hi", "body": "there"}


def test_the_prompt_names_the_answer_shape():
    driver = FakeDriver({"say": "ok"})
    model = CliModel(driver, runner=lambda argv: "")
    _ask(model, _params([], [FINAL_RESULT]))
    prompt = driver.calls[0]["prompt"]
    assert "The answer's shape" in prompt
    assert "`final_result`" in prompt


def test_an_agent_with_an_output_type_gets_its_answer():
    """The regression: a shaped turn fails when the CLI is never told the shape."""
    model = CliModel(AnsweringDriver(), runner=lambda argv: "")
    agent = Agent(model, output_type=Spoken, retries=0)
    result = agent.run_sync("say hi")
    assert result.output == Spoken(spoken="hi", body="there")


def test_the_prompt_carries_the_history():
    driver = FakeDriver({"say": "ok"})
    model = CliModel(driver, runner=lambda argv: "")
    _ask(model, _params(), prompt="a very particular sentence")
    assert "a very particular sentence" in driver.calls[0]["prompt"]


def test_a_reply_that_is_not_a_decision_is_an_error():
    from zrb_cli_model.drivers.base import CliError

    model = CliModel(FakeDriver({"thought": "hmm"}), runner=lambda argv: "")
    with pytest.raises(CliError):
        _ask(model, _params())


def test_names_itself_after_the_driver():
    model = CliModel(FakeDriver({"say": "x"}), runner=lambda argv: "")
    assert model.model_name == "cli-fake"
    assert model.system == "fake"


def test_streaming_replays_the_finished_response():
    model = CliModel(FakeDriver({"say": "hello"}), runner=lambda argv: "")

    async def consume():
        messages = [ModelRequest(parts=[UserPromptPart("hi")])]
        async with model.request_stream(messages, None, _params()) as stream:
            return [event async for event in stream]

    events = asyncio.run(consume())
    assert events, "a streaming consumer must see at least one event"


def test_a_reported_bill_reaches_the_usage():
    usage = CliModel._usage(Report(payload={}, usage={"input_tokens": 3}, cost=0.5))
    assert usage.cost == Decimal("0.5")
    assert usage.input_tokens == 3


def test_an_unreported_bill_stays_unknown():
    assert CliModel._usage(Report(payload={})).cost is None
