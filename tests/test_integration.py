"""One real run against the installed binary. Off unless asked for.

`ZRB_CLI_MODEL_E2E=1 python -m pytest -m integration`
"""

import asyncio
import os

import pytest
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.messages import ModelRequest, TextPart, ToolCallPart, UserPromptPart
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.tools import ToolDefinition

from zrb_cli_model.drivers.claude import ClaudeDriver
from zrb_cli_model.model import CliModel


class Answer(BaseModel):
    """A shaped answer, the way zrb's voice turn asks for one."""

    spoken: str
    body: str = ""

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("ZRB_CLI_MODEL_E2E") != "1",
        reason="set ZRB_CLI_MODEL_E2E=1 to run the real CLI",
    ),
]


def test_claude_answers_through_the_model():
    model = CliModel(ClaudeDriver())
    messages = [ModelRequest(parts=[UserPromptPart("Say hi in three words.")])]
    response = asyncio.run(
        model.request(messages, None, ModelRequestParameters(function_tools=[]))
    )
    text = "".join(
        part.content for part in response.parts if isinstance(part, TextPart)
    )
    assert text.strip()


def test_claude_calls_the_tool_zrb_offered():
    """The whole design rests on this: a tool call comes back, zrb runs it."""
    note = ToolDefinition(
        name="write_note",
        description="Write a short note somewhere the user can read it.",
        parameters_json_schema={
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    )
    model = CliModel(ClaudeDriver())
    messages = [
        ModelRequest(
            parts=[
                UserPromptPart("Write the note 'hello' using the write_note tool.")
            ]
        )
    ]
    response = asyncio.run(
        model.request(messages, None, ModelRequestParameters(function_tools=[note]))
    )
    part = response.parts[0]
    assert isinstance(part, ToolCallPart), f"expected a tool call, got {part!r}"
    assert part.tool_name == "write_note"
    arguments = part.args
    assert isinstance(arguments, dict), f"args should be an object, got {arguments!r}"
    assert arguments.get("text")


def test_claude_fills_the_answer_shape_when_one_is_offered():
    """0.1.3's failure, live: a shaped turn with the output tool in front of it."""
    agent = Agent(CliModel(ClaudeDriver()), output_type=Answer, retries=0)
    result = agent.run_sync("Say hi in three words.")
    assert result.output.spoken

