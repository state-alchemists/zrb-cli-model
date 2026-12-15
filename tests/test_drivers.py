"""Each driver's argv and parsed reply, pinned to the shapes the CLIs really have."""

import json

import pytest

from zrb_cli_model.drivers.agy import AgyDriver
from zrb_cli_model.drivers.claude import ClaudeDriver

SCHEMA = {"type": "object", "properties": {"say": {"type": "string"}}}


def test_claude_keeps_the_prompt_last():
    # `--allowedTools` and friends are variadic; anything variadic before the
    # prompt eats it as a tool name. The prompt goes last.
    argv = ClaudeDriver().build_argv("PROMPT", SCHEMA)
    assert argv[:2] == ["claude", "-p"]
    assert argv[-1] == "PROMPT"


def test_claude_passes_the_schema_as_json():
    argv = ClaudeDriver().build_argv("PROMPT", SCHEMA)
    assert json.loads(argv[argv.index("--json-schema") + 1]) == SCHEMA


def test_claude_places_the_system_prompt_flag_before_the_prompt():
    argv = ClaudeDriver().build_argv("PROMPT", SCHEMA, system_prompt_file="/tmp/p.md")
    assert argv[argv.index("--system-prompt-file") + 1] == "/tmp/p.md"
    assert argv[-1] == "PROMPT"


def test_claude_asks_for_its_json_envelope():
    # Bare, `-p` prints the decision alone and the round reports no usage at all.
    argv = ClaudeDriver().build_argv("PROMPT", SCHEMA)
    assert argv[argv.index("--output-format") + 1] == "json"


def test_claude_reads_a_bare_object():
    report = ClaudeDriver().parse('{"say": "hi"}')
    assert report.payload == {"say": "hi"}


def test_claude_reads_its_own_envelope():
    raw = json.dumps(
        {
            "type": "result",
            "result": '{"say": "hi"}',
            "usage": {"input_tokens": 2, "output_tokens": 1},
        }
    )
    report = ClaudeDriver().parse(raw)
    assert report.payload == {"say": "hi"}
    assert report.usage == {"input_tokens": 2, "output_tokens": 1}


def test_claude_reads_the_bill_it_reported():
    raw = json.dumps(
        {
            "type": "result",
            "result": '{"say": "hi"}',
            "structured_output": {"say": "hi"},
            "usage": {"input_tokens": 2, "cache_creation_input_tokens": 11770},
            "total_cost_usd": 0.0993396,
        }
    )
    report = ClaudeDriver().parse(raw)
    assert report.payload == {"say": "hi"}
    assert report.cost == 0.0993396
    assert report.usage["cache_write_tokens"] == 11770


def test_a_run_that_reported_no_bill_leaves_it_unknown():
    report = ClaudeDriver().parse('{"say": "hi"}')
    assert report.cost is None


def test_agy_attaches_the_prompt_to_its_flag():
    # A space instead of `=` makes `-p` take the next flag as the prompt.
    argv = AgyDriver().build_argv("PROMPT", SCHEMA)
    assert argv[-1] == "-p=PROMPT"


def test_agy_asks_for_its_json_output_format():
    argv = AgyDriver().build_argv("PROMPT", SCHEMA)
    assert argv[argv.index("--output-format") + 1] == "json"


def test_agy_refuses_a_system_prompt_file_rather_than_ignoring_it():
    with pytest.raises(ValueError):
        AgyDriver().build_argv("PROMPT", SCHEMA, system_prompt_file="/tmp/p.md")


def test_agy_reads_its_envelope():
    raw = json.dumps(
        {
            "status": "SUCCESS",
            "structured_output": {"say": "hi"},
            "usage": {"input_tokens": 9, "output_tokens": 2, "cache_read_tokens": 0},
        }
    )
    report = AgyDriver().parse(raw)
    assert report.payload == {"say": "hi"}
    assert report.usage["input_tokens"] == 9


def test_agy_without_structured_output_is_an_error():
    from zrb_cli_model.drivers.base import CliError

    with pytest.raises(CliError):
        AgyDriver().parse(json.dumps({"status": "FAILED", "response": "nope"}))
