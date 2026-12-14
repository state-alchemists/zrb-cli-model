"""Put the CLI model in zrb's path without changing a line of zrb.

zrb resolves every model through `model_resolver.model_getter`, a public hook
borg already uses to pick its tiers. `install()` wraps whatever getter is there
instead of replacing it: with the flag unset, the previous getter answers
exactly as before.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from .model import CliModel

if TYPE_CHECKING:
    from .drivers.base import CliDriver

#: `ZRB_CLI_MODEL=claude` or `=agy` lets the CLI answer; unset leaves zrb alone.
ENV_FLAG = "ZRB_CLI_MODEL"
#: Optional per-driver binary override, e.g. a wrapper script.
ENV_BINARY = "ZRB_CLI_MODEL_BINARY"

_installed: CliModel | None = None


def _driver_for(name: str) -> "CliDriver":
    # Imported here so a process that never installs never pays for them.
    binary = os.environ.get(ENV_BINARY) or None
    if name == "claude":
        from .drivers.claude import ClaudeDriver

        return ClaudeDriver(binary) if binary else ClaudeDriver()
    if name == "agy":
        from .drivers.agy import AgyDriver

        return AgyDriver(binary) if binary else AgyDriver()
    raise ValueError(f"unknown CLI driver {name!r}; expected 'claude' or 'agy'")


def current() -> CliModel:
    """The model this process installed, or a new one read from the environment."""
    global _installed
    if _installed is None:
        name = os.environ.get(ENV_FLAG)
        if not name:
            raise RuntimeError(
                f"{ENV_FLAG} is unset; nothing asks for a CLI model"
            )
        _installed = CliModel(
            _driver_for(name),
            model=os.environ.get("ZRB_CLI_MODEL_NAME") or None,
            system_prompt_file=os.environ.get("ZRB_CLI_MODEL_SYSTEM_PROMPT") or None,
        )
    return _installed


def install() -> None:
    """Wrap zrb's global model getter. Safe to call more than once."""
    from zrb.llm.contracts.config.model_resolver import model_resolver

    previous = model_resolver.model_getter

    def getter(model):
        if os.environ.get(ENV_FLAG):
            return current()
        return previous(model) if previous is not None else model

    model_resolver.model_getter = getter


__all__ = ["install", "current", "CliModel"]
