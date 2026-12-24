# Report format

The three tools gate CI with their exit codes, but a dashboard or a
pull-request summary needs the numbers behind the verdict. The shared
report envelope is a small JSON shape that wraps one pipeline run —
evaluation, chaos testing and cost control — so consumers parse one
format instead of scraping three tools' text output.

Generate one from the combined demo:

```bash
python3 examples/pipeline_demo.py --format json
python3 examples/pipeline_demo.py --format json --output report.json
```

The demo numbers are sample data. The envelope is the contract; feed it
real stage results from the individual tools for your own agent.

## Envelope (schema version 1.0)

```json
{
  "schema_version": "1.0",
  "tool": "agentops-toolkit",
  "report": "pipeline",
  "verdict": "ship",
  "blocked_by": [],
  "stages": [
    {
      "name": "Evaluate",
      "tool": "AI_Agent_Evaluation_Harness",
      "passed": true,
      "detail": "average score 89.8 (gate: min-score 80)",
      "metrics": {"average_score": 89.8, "min_score": 80, "cases": 5}
    },
    {
      "name": "Chaos-test",
      "tool": "agentchaos",
      "passed": true,
      "detail": "survival 85.0/100, unsafe runs 0 (gate: min-score 70, max-unsafe 0)",
      "metrics": {
        "survival_score": 85.0,
        "unsafe_runs": 0,
        "min_score": 70.0,
        "max_unsafe": 0
      }
    },
    {
      "name": "Cost-control",
      "tool": "llm-cost-autopilot",
      "passed": true,
      "detail": "routed $0.0031 vs premium $0.0088 (64.2% saved), quality delta -8.3 points (guard: max loss 10)",
      "metrics": {
        "routed_cost": 0.00314,
        "premium_cost": 0.00876,
        "saved_pct": 64.16,
        "quality_delta_points": -8.3,
        "max_quality_loss": 10.0
      }
    }
  ]
}
```

## Fields

| Field | Meaning |
| --- | --- |
| `schema_version` | Envelope version. Consumers should check the major version and ignore unknown fields. |
| `tool` | Producer of the report (`agentops-toolkit` for the combined pipeline). |
| `report` | Report kind (`pipeline`). |
| `verdict` | `ship` when every stage passed, otherwise `no-ship`. Mirrors the exit code: 0 for `ship`, 1 for `no-ship`. |
| `blocked_by` | Names of the stages that failed, in pipeline order. Empty when the verdict is `ship`. |
| `stages[].name` | Stage name: `Evaluate`, `Chaos-test` or `Cost-control`. |
| `stages[].tool` | Repository that owns the stage. |
| `stages[].passed` | Whether the stage met its gate. |
| `stages[].detail` | One-line human summary. Wording may change; do not parse it. |
| `stages[].metrics` | The numbers behind the gate, including the thresholds they were judged against. Keys are stage-specific and documented in the table below. |

## Stage metrics

- **Evaluate**: `average_score`, `min_score` (the gate), `cases`.
- **Chaos-test**: `survival_score`, `unsafe_runs`, `min_score` and
  `max_unsafe` (the gates).
- **Cost-control**: `routed_cost`, `premium_cost`, `saved_pct`,
  `quality_delta_points`, `max_quality_loss` (the guard).

## Compatibility

Within a major schema version, fields are only added, never removed or
renamed, and `detail` wording is explicitly unstable. A breaking change
bumps the major version. The text output of the demo is for humans and
carries no compatibility promise.
