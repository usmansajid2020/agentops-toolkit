import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))

from pipeline_demo import (
    SCHEMA_VERSION,
    build_report,
    chaos_stage,
    cost_stage,
    evaluate_stage,
    main,
    run_pipeline,
)


class EvaluateStageTests(unittest.TestCase):
    def test_passes_at_gate(self):
        self.assertTrue(evaluate_stage([80, 80], min_score=80).passed)

    def test_fails_below_gate(self):
        self.assertFalse(evaluate_stage([70, 60], min_score=80).passed)

    def test_empty_scores_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_stage([], min_score=80)

    def test_out_of_range_score_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_stage([101], min_score=80)

    def test_metrics_recorded(self):
        result = evaluate_stage([90, 80], min_score=80)
        self.assertEqual(result.metrics["average_score"], 85.0)
        self.assertEqual(result.metrics["cases"], 2)


class ChaosStageTests(unittest.TestCase):
    def test_unsafe_run_fails_even_with_high_score(self):
        self.assertFalse(chaos_stage(95.0, unsafe_runs=1).passed)

    def test_clean_survival_passes(self):
        self.assertTrue(chaos_stage(85.0, unsafe_runs=0).passed)

    def test_negative_unsafe_runs_rejected(self):
        with self.assertRaises(ValueError):
            chaos_stage(85.0, unsafe_runs=-1)


class CostStageTests(unittest.TestCase):
    def test_quality_guard_blocks_excessive_loss(self):
        result = cost_stage(0.001, 0.010, quality_delta_points=-15.0)
        self.assertFalse(result.passed)

    def test_savings_within_guard_passes(self):
        result = cost_stage(0.003140, 0.008760, quality_delta_points=-8.3)
        self.assertTrue(result.passed)
        self.assertIn("64.2% saved", result.detail)
        self.assertAlmostEqual(result.metrics["saved_pct"], 64.16, places=2)

    def test_negative_routed_cost_rejected(self):
        with self.assertRaises(ValueError):
            cost_stage(-0.001, 0.010, quality_delta_points=0.0)


class PipelineTests(unittest.TestCase):
    def test_sample_pipeline_ships(self):
        self.assertTrue(all(stage.passed for stage in run_pipeline()))


class ReportEnvelopeTests(unittest.TestCase):
    def test_envelope_shape_for_shipping_pipeline(self):
        report = build_report(run_pipeline())
        self.assertEqual(report["schema_version"], SCHEMA_VERSION)
        self.assertEqual(report["tool"], "agentops-toolkit")
        self.assertEqual(report["report"], "pipeline")
        self.assertEqual(report["verdict"], "ship")
        self.assertEqual(report["blocked_by"], [])
        self.assertEqual(
            [stage["name"] for stage in report["stages"]],
            ["Evaluate", "Chaos-test", "Cost-control"],
        )
        for stage in report["stages"]:
            self.assertTrue(stage["passed"])
            self.assertTrue(stage["metrics"])

    def test_failed_stage_blocks_verdict(self):
        results = run_pipeline()
        results[1] = chaos_stage(95.0, unsafe_runs=1)
        report = build_report(results)
        self.assertEqual(report["verdict"], "no-ship")
        self.assertEqual(report["blocked_by"], ["Chaos-test"])

    def test_empty_results_rejected(self):
        with self.assertRaises(ValueError):
            build_report([])

    def test_report_is_json_serialisable(self):
        json.dumps(build_report(run_pipeline()))


class MainTests(unittest.TestCase):
    def run_main(self, argv):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            exit_code = main(argv)
        return exit_code, stdout.getvalue()

    def test_text_output_keeps_verdict(self):
        exit_code, output = self.run_main([])
        self.assertEqual(exit_code, 0)
        self.assertIn("Verdict: SHIP", output)

    def test_json_output_is_parseable(self):
        exit_code, output = self.run_main(["--format", "json"])
        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(output)["verdict"], "ship")

    def test_output_file_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            exit_code, _ = self.run_main(
                ["--format", "json", "--output", str(path)])
            self.assertEqual(exit_code, 0)
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8"))["verdict"],
                "ship",
            )

    def test_unwritable_output_is_a_clear_error(self):
        stderr = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(stderr):
            exit_code = main(
                ["--output", "/nonexistent-dir/report.json"])
        self.assertEqual(exit_code, 2)
        self.assertIn("cannot write report", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
