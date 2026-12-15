# zrb-cli-model

[![Test](https://github.com/state-alchemists/zrb-cli-model/actions/workflows/test.yml/badge.svg)](https://github.com/state-alchemists/zrb-cli-model/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/zrb-cli-model.svg)](https://pypi.org/project/zrb-cli-model/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A pydantic-ai `Model` whose answers come from `claude` or `agy` instead of an
API. zrb keeps its loop, its tools, its approval gate and its goal judge; the CLI
lends only the words.

```console
pip install zrb-cli-model
```


## Why this shape

A CLI is an agent, not a completion endpoint. Given a tool schema it will not
use it, and given a prompt it runs its own loop with its own tools. Two ways to
bridge that:

- **MCP** — serve zrb's tools and let the CLI's loop call them. The tools run,
  but the CLI decides when, and zrb's gates stop being in the path.
- **A forced decision** — give the CLI a JSON schema that is *call a tool, or
  answer*, and translate its reply into pydantic-ai parts. zrb's loop then runs
  the tool exactly as it runs a native model's tool call.

This package does the second. When the turn's agent declares an `output_type`,
the schema offers pydantic-ai's output tool beside the work's tools, so the
answer comes back in the shape the turn reads rather than as prose it rejects.
Both CLIs honor `--json-schema`:

```console
$ claude -p --json-schema '{"type":"object","properties":{"say":{"type":"string"}},"required":["say"]}' "Say hi."
{"say":"Hi!"}

$ agy --output-format json --json-schema '{…}' -p='Say hi.'
{"status":"SUCCESS","structured_output":{"say":"Hi!"},"usage":{…}}
```

## Use

```python
from zrb_cli_model import CliModel, ClaudeDriver

model = CliModel(ClaudeDriver(), system_prompt_file="/tmp/tara-system.txt")
```

Inside zrb, nothing in zrb changes — `install()` wraps the public getter borg
already uses:

```python
import zrb_cli_model.hook
zrb_cli_model.hook.install()          # from borg's zrb_init.py, one line
```

then

```console
ZRB_CLI_MODEL=claude zrb llm chat
```

| Environment variable | Meaning |
|---|---|
| `ZRB_CLI_MODEL` | `claude` or `agy`; unset leaves zrb exactly as it was |
| `ZRB_CLI_MODEL_BINARY` | path to the binary, if it is not on `PATH` |
| `ZRB_CLI_MODEL_NAME` | the model name reported to zrb and the usage log |
| `ZRB_CLI_MODEL_SYSTEM_PROMPT` | file whose text replaces the CLI's own prompt (claude only) |

## What it does not do, yet

- **Nothing streams in real time.** The CLI returns one object, so the reply
  arrives whole; `request_stream` replays it as start/delta events so a
  streaming consumer still works.
- **The history is re-sent every round.** Cheaper would be resuming the CLI's
  session, but zrb compacts and re-injects live context, and a resumed copy
  would drift from it silently.
- **agy gets no system prompt.** It has no flag for one; its harness prompt sits
  above whatever you pass. Claude first, for that reason.
- **Each round pays the CLI's own overhead** — measured at roughly 10k tokens on
  agy and 24k on Claude Code for a one-word turn, before zrb's history arrives.

## Tests

```console
python -m pytest                     # unit tests, no network
ZRB_CLI_MODEL_E2E=1 python -m pytest -m integration   # runs the real binary
```

## Releasing

Publishing runs on a tag, never from a laptop. Bump `version` in
`pyproject.toml`, add the entry to `CHANGELOG.md`, merge to `main`, then:

```bash
git tag v0.1.3
git push origin v0.1.3
```

The workflow checks the tag against `pyproject.toml`, runs ruff and the suite,
builds, and uploads. There is no token anywhere: PyPI's trusted publisher holds
the trust, and the job proves it with an OIDC token.

Two fields on PyPI must match this repository, or the upload is refused with
`invalid-publisher`:

| Field | Value |
| --- | --- |
| Repository | `state-alchemists/zrb-cli-model` |
| Workflow | `release.yml` |

The Environment field is blank on PyPI, and blank means any: warehouse's
`_check_environment` returns `True` when the publisher has no environment, so a
job that declares `pypi` — this one does — still publishes. Filling the field in
would make the environment a third requirement, and the job's `pypi` block is
where a required-reviewer rule would go if a human gate is ever wanted before an
upload that cannot be undone.

A version cannot be withdrawn from PyPI, so a wrong tag is fixed by publishing
the next one, not by deleting the old.
