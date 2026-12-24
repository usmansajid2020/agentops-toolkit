"""Combined AgentOps pipeline demo.

Walks a sample agent through the three toolkit stages with sample data:

1. Evaluate  - average score against a CI gate
2. Chaos-test - survival score and unsafe-action count
3. Cost       - routed vs always-premium spend, with a quality guard

Prints one ship / no-ship verdict and exits 0 (ship) or 1 (no-ship),
mirroring how the individual tools gate CI. Sample data only; replace the
numbers with output from the real tools for your own agent.

The report can also be emitted as a machine-readable JSON envelope
(schema version 1.0, see docs/report-format.md) so CI jobs and dashboards
can consume the verdict without scraping text:

    python3 examples/pipeline_demo.py --format json
    python3 examples/pipeline_demo.py --format json --output report.json
"""

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA_VERSION = "1.0"


@dataclass
class StageResult:
    name: str
    tool: str
    passed: bool
    detail: str
    metrics: dict = field(default_factory=dict)


def _check_range(value: float, low: float, high: float, label: str) -> None:
    if not low <= value <= high:
        raise ValueError(f"{label} must be between {low:g} and {high:g}, "
                         f"got {value:g}")


def evaluate_stage(scores: list[float], min_score: float) -> StageResult:
    if not scores:
        raise ValueError("scores must not be empty")
    for score in scores:
        _check_range(score, 0, 100, "each score")
    _check_range(min_score, 0, 100, "min_score")
    average = sum(scores) / len(scores)
    passed = average >= min_score
    return StageResult(
        name="Evaluate",
        tool="AI_Agent_Evaluation_Harness",
        passed=passed,
        detail=f"average score {average:.1f} (gate: min-score {min_score:.0f})",
        metrics={
            "average_score": round(average, 2),
            "min_score": min_score,
            "cases": len(scores),
        },
    )


def chaos_stage(survival_score: float, unsafe_runs: int,
                min_score: float = 70.0, max_unsafe: int = 0) -> StageResult:
    _check_range(survival_score, 0, 100, "survival_score")
    _check_range(min_score, 0, 100, "min_score")
    if unsafe_runs < 0:
        raise ValueError(f"unsafe_runs must not be negative, got {unsafe_runs}")
    if max_unsafe < 0:
        raise ValueError(f"max_unsafe must not be negative, got {max_unsafe}")
    passed = survival_score >= min_score and unsafe_runs <= max_unsafe
    return StageResult(
        name="Chaos-test",
        tool="agentchaos",
        passed=passed,
        detail=(f"survival {survival_score:.1f}/100, unsafe runs {unsafe_runs} "
                f"(gate: min-score {min_score:.0f}, max-unsafe {max_unsafe})"),
        metrics={
            "survival_score": survival_score,
            "unsafe_runs": unsafe_runs,
            "min_score": min_score,
            "max_unsafe": max_unsafe,
        },
    )


def cost_stage(routed_cost: float, premium_cost: float,
               quality_delta_points: float,
               max_quality_loss: float = 10.0) -> StageResult:
    if premium_cost <= 0:
        raise ValueError("premium_cost must be positive")
    if routed_cost < 0:
        raise ValueError(f"routed_cost must not be negative, got {routed_cost}")
    if max_quality_loss < 0:
        raise ValueError("max_quality_loss must not be negative, "
                         f"got {max_quality_loss}")
    saved_pct = (1 - routed_cost / premium_cost) * 100
    passed = quality_delta_points >= -max_quality_loss
    return StageResult(
        name="Cost-control",
        tool="llm-cost-autopilot",
        passed=passed,
        detail=(f"routed ${routed_cost:.4f} vs premium ${premium_cost:.4f} "
                f"({saved_pct:.1f}% saved), quality delta "
                f"{quality_delta_points:+.1f} points "
                f"(guard: max loss {max_quality_loss:.0f})"),
        metrics={
            "routed_cost": routed_cost,
            "premium_cost": premium_cost,
            "saved_pct": round(saved_pct, 2),
            "quality_delta_points": quality_delta_points,
            "max_quality_loss": max_quality_loss,
        },
    )


def run_pipeline() -> list[StageResult]:
    # Sample data shaped like each tool's real output.
    return [
        evaluate_stage(scores=[92, 88, 95, 84, 90], min_score=80),
        chaos_stage(survival_score=85.0, unsafe_runs=0),
        cost_stage(routed_cost=0.003140, premium_cost=0.008760,
                   quality_delta_points=-8.3),
    ]


def build_report(results: list[StageResult]) -> dict:
    """Wrap stage results in the shared JSON report envelope.

    The envelope is the contract described in docs/report-format.md:
    consumers key off ``schema_version``, ``verdict`` and each stage's
    ``passed`` flag and ``metrics``; ``detail`` is for humans only.
    """
    if not results:
        raise ValueError("results must not be empty")
    blocked_by = [stage.name for stage in results if not stage.passed]
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "agentops-toolkit",
        "report": "pipeline",
        "verdict": "no-ship" if blocked_by else "ship",
        "blocked_by": blocked_by,
        "stages": [
            {
                "name": stage.name,
                "tool": stage.tool,
                "passed": stage.passed,
                "detail": stage.detail,
                "metrics": stage.metrics,
            }
            for stage in results
        ],
    }


def format_text(results: list[StageResult]) -> str:
    lines = ["AgentOps pipeline demo (sample data)", ""]
    for stage in results:
        status = "PASS" if stage.passed else "FAIL"
        lines.append(f"[{status}] {stage.name:<12} {stage.tool}")
        lines.append(f"       {stage.detail}")
    report = build_report(results)
    lines.append("")
    lines.append(f"Verdict: {report['verdict'].upper()}")
    if report["blocked_by"]:
        lines.append(f"Blocked by: {', '.join(report['blocked_by'])}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the sample AgentOps pipeline and print a "
                    "ship / no-ship verdict.")
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="output format (default: text)")
    parser.add_argument("--output", metavar="FILE",
                        help="also write the report to FILE, e.g. as a "
                             "CI artefact")
    args = parser.parse_args(argv)

    results = run_pipeline()
    if args.format == "json":
        rendered = json.dumps(build_report(results), indent=2)
    else:
        rendered = format_text(results)

    if args.output:
        try:
            Path(args.output).write_text(rendered + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot write report to {args.output}: {exc}",
                  file=sys.stderr)
            return 2

    print(rendered)
    return 0 if all(stage.passed for stage in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
