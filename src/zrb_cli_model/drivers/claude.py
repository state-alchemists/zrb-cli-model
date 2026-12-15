"""Claude Code, spoken to as a structured responder.

Measured on the installed binary (`claude --help`, and a run of each shape):

- `-p --json-schema <json>` prints the schema-shaped object and nothing else.
- `--system-prompt-file` *replaces* the default prompt, so the persona is the
  prompt rather than an argument with Claude Code's own harness.
- Under `-p` its tools are denied unless allowed, which is exactly what this
  driver wants: the CLI decides, and zrb acts.
- `--allowedTools` is variadic and swallows a bare positional as a tool name,
  so no variadic flag may sit before the prompt. The prompt goes last.
"""

from __future__ import annotations

import json

from ..protocol import decode
from .base import CliError, Report, normalise_cost, normalise_usage

DEFAULT_BINARY = "claude"


class ClaudeDriver:
    """`claude -p`, with the schema doing the enforcing."""

    name = "claude"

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
            "-p",
            # The envelope is the only place this CLI says what it spent. Bare,
            # `-p` prints the object alone and the round files as zero tokens.
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(schema, ensure_ascii=False),
        ]
        if system_prompt_file:
            argv += ["--system-prompt-file", system_prompt_file]
        if model:
            argv += ["--model", model]
        # Last, and with no variadic flag before it: see the module docstring.
        argv.append(prompt)
        return argv

    def parse(self, stdout: str) -> Report:
        payload = decode(stdout)
        usage: dict[str, int] = {}
        cost: float | None = None
        if isinstance(payload, dict):
            # A run that wrapped its result in the CLI's own envelope.
            if "structured_output" in payload:
                usage = normalise_usage(payload.get("usage"))
                cost = normalise_cost(payload.get("total_cost_usd"))
                payload = payload["structured_output"]
            elif payload.get("type") == "result":
                usage = normalise_usage(payload.get("usage"))
                cost = normalise_cost(payload.get("total_cost_usd"))
                inner = payload.get("result")
                payload = decode(inner) if isinstance(inner, str) else inner
        if payload is None:
            raise CliError(f"claude returned no result: {stdout[:300]!r}")
        return Report(payload=payload, usage=usage, raw=stdout, cost=cost)
