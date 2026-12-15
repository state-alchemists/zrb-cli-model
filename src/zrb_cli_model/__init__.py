"""A CLI-backed pydantic-ai model: the CLI decides, zrb acts."""

from importlib.metadata import PackageNotFoundError, version

from .drivers.agy import AgyDriver
from .drivers.claude import ClaudeDriver
from .model import CliModel
from .protocol import Answer, ProtocolError, ToolCall, build_schema, parse_decision

try:
    # One source of truth: the version pyproject ships, not a copy that drifts.
    __version__ = version("zrb-cli-model")
except PackageNotFoundError:  # a checkout that was never installed
    __version__ = "0.0.0+unknown"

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
