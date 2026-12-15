"""agy, spoken to as a structured responder.

Measured on the installed binary:

- The prompt must be attached to the flag (`-p=<text>`). With a space, `-p`
  takes the *next flag* as the prompt — it says so itself, and the intended
  prompt is then silently ignored.
- `--json-schema` is refused unless `--output-format json` (or `stream-json`)
  is also given.
- The reply arrives as an envelope carrying `structured_output` already parsed,
  plus `usage`.
- There is no `--system-prompt-file`: this CLI only takes instructions from a
  project file (`AGENTS.md`) or the prompt itself, so its own harness prompt
  sits above the persona. That is the reason Claude Code is the first driver.
"""

from __future__ import annotations

import json

from ..protocol import decode
from .base import CliError, Report, normalise_usage

DEFAULT_BINARY = "agy"


class AgyDriver:
    """`agy --output-format json`, with the schema doing the enforcing."""

    name = "agy"

    def __init__(self, binary: str = DEFAULT_BINARY) -> None:
        self._binary = binary

    def build_argv(
        self,
        prompt: str,
        schema: dict,
        system_prompt_file: str | None = None,
        model: str | None = None,
    ) -> list[str]:
        argv = [
            self._binary,
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(schema, ensure_ascii=False),
        ]
        if system_prompt_file:
            # No flag for this on agy; refusing beats silently ignoring it.
            raise ValueError(
                "agy has no system-prompt flag; pass the instructions in the prompt"
            )
        if model:
            argv += ["--model", model]
        # Attached with `=`: a bare `-p` would take the next flag as the prompt.
        argv.append(f"-p={prompt}")
        return argv

    def parse(self, stdout: str) -> Report:
        payload = decode(stdout)
        if not isinstance(payload, dict):
            raise CliError(f"agy returned {type(payload).__name__}, not an object")
        usage = normalise_usage(payload.get("usage"))
        decision = payload.get("structured_output")
        if decision is None:
            status = payload.get("status")
            raise CliError(
                f"agy reported no structured output (status={status!r}): "
                f"{str(payload.get('response'))[:300]!r}"
            )
        return Report(payload=decision, usage=usage, raw=stdout)
