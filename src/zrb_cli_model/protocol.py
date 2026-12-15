"""The one JSON object the CLI is allowed to return: a tool call, or an answer.

The CLI is not asked to behave like an agent. It is asked to decide, in a shape
a machine can read, and zrb runs whatever it decided.

The schema pins the tool names to the tools actually offered, so an invented
tool name cannot come back at all. Argument *shape* is still the model's word:
pydantic-ai validates it against the tool's own schema and retries on a miss,
which is the same path a native model's bad arguments take.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

TOOL_KEY = "tool"
ARGUMENTS_KEY = "arguments"
SAY_KEY = "say"

_TOOL_DESCRIPTION = (
    "Name of the tool to call. Call a tool when you need it to do the work; "
    "do not describe the call in `say`."
)
_ARGUMENTS_DESCRIPTION = "Arguments for the tool, matching the parameters given for it."
_SAY_DESCRIPTION = (
    "What to tell the user. Use this when no tool is needed, or when the work "
    "is finished and this is the answer."
)


class ProtocolError(ValueError):
    """The CLI returned something that is not a decision."""


@dataclass(frozen=True)
class ToolCall:
    """The CLI decided to call a tool, which zrb will run."""

    tool_name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Answer:
    """The CLI decided to answer, ending the turn."""

    text: str


Decision = ToolCall | Answer


def build_schema(
    tool_names: Iterable[str], require_tool: bool = False
) -> dict[str, Any]:
    """The JSON schema the CLI's reply must satisfy.

    Without tools the only legal reply is an answer, so the schema says that and
    nothing else — a schema offering a choice of one is a schema that invites a
    stray tool call.

    `require_tool` is for a shaped turn: the answer is one of these calls, so the
    schema drops `say` and requires `tool`. Leaving `say` in is not neutral — it
    is a legal way to answer, and a CLI takes it. Then pydantic-ai rejects the
    prose it produced, asks again, and gets the same prose back.
    """
    names = sorted(tool_names)
    if not names:
        return {
            "type": "object",
            "properties": {
                SAY_KEY: {"type": "string", "description": _SAY_DESCRIPTION}
            },
            "required": [SAY_KEY],
            "additionalProperties": False,
        }
    properties: dict[str, Any] = {
        TOOL_KEY: {
            "type": "string",
            "enum": names,
            "description": _TOOL_DESCRIPTION,
        },
        ARGUMENTS_KEY: {"type": "object", "description": _ARGUMENTS_DESCRIPTION},
    }
    schema: dict[str, Any] = {
        "type": "object",
        "properties": properties,
        # No top-level `oneOf`: the API rejects it outright ("input_schema does
        # not support oneOf, allOf, or anyOf at the top level"), so the
        # either-or rule is enforced by `parse_decision` and by the reply
        # instruction instead.
        "additionalProperties": False,
    }
    if require_tool:
        schema["required"] = [TOOL_KEY]
    else:
        properties[SAY_KEY] = {"type": "string", "description": _SAY_DESCRIPTION}
    return schema


def parse_decision(payload: object, known_tools: Iterable[str] = ()) -> Decision:
    """Read a decision out of the CLI's parsed JSON.

    A payload carrying both keys is a tool call: the model went to the trouble
    of naming one, and dropping it in favour of the prose would silently discard
    the work it asked for.
    """
    if not isinstance(payload, dict):
        raise ProtocolError(f"expected a JSON object, got {type(payload).__name__}")
    name = payload.get(TOOL_KEY)
    if name is not None:
        known = set(known_tools)
        if known and name not in known:
            raise ProtocolError(f"unknown tool {name!r}; offered {sorted(known)}")
        arguments = payload.get(ARGUMENTS_KEY) or {}
        if not isinstance(arguments, dict):
            raise ProtocolError(
                f"arguments must be an object, got {type(arguments).__name__}"
            )
        return ToolCall(tool_name=str(name), arguments=arguments)
    say = payload.get(SAY_KEY)
    if isinstance(say, str):
        return Answer(text=say)
    raise ProtocolError(f"neither {TOOL_KEY!r} nor {SAY_KEY!r} in {sorted(payload)}")


def decode(text: str) -> object:
    """Parse the CLI's stdout as JSON, tolerating a fenced or padded answer."""
    stripped = text.strip()
    if stripped.startswith("```"):
        # A model that wrapped its object in a fence is still answering; the
        # fence is packaging, not content.
        stripped = stripped.strip("`")
        newline = stripped.find("\n")
        if newline != -1:
            stripped = stripped[newline + 1 :]
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end <= start:
        raise ProtocolError(f"no JSON object in reply: {text[:200]!r}")
    try:
        return json.loads(stripped[start : end + 1])
    except json.JSONDecodeError as failure:
        raise ProtocolError(f"reply is not valid JSON: {failure}") from failure
