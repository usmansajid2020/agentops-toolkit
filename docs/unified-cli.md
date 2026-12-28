# Unified CLI

`agentops` runs the three toolkit gates — evaluation, chaos testing and
cost control — as one pipeline and prints a single ship / no-ship verdict,
instead of three separate commands whose results you stitch together by
hand. It is a thin runner: each stage is still the individual tool gating
on its own exit code, so anything that can gate CI can be a stage.

## Quickstart

No sibling repositories needed for the demo:

```bash
PYTHONPATH=src python3 -m agentops_toolkit demo
PYTHONPATH=src python3 -m agentops_toolkit demo --format json
```

Or install it and get the `agentops` command:

```bash
pip install .
agentops demo
```

## Running the real tools

With the three tool repositories cloned next to this one
(`../AI_Agent_Evaluation_Harness`, `../agentchaos`,
`../llm-cost-autopilot`), the defaults already point at them:

```bash
agentops run
agentops run --only evaluate --only chaos
agentops run --skip cost --format json --output report.json
```

Note the chaos default runs the agentchaos demo, which fails its gate on
purpose — point it at your own agent in the config for a real run.

## Configuration

Pass `--config agentops.json` to override any stage. Every field is
optional; see [examples/agentops.json](../examples/agentops.json):

```json
{
  "stages": {
    "evaluate": {
      "command": "python3 -m agent_eval.cli run --dataset datasets/starter.jsonl --min-score 80",
      "cwd": "../AI_Agent_Evaluation_Harness",
      "report": "eval-report.json",
      "timeout": 300
    },
    "chaos": {"enabled": false}
  }
}
```

- `command` — string (split like a shell line) or list of arguments.
- `cwd` — working directory for the stage.
- `env` — extra environment variables, merged over the current ones.
- `report` — path to a JSON report the stage writes; its `metrics` (and
  `verdict` / score fields) are folded into the pipeline report. An
  unreadable report is flagged in the output, never fatal.
- `timeout` — seconds before the stage is killed (default 600).
- `enabled` — set `false` to drop a stage.

Stage keys beyond `evaluate`, `chaos` and `cost` are allowed, so extra
gates (lint, security scan, your own checks) can join the same verdict —
they just need a `command`.

## Exit codes and output

| Code | Meaning |
| --- | --- |
| 0 | Every selected stage passed — verdict `ship` |
| 1 | A stage failed its gate — verdict `no-ship`, `blocked_by` names it |
| 2 | The run could not be performed: bad config, missing command, timeout, unwritable `--output` |

`--format json` emits the shared report envelope (schema 1.0, see
[report-format.md](report-format.md)) with each stage's exit code and
duration in its metrics, ready for CI artefacts and dashboards. Stage
output itself goes to your terminal unchanged, so the individual tools'
own reports stay visible above the verdict.

## Limitations

- Stages run sequentially in config order; there is no parallelism or
  dependency graph.
- The CLI trusts each stage's exit code. It does not re-score anything —
  a stage that exits 0 passes, whatever it printed.
- Report metrics are copied, not validated against a per-tool schema.
