"""A CLI-backed pydantic-ai model: the CLI decides, zrb acts."""

from .drivers.agy import AgyDriver
from .drivers.claude import ClaudeDriver
from .model import CliModel
from .protocol import Answer, ProtocolError, ToolCall, build_schema, parse_decision

__version__ = "0.1.0"

__all__ = [
    "AgyDriver",
    "Answer",
    "CliModel",
    "ClaudeDriver",
    "ProtocolError",
    "ToolCall",
    "build_schema",
    "parse_decision",
]
