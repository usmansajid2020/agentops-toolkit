# Overview

The toolkit splits agent operations into three questions, each owned by
one tool:

1. **Is it good enough?** —
   [AI_Agent_Evaluation_Harness](https://github.com/usmansajid2020/AI_Agent_Evaluation_Harness)
   runs the agent against a dataset, scores correctness, criteria,
   repeatability and latency, detects regressions against a baseline, and
   gates CI with `--min-score`.
2. **Does it survive production?** —
   [agentchaos](https://github.com/usmansajid2020/agentchaos) wraps the
   agent's tool layer and injects timeouts, errors, malformed output,
   malicious/injected tool output, latency spikes and cost explosions.
   Each scenario is scored recovered, degraded, failed or unsafe.
3. **What does it cost to run?** —
   [llm-cost-autopilot](https://github.com/usmansajid2020/llm-cost-autopilot)
   classifies request complexity, routes to the cheapest capable model
   tier, caches repeats, enforces per-team budgets, and compares routed
   quality against an always-premium baseline.

## Boundaries

- No shared code or shared configuration format. The contract between
  stages is the exit code and the report, so any stage can be replaced by
  another tool that honours the same gate.
- None of the tools calls a model provider in its demo; evaluation runs
  your agent command, chaos testing wraps your tool layer, and cost
  routing ships with deterministic demo providers. Wire in real providers
  per each tool's README.
- The hub (this repository) is documentation and a combined example only.

## Suggested adoption order

Start with evaluation — without a score, the other two stages have
nothing to protect. Add chaos testing once the agent calls real tools.
Add cost routing when traffic or the model bill becomes visible.
