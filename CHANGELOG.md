# Changelog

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
