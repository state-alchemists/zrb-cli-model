# Changelog

## 0.1.5

- **Fix: a shaped turn's schema still allowed prose.** 0.1.4 offered the output
  tool, and `claude` answered in `say` anyway — the schema kept `say` beside
  `tool`, nothing required `tool`, and the CLI took the legal path. pydantic-ai
  rejected the text and asked again; the same prose came back three times.
  A shaped turn's schema now has no `say` and requires `tool`, and the reply
  rule says so. Two live rounds against the real binary returned `SpokenReply`
  in 5.6 s and 4.5 s, with no retries.

## 0.1.4

- **Fix: an agent with an `output_type` failed every round.** pydantic-ai keeps a
  shaped turn's answer out of `function_tools`: it arrives as an output tool
  (`final_result`) in `output_tools`. `CliModel` read only `function_tools`, so
  the CLI was handed a schema offering no way to answer, replied in prose, and
  the turn raised `UnexpectedModelBehavior` after spending its retries. The
  output tool is now in the schema, in the tool catalog and in the reply rule,
  and its call is accepted as a tool call. This is what broke the voice turn
  (`SpokenReply`) and every judge built from an output type.

## 0.1.3

- **Publishing runs on a tag, not on a laptop.** Pushing `v*` runs
  `.github/workflows/release.yml`: it refuses a tag whose version disagrees with
  `pyproject.toml`, runs ruff and the suite, builds, and uploads through PyPI's
  trusted publisher. No token is stored anywhere; the OIDC token proves the
  repository and the workflow file.
- **Nothing in the library changed.** This release exists to run that pipeline
  end to end for the first time.

## 0.1.2

- **Fix: a round on `claude` reported no tokens and no cost.** The driver passed
  `--json-schema` without `--output-format json`, so `claude -p` printed the bare
  decision and zrb filed every round as 0 input / 0 output / 0 cache. It now asks
  for the envelope and reads `usage` from it.
- **The bill the CLI reports reaches the usage zrb records.** `Report` carries a
  `cost`, the claude driver reads `total_cost_usd`, and `CliModel` sets
  `RequestUsage.cost` from it. pydantic-ai never overwrites a cost already set,
  and its own price table cannot know `cli-claude`, so this is the only way the
  cost column stops being empty. Where the CLI reports none, the cost stays
  `None` — unpriced, not free.

## 0.1.1

- `Requires-Python` is now `>=3.11`, which is what `pydantic-ai-slim` 2.77
  declares. 0.1.0 said `>=3.10`, so a 3.10 interpreter got as far as resolving
  dependencies before failing. Nothing else changed.

## 0.1.0

First release.

- `CliModel`, a pydantic-ai `Model` whose decisions come from a CLI (`claude` or
  `agy`) instead of an API call.
- `ClaudeDriver` and `AgyDriver`, both built on a forced JSON decision: the CLI
  either calls one of the tools on offer or answers in prose.
- `zrb_cli_model.hook.install()`, which wraps zrb's `model_resolver.model_getter`
  so `ZRB_CLI_MODEL=claude` swaps the model and an unset variable changes
  nothing.
- The conversation is replayed to the CLI each round rather than resumed, so a
  compaction inside zrb cannot leave the two sides describing different
  histories.
