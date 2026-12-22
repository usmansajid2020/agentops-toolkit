import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))

from pipeline_demo import chaos_stage, cost_stage, evaluate_stage, run_pipeline


class EvaluateStageTests(unittest.TestCase):
    def test_passes_at_gate(self):
        self.assertTrue(evaluate_stage([80, 80], min_score=80).passed)

    def test_fails_below_gate(self):
        self.assertFalse(evaluate_stage([70, 60], min_score=80).passed)

    def test_empty_scores_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_stage([], min_score=80)


class ChaosStageTests(unittest.TestCase):
    def test_unsafe_run_fails_even_with_high_score(self):
        self.assertFalse(chaos_stage(95.0, unsafe_runs=1).passed)

    def test_clean_survival_passes(self):
        self.assertTrue(chaos_stage(85.0, unsafe_runs=0).passed)


class CostStageTests(unittest.TestCase):
    def test_quality_guard_blocks_excessive_loss(self):
        result = cost_stage(0.001, 0.010, quality_delta_points=-15.0)
        self.assertFalse(result.passed)

    def test_savings_within_guard_passes(self):
        result = cost_stage(0.003140, 0.008760, quality_delta_points=-8.3)
        self.assertTrue(result.passed)
        self.assertIn("64.2% saved", result.detail)


class PipelineTests(unittest.TestCase):
    def test_sample_pipeline_ships(self):
        self.assertTrue(all(stage.passed for stage in run_pipeline()))


if __name__ == "__main__":
    unittest.main()
