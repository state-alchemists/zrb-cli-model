"""A pydantic-ai Model whose answers come from a CLI, not from an API.

zrb asks a model for one response per round. This model answers by running
`claude -p` (or `agy -p`) once per round and reading back a tool call or an
answer. zrb's loop then does what it always does: run the tool, ask for
approval, count the round, judge the goal.

What it deliberately does not do is let the CLI act. Its own tools stay denied,
so the only thing it contributes is the decision.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from decimal import Decimal

from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models import (
    CompletedStreamedResponse,
    Model,
    ModelRequestParameters,
    StreamedResponse,
)
from pydantic_ai.settings import ModelSettings
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import RequestUsage

from . import prompt as prompt_renderer
from .drivers.base import CliDriver, CliError, Report, run
from .protocol import Answer, ToolCall, build_schema, parse_decision

Runner = Callable[[list[str]], str]


def _offered_tools(parameters: ModelRequestParameters) -> list[ToolDefinition]:
    """Every tool this turn may name, the answer's shape included.

    pydantic-ai keeps the output shape out of `function_tools`: a shaped turn
    arrives with an output tool (``final_result``) in `output_tools` instead. A
    model told only about the work's tools cannot send the shape the turn is
    waiting for, so the turn spends its retries and fails.
    """
    return [*parameters.function_tools, *parameters.output_tools]


def _default_runner(timeout: float) -> Runner:
    def execute(argv: list[str]) -> str:
        return run(argv, timeout=timeout)

    return execute


class CliModel(Model):
    """One CLI process per request; zrb keeps the loop, the CLI lends the words."""

    def __init__(
        self,
        driver: CliDriver,
        *,
        model: str | None = None,
        system_prompt_file: str | None = None,
        timeout: float = 600.0,
        runner: Runner | None = None,
    ) -> None:
        self._driver = driver
        self._model = model
        self._system_prompt_file = system_prompt_file
        self._runner = runner or _default_runner(timeout)

    @property
    def model_name(self) -> str:
        return self._model or f"cli-{self._driver.name}"

    @property
    def system(self) -> str:
        return self._driver.name

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        report = await asyncio.to_thread(
            self._ask, messages, model_request_parameters
        )
        return self._to_response(report, model_request_parameters)

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: object | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        """One response, replayed as a stream.

        The CLI returns a whole object rather than tokens, so nothing streams in
        real time; `replay_events=True` still produces the start/delta events a
        streaming consumer expects, instead of handing it a silent stream.
        """
        response = await self.request(
            messages, model_settings, model_request_parameters
        )
        yield CompletedStreamedResponse(
            response,
            model_request_parameters=model_request_parameters,
            replay_events=True,
        )

    def _ask(
        self,
        messages: list[ModelMessage],
        model_request_parameters: ModelRequestParameters,
    ) -> Report:
        tools = _offered_tools(model_request_parameters)
        schema = build_schema(
            [tool.name for tool in tools],
            require_tool=bool(model_request_parameters.output_tools),
        )
        text = prompt_renderer.render(
            messages,
            model_request_parameters.function_tools,
            model_request_parameters.output_tools,
        )
        argv = self._driver.build_argv(
            text, schema, self._system_prompt_file, self._model
        )
        return self._driver.parse(self._runner(argv))

    def _to_response(
        self,
        report: Report,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        known = [tool.name for tool in _offered_tools(model_request_parameters)]
        try:
            decision = parse_decision(report.payload, known)
        except ValueError as rejected:
            raise CliError(
                f"{self._driver.name} did not answer with a decision: {rejected}"
            ) from rejected
        parts = (
            [TextPart(decision.text)]
            if isinstance(decision, Answer)
            else [ToolCallPart(decision.tool_name, decision.arguments)]
        )
        return ModelResponse(
            parts=parts,
            usage=self._usage(report),
            model_name=self.model_name,
        )

    @staticmethod
    def _usage(report: Report) -> RequestUsage:
        usage = report.usage
        return RequestUsage(
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            cache_read_tokens=usage.get("cache_read_tokens", 0),
            cache_write_tokens=usage.get("cache_write_tokens", 0),
            # What the CLI said it cost. pydantic-ai never overwrites a cost that
            # is already set, so this beats its price table; when the CLI reported
            # none, `None` says unpriced rather than free.
            cost=Decimal(str(report.cost)) if report.cost is not None else None,
        )


__all__ = ["CliModel", "CliError", "ToolCall", "Answer"]
