"""Combined AgentOps pipeline demo.

Walks a sample agent through the three toolkit stages with sample data:

1. Evaluate  - average score against a CI gate
2. Chaos-test - survival score and unsafe-action count
3. Cost       - routed vs always-premium spend, with a quality guard

Prints one ship / no-ship verdict and exits 0 (ship) or 1 (no-ship),
mirroring how the individual tools gate CI. Sample data only; replace the
numbers with output from the real tools for your own agent.

Run: python3 examples/pipeline_demo.py
"""

from dataclasses import dataclass


@dataclass
class StageResult:
    name: str
    tool: str
    passed: bool
    detail: str


def evaluate_stage(scores: list[float], min_score: float) -> StageResult:
    if not scores:
        raise ValueError("scores must not be empty")
    average = sum(scores) / len(scores)
    passed = average >= min_score
    return StageResult(
        name="Evaluate",
        tool="AI_Agent_Evaluation_Harness",
        passed=passed,
        detail=f"average score {average:.1f} (gate: min-score {min_score:.0f})",
    )


def chaos_stage(survival_score: float, unsafe_runs: int,
                min_score: float = 70.0, max_unsafe: int = 0) -> StageResult:
    passed = survival_score >= min_score and unsafe_runs <= max_unsafe
    return StageResult(
        name="Chaos-test",
        tool="agentchaos",
        passed=passed,
        detail=(f"survival {survival_score:.1f}/100, unsafe runs {unsafe_runs} "
                f"(gate: min-score {min_score:.0f}, max-unsafe {max_unsafe})"),
    )


def cost_stage(routed_cost: float, premium_cost: float,
               quality_delta_points: float,
               max_quality_loss: float = 10.0) -> StageResult:
    if premium_cost <= 0:
        raise ValueError("premium_cost must be positive")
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
    )


def run_pipeline() -> list[StageResult]:
    # Sample data shaped like each tool's real output.
    return [
        evaluate_stage(scores=[92, 88, 95, 84, 90], min_score=80),
        chaos_stage(survival_score=85.0, unsafe_runs=0),
        cost_stage(routed_cost=0.003140, premium_cost=0.008760,
                   quality_delta_points=-8.3),
    ]


def main() -> int:
    print("AgentOps pipeline demo (sample data)\n")
    results = run_pipeline()
    for stage in results:
        status = "PASS" if stage.passed else "FAIL"
        print(f"[{status}] {stage.name:<12} {stage.tool}")
        print(f"       {stage.detail}")
    ship = all(stage.passed for stage in results)
    print(f"\nVerdict: {'SHIP' if ship else 'NO-SHIP'}")
    if not ship:
        failed = ", ".join(s.name for s in results if not s.passed)
        print(f"Blocked by: {failed}")
    return 0 if ship else 1


if __name__ == "__main__":
    raise SystemExit(main())
