# Roadmap

Direction for the toolkit, in rough order. Items land in the individual
tool repositories; this page tracks the whole.

- **Shared report format** — a common JSON envelope so evaluation, chaos
  and cost results can be rendered in one dashboard. The hub pipeline
  demo emits envelope schema 1.0 (see
  [report-format.md](report-format.md)); the individual tools adopting
  it natively is the remaining step.
- **Combined CI example** — the unified CLI (`agentops run`, see
  [unified-cli.md](unified-cli.md)) runs all three gates in one command
  with a single verdict; a worked pull-request workflow example posting
  that summary is the remaining step.
- **Real provider adapters** for cost routing beyond the demo providers,
  with pricing kept in configuration rather than code.
- **More chaos scenarios** — partial tool outages, stale cache responses,
  and multi-step tool chains where an early fault compounds.
- **Evaluation dataset tooling** — helpers to turn production failures
  into regression cases.

Not planned: an agent framework, model training, or a hosted service.
The tools stay local, dependency-light and CI-friendly.
