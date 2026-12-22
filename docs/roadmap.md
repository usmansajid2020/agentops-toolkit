# Roadmap

Direction for the toolkit, in rough order. Items land in the individual
tool repositories; this page tracks the whole.

- **Shared report format** — a common JSON envelope so evaluation, chaos
  and cost results can be rendered in one dashboard.
- **Combined CI example** — a documented pipeline that runs all three
  gates on a pull request and posts a single summary.
- **Real provider adapters** for cost routing beyond the demo providers,
  with pricing kept in configuration rather than code.
- **More chaos scenarios** — partial tool outages, stale cache responses,
  and multi-step tool chains where an early fault compounds.
- **Evaluation dataset tooling** — helpers to turn production failures
  into regression cases.

Not planned: an agent framework, model training, or a hosted service.
The tools stay local, dependency-light and CI-friendly.
