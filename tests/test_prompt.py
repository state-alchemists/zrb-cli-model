"""The prompt builder: instructions once, tools with parameters, history in order."""

from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.tools import ToolDefinition

from zrb_cli_model.prompt import REPLY_INSTRUCTION, render

BASH = ToolDefinition(
    name="bash",
    description="Run a shell command",
    parameters_json_schema={
        "type": "object",
        "properties": {"cmd": {"type": "string"}},
    },
)


def _request(*parts):
    return ModelRequest(parts=list(parts))


def test_instructions_are_printed_once():
    messages = [
        _request(SystemPromptPart("You are Tara."), UserPromptPart("hello")),
        _request(SystemPromptPart("You are Tara."), UserPromptPart("again")),
    ]
    text = render(messages)
    assert text.count("You are Tara.") == 1
    assert "hello" in text and "again" in text


def test_the_conversation_is_in_order():
    messages = [
        _request(UserPromptPart("first")),
        ModelResponse(parts=[TextPart("second")]),
        _request(UserPromptPart("third")),
    ]
    text = render(messages)
    assert text.index("first") < text.index("second") < text.index("third")


def test_tools_carry_their_parameters():
    text = render([_request(UserPromptPart("go"))], [BASH])
    assert "Tools you may call" in text
    assert '"name": "bash"' in text
    assert '"cmd"' in text


def test_no_tools_means_no_catalog():
    text = render([_request(UserPromptPart("go"))])
    assert "Tools you may call" not in text


def test_a_past_tool_call_and_its_result_are_both_shown():
    messages = [
        _request(UserPromptPart("list the files")),
        ModelResponse(parts=[ToolCallPart("bash", {"cmd": "ls"})]),
        _request(ToolReturnPart(tool_name="bash", content="a.txt")),
    ]
    text = render(messages, [BASH])
    assert "You called bash" in text
    assert "a.txt" in text


def test_the_reply_rule_closes_the_prompt():
    text = render([_request(UserPromptPart("go"))])
    assert text.rstrip().endswith(REPLY_INSTRUCTION)


OUTPUT = ToolDefinition(
    name="final_result",
    description="The answer, in the shape the turn asked for",
    parameters_json_schema={
        "type": "object",
        "properties": {"spoken": {"type": "string"}, "body": {"type": "string"}},
        "required": ["spoken", "body"],
    },
)


def test_the_answer_shape_is_kept_apart_from_the_work_tools():
    text = render([_request(UserPromptPart("go"))], [BASH], [OUTPUT])
    assert "Tools you may call" in text
    assert "The answer's shape" in text
    assert text.index("Tools you may call") < text.index("The answer's shape")


def test_the_answer_shape_carries_its_fields():
    text = render([_request(UserPromptPart("go"))], [], [OUTPUT])
    assert "`final_result`" in text
    assert '"spoken"' in text and '"body"' in text


def test_the_reply_rule_names_the_answer_shape():
    text = render([_request(UserPromptPart("go"))], [], [OUTPUT])
    assert "`final_result`" in text.split("## Your reply")[1]
    assert not text.endswith(REPLY_INSTRUCTION)
