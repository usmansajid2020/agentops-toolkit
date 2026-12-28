# agentops-toolkit

AgentOps is the operational side of running AI agents in production:
proving an agent is good enough to ship, proving it survives the failures
production will throw at it, and keeping its model bill under control once
it is live. This repository is the hub for three small, focused tools that
cover those three jobs. Each tool lives in its own repository, runs
locally with no API key, and gates CI with its exit code.

| Stage | Tool | What it does |
| --- | --- | --- |
| 1. Evaluate | [AI_Agent_Evaluation_Harness](https://github.com/usmansajid2020/AI_Agent_Evaluation_Harness) | Scores agent runs against a dataset and fails the build below a `--min-score` gate |
| 2. Chaos-test | [agentchaos](https://github.com/usmansajid2020/agentchaos) | Injects tool timeouts, errors, malformed and malicious tool output, latency and cost explosions, then scores recovery |
| 3. Route & control cost | [llm-cost-autopilot](https://github.com/usmansajid2020/llm-cost-autopilot) | Routes each request to the cheapest model tier that fits, caches repeats, enforces per-team budgets |

## How they fit together

```text
  build ──► evaluate ──► chaos-test ──► deploy ──► route / cost-control
              │              │                          │
         score gate     survival score           budget + quality guard
         (CI fails      (CI fails on             (per-team caps,
          below bar)     unsafe actions)          savings report)
```

1. **Evaluate first.** Before anything else, measure whether the agent
   answers correctly on a representative dataset. The evaluation harness
   turns that into a number and a CI gate, so quality regressions are
   caught on the pull request, not by users.
2. **Then break it on purpose.** A correct agent can still fall over when
   a tool times out, returns garbage, or returns third-party content that
   tries to steer it. agentchaos makes those failures reproducible and
   scores whether the agent recovered, degraded, failed, or took an unsafe
   action.
3. **Then run it cheaply.** Once the agent is live, most requests do not
   need the most expensive model. llm-cost-autopilot classifies request
   complexity, routes to the cheapest capable tier, serves repeats from
   cache, and enforces budgets — with a quality guard that compares routed
   answers against an always-premium baseline so savings never silently
   eat quality.

The loop closes: production traffic and incidents become new evaluation
cases and new chaos scenarios.

## Combined quickstart

Each tool is independent; install only what you need. All three are
Python 3.10+, standard library only, and their demos need no API key.

```bash
# 1. Evaluate: score the starter dataset, gate CI at 80
git clone https://github.com/usmansajid2020/AI_Agent_Evaluation_Harness
cd AI_Agent_Evaluation_Harness
python -m agent_eval.cli run --dataset datasets/starter.jsonl \
  --agent-command python examples/echo_agent.py --min-score 80

# 2. Chaos-test: run the bundled fault suite
git clone https://github.com/usmansajid2020/agentchaos
cd agentchaos
PYTHONPATH=src python3 -m agentchaos demo   # exits 1: demo agent fails the gate on purpose

# 3. Cost-control: simulate routing, caching and budgets
git clone https://github.com/usmansajid2020/llm-cost-autopilot
cd llm-cost-autopilot
python3 -m llm_cost_autopilot demo
python3 -m llm_cost_autopilot eval          # routed vs always-premium quality guard
```

## One command for all three gates

The unified CLI in this repository runs the three stages as one pipeline
and prints a single ship / no-ship verdict (exit 0/1 for CI, 2 when the
run itself could not be performed):

```bash
PYTHONPATH=src python3 -m agentops_toolkit demo   # sample stages, nothing to clone
pip install . && agentops run                     # real tools, cloned next to this repo
agentops run --config examples/agentops.json --format json --output report.json
```

Stage commands, working directories, timeouts and report files are
configurable per stage, extra gates can join the same verdict, and
`--only`/`--skip` select stages. See
[docs/unified-cli.md](docs/unified-cli.md).

To see the three stages as one pipeline with sample data, run the demo in
this repository:

```bash
python3 examples/pipeline_demo.py
```

It walks a sample agent through an evaluation gate, a chaos survival
score, and a cost-routing summary, and prints a single ship / no-ship
verdict. The numbers are sample data illustrating the workflow, not
measurements of a real agent.

For CI jobs and dashboards, the same verdict is available as a
machine-readable JSON envelope instead of text to scrape:

```bash
python3 examples/pipeline_demo.py --format json
python3 examples/pipeline_demo.py --format json --output report.json
```

The envelope carries the verdict, the stages blocking it, and each
stage's metrics and gate thresholds. See
[docs/report-format.md](docs/report-format.md) for the schema.

## Scope and limitations

- This hub contains no agent framework; its only code is the unified CLI
  runner and the pipeline demo. The three tools are deliberately
  independent so each can be adopted alone, and the CLI trusts each
  stage's exit code rather than re-scoring anything.
- The tools target the operational layer (evaluation, resilience, cost),
  not model training, prompt authoring, or orchestration.
- Demo providers and sample data are deterministic simulations. Savings,
  scores and quality numbers in demos illustrate the mechanics; measure
  against your own traffic and models before drawing conclusions.
- Each tool documents its own limitations in its repository.

## Docs

- [Overview and architecture](docs/overview.md) — how the stages connect
  and where each tool's responsibility ends.
- [Unified CLI](docs/unified-cli.md) — run all three gates in one
  command, configuration and exit codes.
- [Report format](docs/report-format.md) — the shared JSON envelope for
  pipeline verdicts.
- [Roadmap](docs/roadmap.md) — what is planned across the toolkit.

## Contributing

Issues and pull requests are welcome in this repository for the hub and
docs, and in each tool's repository for the tool itself. Keep changes
focused, add tests for new behaviour, and make sure the demo still runs
with no API key:

```bash
python3 -m unittest discover -s tests -v
```

## Licence

MIT — see [LICENSE](LICENSE).
