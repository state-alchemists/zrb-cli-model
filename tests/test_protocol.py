"""The decision shape: a tool call or an answer, and nothing else."""

import pytest

from zrb_cli_model.protocol import (
    Answer,
    ProtocolError,
    ToolCall,
    build_schema,
    decode,
    parse_decision,
)


def test_schema_without_tools_offers_only_an_answer():
    schema = build_schema([])
    assert schema["required"] == ["say"]
    assert "oneOf" not in schema
    assert "tool" not in schema["properties"]


def test_schema_with_tools_pins_their_names():
    schema = build_schema(["write_file", "read_file"])
    assert schema["properties"]["tool"]["enum"] == ["read_file", "write_file"]
    # The API refuses a top-level oneOf/anyOf, so the either-or rule cannot live
    # in the schema; it lives in parse_decision.
    assert "oneOf" not in schema
    assert "anyOf" not in schema


def test_a_shaped_schema_refuses_prose():
    schema = build_schema(["final_result"], require_tool=True)
    assert schema["required"] == ["tool"]
    assert "say" not in schema["properties"]
    assert schema["properties"]["tool"]["enum"] == ["final_result"]
    assert "oneOf" not in schema


def test_tool_call_is_read():
    decision = parse_decision({"tool": "bash", "arguments": {"cmd": "ls"}}, ["bash"])
    assert decision == ToolCall(tool_name="bash", arguments={"cmd": "ls"})


def test_answer_is_read():
    assert parse_decision({"say": "done"}, ["bash"]) == Answer(text="done")


def test_missing_arguments_become_an_empty_object():
    decision = parse_decision({"tool": "bash"}, ["bash"])
    assert decision == ToolCall(tool_name="bash", arguments={})


def test_a_tool_name_that_was_never_offered_is_refused():
    with pytest.raises(ProtocolError):
        parse_decision({"tool": "rm_rf", "arguments": {}}, ["bash"])


def test_naming_both_a_tool_and_an_answer_keeps_the_tool():
    decision = parse_decision(
        {"tool": "bash", "arguments": {}, "say": "thinking aloud"}, ["bash"]
    )
    assert isinstance(decision, ToolCall)


def test_neither_key_is_refused():
    with pytest.raises(ProtocolError):
        parse_decision({"thought": "hmm"}, ["bash"])


def test_a_non_object_is_refused():
    with pytest.raises(ProtocolError):
        parse_decision("say hi", [])


def test_decode_reads_a_fenced_object():
    assert decode('```json\n{"say": "hi"}\n```') == {"say": "hi"}


def test_decode_reads_an_object_with_padding():
    assert decode('Here you go:\n{"say": "hi"}\n') == {"say": "hi"}


def test_decode_refuses_prose():
    with pytest.raises(ProtocolError):
        decode("I would rather answer in prose.")
