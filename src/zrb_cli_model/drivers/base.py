"""What every CLI driver has to know: how to be called, and how to be read."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Report:
    """What came back: the decision's payload, and what it cost.

    `usage` is provider-shaped on purpose — the drivers report different keys,
    and flattening them at the source would hide which CLI reported nothing.
    """

    payload: object
    usage: dict[str, int] = field(default_factory=dict)
    raw: str = ""
    # The bill the CLI reported for this round. `None` means it reported none,
    # which is not the same as nothing spent.
    cost: float | None = None


class CliError(RuntimeError):
    """The CLI failed, or said something that is not a decision."""


class CliDriver(Protocol):
    """One CLI, spoken to in the shape it actually has.

    The argv rules are not interchangeable. `claude` denies its tools under
    `-p`, and its variadic `--allowedTools` swallows a bare prompt as a tool
    name; `agy`'s `-p` swallows the next flag as the prompt unless the text is
    attached with `=`. Each driver pins its own shape and is tested on it.
    """

    name: str

    def build_argv(
        self,
        prompt: str,
        schema: dict,
        system_prompt_file: str | None = None,
        model: str | None = None,
    ) -> list[str]:
        """The command line, with the prompt in the position this CLI accepts."""
        ...

    def parse(self, stdout: str) -> Report:
        """Read the CLI's output into a payload and a usage report."""
        ...


#: The two CLIs name the same quantities differently; this is the only place
#: that difference is spelled out.
_USAGE_KEYS = {
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "cache_read_tokens": "cache_read_tokens",
    "cache_read_input_tokens": "cache_read_tokens",
    "cache_write_tokens": "cache_write_tokens",
    "cache_creation_input_tokens": "cache_write_tokens",
}


def normalise_usage(raw: object) -> dict[str, int]:
    """Keep the integer usage fields, under one set of names."""
    if not isinstance(raw, dict):
        return {}
    usage: dict[str, int] = {}
    for key, value in raw.items():
        name = _USAGE_KEYS.get(key)
        if name is not None and isinstance(value, int) and not isinstance(value, bool):
            usage[name] = value
    return usage


def normalise_cost(raw: object) -> float | None:
    """The bill a CLI printed, or ``None`` when it printed none.

    A bool is an `int` in Python and a string is not a number; neither is money,
    so both are refused rather than coerced. Zero is a real answer and passes.
    """
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    return None


def run(argv: list[str], stdin: str | None = None, timeout: float = 600.0) -> str:
    """Run a CLI and return its stdout, or raise with what it said instead.

    stdin stays closed: a CLI that decides to ask a question gets end-of-file
    rather than waiting for an answer nobody is there to give.
    """
    try:
        completed = subprocess.run(
            argv,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as missing:
        raise CliError(f"{argv[0]} is not on PATH") from missing
    except subprocess.TimeoutExpired as expired:
        raise CliError(f"{argv[0]} did not finish within {timeout:g}s") from expired
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise CliError(f"{argv[0]} exited {completed.returncode}: {detail[:800]}")
    return completed.stdout
