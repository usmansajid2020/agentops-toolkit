import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agentops_toolkit.cli import (ConfigError, Stage, build_report,
                                  load_config, main, run_stage,
                                  select_stages)


def py(code):
    return [sys.executable, "-c", code]


class ConfigTests(unittest.TestCase):
    def write_config(self, data):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8")
        handle.write(data if isinstance(data, str) else json.dumps(data))
        handle.close()
        return handle.name

    def test_defaults_cover_three_stages(self):
        stages = load_config(None)
        self.assertEqual([s.key for s in stages],
                         ["evaluate", "chaos", "cost"])

    def test_override_command_and_disable(self):
        path = self.write_config({"stages": {
            "evaluate": {"command": "make eval", "timeout": 60},
            "chaos": {"enabled": False}}})
        stages = {s.key: s for s in load_config(path)}
        self.assertEqual(stages["evaluate"].command, ["make", "eval"])
        self.assertEqual(stages["evaluate"].timeout, 60)
        self.assertFalse(stages["chaos"].enabled)

    def test_extra_stage_allowed_with_command(self):
        path = self.write_config({"stages": {
            "lint": {"command": ["ruff", "check", "."]}}})
        keys = [s.key for s in load_config(path)]
        self.assertIn("lint", keys)

    def test_extra_stage_without_command_rejected(self):
        path = self.write_config({"stages": {"lint": {}}})
        with self.assertRaises(ConfigError):
            load_config(path)

    def test_missing_config_file(self):
        with self.assertRaises(ConfigError):
            load_config("/nonexistent/agentops.json")

    def test_invalid_json(self):
        with self.assertRaises(ConfigError):
            load_config(self.write_config("{not json"))

    def test_unknown_setting_rejected(self):
        path = self.write_config({"stages": {"cost": {"bogus": 1}}})
        with self.assertRaises(ConfigError):
            load_config(path)

    def test_nonpositive_timeout_rejected(self):
        path = self.write_config({"stages": {"cost": {"timeout": 0}}})
        with self.assertRaises(ConfigError):
            load_config(path)

    def test_select_only_and_skip(self):
        stages = load_config(None)
        self.assertEqual(
            [s.key for s in select_stages(stages, ["chaos"], None)],
            ["chaos"])
        self.assertEqual(
            [s.key for s in select_stages(stages, None, ["chaos"])],
            ["evaluate", "cost"])

    def test_select_unknown_stage(self):
        with self.assertRaises(ConfigError):
            select_stages(load_config(None), ["nope"], None)

    def test_select_none_left(self):
        with self.assertRaises(ConfigError):
            select_stages(load_config(None), None,
                          ["evaluate", "chaos", "cost"])


class RunStageTests(unittest.TestCase):
    def stage(self, command, **kwargs):
        return Stage(key="evaluate", name="Evaluate", tool="harness",
                     command=command, **kwargs)

    def test_passing_command(self):
        outcome = run_stage(self.stage(py("pass")))
        self.assertTrue(outcome.passed)
        self.assertEqual(outcome.exit_code, 0)

    def test_failing_gate(self):
        outcome = run_stage(self.stage(py("raise SystemExit(1)")))
        self.assertFalse(outcome.passed)
        self.assertEqual(outcome.exit_code, 1)
        self.assertIsNone(outcome.error)

    def test_missing_command_is_error(self):
        outcome = run_stage(self.stage(["definitely-not-a-real-binary-xyz"]))
        self.assertFalse(outcome.passed)
        self.assertEqual(outcome.error, "command-not-found")

    def test_missing_cwd_is_error(self):
        outcome = run_stage(self.stage(py("pass"), cwd="/nonexistent/dir"))
        self.assertEqual(outcome.error, "cwd-not-found")
        self.assertIn("working directory not found", outcome.detail)

    def test_timeout_is_error(self):
        outcome = run_stage(self.stage(
            py("import time; time.sleep(5)"), timeout=0.2))
        self.assertEqual(outcome.error, "timeout")

    def test_report_metrics_collected(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "report.json"
            report.write_text(json.dumps(
                {"average_score": 91.5, "metrics": {"cases": 12}}))
            outcome = run_stage(self.stage(py("pass"), report=str(report)))
            self.assertEqual(outcome.metrics["average_score"], 91.5)
            self.assertEqual(outcome.metrics["cases"], 12)

    def test_unreadable_report_flagged_not_fatal(self):
        outcome = run_stage(self.stage(py("pass"),
                                       report="/nonexistent/r.json"))
        self.assertTrue(outcome.passed)
        self.assertIn("report_unreadable", outcome.metrics)


class ReportTests(unittest.TestCase):
    def test_verdict_ship_and_no_ship(self):
        ok = run_stage(Stage(key="a", name="Evaluate", tool="t",
                             command=py("pass")))
        bad = run_stage(Stage(key="b", name="Chaos-test", tool="t",
                              command=py("raise SystemExit(1)")))
        self.assertEqual(build_report([ok])["verdict"], "ship")
        report = build_report([ok, bad])
        self.assertEqual(report["verdict"], "no-ship")
        self.assertEqual(report["blocked_by"], ["Chaos-test"])
        self.assertEqual(report["schema_version"], "1.0")
        self.assertEqual(report["stages"][1]["metrics"]["exit_code"], 1)


class MainTests(unittest.TestCase):
    def test_demo_exits_zero(self):
        self.assertEqual(main(["demo"]), 0)

    def test_demo_json_output_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report.json"
            self.assertEqual(
                main(["demo", "--format", "json", "--output", str(out)]), 0)
            self.assertEqual(json.loads(out.read_text())["verdict"], "ship")

    def test_run_with_failing_stage_exits_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "agentops.json"
            config.write_text(json.dumps({"stages": {
                "evaluate": {"command": py("raise SystemExit(1)"), "cwd": "."},
                "chaos": {"enabled": False},
                "cost": {"enabled": False}}}))
            self.assertEqual(main(["run", "--config", str(config)]), 1)

    def test_run_missing_command_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "agentops.json"
            config.write_text(json.dumps({"stages": {
                "evaluate": {"command": ["no-such-binary-xyz"], "cwd": "."},
                "chaos": {"enabled": False},
                "cost": {"enabled": False}}}))
            self.assertEqual(main(["run", "--config", str(config)]), 2)

    def test_run_bad_config_exits_two(self):
        self.assertEqual(main(["run", "--config", "/nonexistent/x.json"]), 2)


if __name__ == "__main__":
    unittest.main()
