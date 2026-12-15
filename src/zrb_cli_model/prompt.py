"""Turn pydantic-ai's message list into the single prompt a CLI can take.

A CLI takes one prompt, not a message array, so the conversation has to be
written out. The cost is real and deliberate: the whole history is re-sent every
round. Resuming the CLI's own session instead would be cheaper and would fork
the conversation — zrb compacts and re-injects live context, and a resumed copy
drifts from it silently.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    SystemPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.tools import ToolDefinition

REPLY_INSTRUCTION = (
    "Reply with exactly one JSON object and nothing else. "
    "If a tool is needed, name it in `tool` and put its arguments in `arguments`. "
    "Otherwise put the reply in `say`."
)


def _as_text(content: Any) -> str:
    """A message's content as text, whatever shape it arrived in."""
    if isinstance(content, str):
        return content
    return json.dumps(content, default=str, ensure_ascii=False)


def _tool_catalog(tools: Iterable[ToolDefinition]) -> str:
    entries = [
        {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.parameters_json_schema,
        }
        for tool in tools
    ]
    return json.dumps(entries, indent=2, ensure_ascii=False, default=str)


def _request_lines(request: ModelRequest, instructions_seen: set[str]) -> list[str]:
    lines: list[str] = []
    for part in request.parts:
        if isinstance(part, SystemPromptPart):
            # Instructions repeat on every request; printing them per round
            # would grow the prompt without adding anything.
            key = str(hash(part.content))
            if key in instructions_seen:
                continue
            instructions_seen.add(key)
            lines.append(f"### Instructions\n{_as_text(part.content)}")
        elif isinstance(part, UserPromptPart):
            lines.append(f"### User\n{_as_text(part.content)}")
        elif isinstance(part, ToolReturnPart):
            outcome = part.content if part.content is not None else ""
            lines.append(
                f"### Tool result: {part.tool_name}\n{_as_text(outcome)}"
            )
        elif isinstance(part, RetryPromptPart):
            lines.append(f"### Retry\n{_as_text(part.content)}")
    return lines


def _response_lines(response: ModelResponse) -> list[str]:
    lines: list[str] = []
    for part in response.parts:
        if isinstance(part, TextPart):
            lines.append(f"### You\n{part.content}")
        elif isinstance(part, ToolCallPart):
            arguments = part.args if isinstance(part.args, str) else json.dumps(
                part.args, ensure_ascii=False, default=str
            )
            lines.append(f"### You called {part.tool_name}\n{arguments}")
    return lines


def render(
    messages: Iterable[ModelMessage],
    tools: Iterable[ToolDefinition] = (),
) -> str:
    """The whole prompt: instructions, the tools on offer, the history, the rule."""
    sections: list[str] = []
    instructions_seen: set[str] = set()
    history: list[str] = []
    for message in messages:
        if isinstance(message, ModelRequest):
            history.extend(_request_lines(message, instructions_seen))
        elif isinstance(message, ModelResponse):
            history.extend(_response_lines(message))

    tool_list = list(tools)
    if tool_list:
        sections.append(
            "## Tools you may call\n"
            "Call one only when the work needs it. Arguments must match the "
            "parameters given here.\n\n" + _tool_catalog(tool_list)
        )
    sections.append("## Conversation so far\n" + "\n\n".join(history))
    sections.append("## Your reply\n" + REPLY_INSTRUCTION)
    return "\n\n".join(sections)
