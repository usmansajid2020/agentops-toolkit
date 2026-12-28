"""Run the evaluation, chaos and cost gates as one pipeline.

The three toolkit stages live in their own repositories and each gates CI
with its exit code. This CLI runs them (or any commands you configure) in
order, collects each stage's exit code and optional JSON report, and prints
a single ship / no-ship verdict in the shared report envelope
(schema 1.0, see docs/report-format.md).

Quickstart, no other repositories needed:

    PYTHONPATH=src python3 -m agentops_toolkit demo
    PYTHONPATH=src python3 -m agentops_toolkit run --config examples/agentops.json

Exit codes: 0 = every selected stage passed, 1 = a stage failed its gate,
2 = the run itself could not be performed (bad config, missing command,
timeout, unwritable output).
"""

import argparse
import json
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__

SCHEMA_VERSION = "1.0"
DEFAULT_TIMEOUT = 600

# Stage name -> (display name, tool repository, default command).
# Defaults assume the three tool repositories are cloned next to this one
# and run from their own directories; override any of them in the config.
DEFAULT_STAGES = {
    "evaluate": {
        "name": "Evaluate",
        "tool": "AI_Agent_Evaluation_Harness",
        "command": [
            sys.executable, "-m", "agent_eval.cli", "run",
            "--dataset", "datasets/starter.jsonl",
            "--agent-command", f"{sys.executable} examples/echo_agent.py",
            "--min-score", "80",
        ],
        "cwd": "../AI_Agent_Evaluation_Harness",
    },
    "chaos": {
        "name": "Chaos-test",
        "tool": "agentchaos",
        "command": [sys.executable, "-m", "agentchaos", "demo"],
        "cwd": "../agentchaos",
        "env": {"PYTHONPATH": "src"},
    },
    "cost": {
        "name": "Cost-control",
        "tool": "llm-cost-autopilot",
        "command": [sys.executable, "-m", "llm_cost_autopilot", "eval"],
        "cwd": "../llm-cost-autopilot",
    },
}


class ConfigError(ValueError):
    """The configuration cannot be used; the message says why."""


@dataclass
class Stage:
    key: str
    name: str
    tool: str
    command: list
    cwd: str | None = None
    env: dict = field(default_factory=dict)
    report: str | None = None
    timeout: float = DEFAULT_TIMEOUT
    enabled: bool = True


@dataclass
class StageOutcome:
    stage: Stage
    passed: bool
    exit_code: int | None
    detail: str
    duration_seconds: float
    metrics: dict = field(default_factory=dict)
    error: str | None = None


def _as_command(value, key: str) -> list:
    if isinstance(value, str):
        parts = shlex.split(value)
    elif isinstance(value, list) and all(isinstance(p, str) for p in value):
        parts = list(value)
    else:
        raise ConfigError(
            f"stage '{key}': command must be a string or a list of strings")
    if not parts:
        raise ConfigError(f"stage '{key}': command must not be empty")
    return parts


def load_config(path: str | None) -> list[Stage]:
    """Build the stage list from defaults, overridden by a JSON config.

    Config shape (every field optional per stage)::

        {"stages": {"evaluate": {"command": "...", "cwd": "...",
                                 "report": "eval-report.json",
                                 "timeout": 300, "enabled": true},
                    "chaos": {"enabled": false}}}

    Unknown stage keys are allowed, so the pipeline can gate on extra
    commands (lint, security scan, ...) alongside the three toolkit stages.
    """
    overrides = {}
    if path is not None:
        try:
            raw = Path(path).read_text(encoding="utf-8")
        except OSError as exc:
            raise ConfigError(f"cannot read config {path}: {exc}") from exc
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ConfigError(f"config {path} is not valid JSON: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(
                data.get("stages", {}), dict):
            raise ConfigError(
                f"config {path} must be a JSON object with a 'stages' object")
        overrides = data.get("stages", {})

    stages = []
    keys = list(DEFAULT_STAGES) + [k for k in overrides
                                   if k not in DEFAULT_STAGES]
    for key in keys:
        base = dict(DEFAULT_STAGES.get(key, {}))
        override = overrides.get(key, {})
        if not isinstance(override, dict):
            raise ConfigError(f"stage '{key}': settings must be an object")
        unknown = set(override) - {"name", "tool", "command", "cwd", "env",
                                   "report", "timeout", "enabled"}
        if unknown:
            raise ConfigError(
                f"stage '{key}': unknown setting(s): "
                + ", ".join(sorted(unknown)))
        base.update(override)
        if "command" not in base:
            raise ConfigError(
                f"stage '{key}': no command configured and no default exists")
        timeout = base.get("timeout", DEFAULT_TIMEOUT)
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ConfigError(f"stage '{key}': timeout must be positive")
        env = base.get("env", {})
        if not isinstance(env, dict) or not all(
                isinstance(v, str) for v in env.values()):
            raise ConfigError(f"stage '{key}': env must map names to strings")
        stages.append(Stage(
            key=key,
            name=base.get("name", key),
            tool=base.get("tool", key),
            command=_as_command(base["command"], key),
            cwd=base.get("cwd"),
            env=dict(env),
            report=base.get("report"),
            timeout=float(timeout),
            enabled=bool(base.get("enabled", True)),
        ))
    return stages


def select_stages(stages: list[Stage], only: list | None,
                  skip: list | None) -> list[Stage]:
    known = {stage.key for stage in stages}
    for label, chosen in (("--only", only), ("--skip", skip)):
        for key in chosen or []:
            if key not in known:
                raise ConfigError(
                    f"{label}: unknown stage '{key}' "
                    f"(known: {', '.join(sorted(known))})")
    selected = [s for s in stages if s.enabled]
    if only:
        selected = [s for s in selected if s.key in only]
    if skip:
        selected = [s for s in selected if s.key not in skip]
    if not selected:
        raise ConfigError("no stages selected; enable at least one stage")
    return selected


def _read_report(stage: Stage) -> dict:
    """Best-effort metrics from a stage's JSON report file."""
    if not stage.report:
        return {}
    report_path = Path(stage.report)
    if stage.cwd and not report_path.is_absolute():
        report_path = Path(stage.cwd) / report_path
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"report_unreadable": str(report_path)}
    if not isinstance(data, dict):
        return {"report_unreadable": str(report_path)}
    metrics = {}
    if isinstance(data.get("metrics"), dict):
        metrics.update(data["metrics"])
    for field_name in ("verdict", "score", "average_score",
                       "survival_score", "saved_pct"):
        if field_name in data and field_name not in metrics:
            metrics[field_name] = data[field_name]
    return metrics


def run_stage(stage: Stage, runner=subprocess.run) -> StageOutcome:
    import os
    env = {**os.environ, **stage.env}
    started = time.monotonic()
    if stage.cwd and not Path(stage.cwd).is_dir():
        return StageOutcome(
            stage=stage, passed=False, exit_code=None,
            detail=f"working directory not found: {stage.cwd} "
                   f"(clone the tool there or set cwd in the config)",
            duration_seconds=0.0, error="cwd-not-found")
    try:
        completed = runner(stage.command, cwd=stage.cwd, env=env,
                           timeout=stage.timeout)
    except FileNotFoundError:
        return StageOutcome(
            stage=stage, passed=False, exit_code=None,
            detail=f"command not found: {stage.command[0]}",
            duration_seconds=time.monotonic() - started,
            error="command-not-found")
    except subprocess.TimeoutExpired:
        return StageOutcome(
            stage=stage, passed=False, exit_code=None,
            detail=f"timed out after {stage.timeout:g}s",
            duration_seconds=time.monotonic() - started,
            error="timeout")
    except OSError as exc:
        return StageOutcome(
            stage=stage, passed=False, exit_code=None,
            detail=f"could not start: {exc}",
            duration_seconds=time.monotonic() - started,
            error="could-not-start")
    duration = time.monotonic() - started
    passed = completed.returncode == 0
    return StageOutcome(
        stage=stage, passed=passed, exit_code=completed.returncode,
        detail=("exit code 0" if passed
                else f"exit code {completed.returncode} (gate failed)"),
        duration_seconds=duration, metrics=_read_report(stage))


def build_report(outcomes: list[StageOutcome]) -> dict:
    blocked_by = [o.stage.name for o in outcomes if not o.passed]
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "agentops-toolkit",
        "report": "pipeline",
        "verdict": "no-ship" if blocked_by else "ship",
        "blocked_by": blocked_by,
        "stages": [
            {
                "name": o.stage.name,
                "tool": o.stage.tool,
                "passed": o.passed,
                "detail": o.detail,
                "metrics": {
                    **o.metrics,
                    "exit_code": o.exit_code,
                    "duration_seconds": round(o.duration_seconds, 3),
                    **({"error": o.error} if o.error else {}),
                },
            }
            for o in outcomes
        ],
    }


def format_text(outcomes: list[StageOutcome]) -> str:
    lines = ["AgentOps pipeline", ""]
    for outcome in outcomes:
        status = "PASS" if outcome.passed else "FAIL"
        lines.append(f"[{status}] {outcome.stage.name:<12} "
                     f"{outcome.stage.tool}")
        lines.append(f"       {outcome.detail} "
                     f"({outcome.duration_seconds:.1f}s)")
    report = build_report(outcomes)
    lines.append("")
    lines.append(f"Verdict: {report['verdict'].upper()}")
    if report["blocked_by"]:
        lines.append(f"Blocked by: {', '.join(report['blocked_by'])}")
    return "\n".join(lines)


def demo_stages() -> list[Stage]:
    """Self-contained sample stages; no sibling repositories needed."""
    passing = [sys.executable, "-c", "print('gate ok')"]
    return [
        Stage(key="evaluate", name="Evaluate",
              tool="AI_Agent_Evaluation_Harness", command=passing),
        Stage(key="chaos", name="Chaos-test", tool="agentchaos",
              command=passing),
        Stage(key="cost", name="Cost-control", tool="llm-cost-autopilot",
              command=passing),
    ]


def _emit(outcomes: list[StageOutcome], fmt: str,
          output: str | None) -> int:
    rendered = (json.dumps(build_report(outcomes), indent=2)
                if fmt == "json" else format_text(outcomes))
    if output:
        try:
            Path(output).write_text(rendered + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot write report to {output}: {exc}",
                  file=sys.stderr)
            return 2
    print(rendered)
    if any(o.error for o in outcomes):
        return 2
    return 0 if all(o.passed for o in outcomes) else 1


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agentops",
        description="Run the evaluation, chaos and cost gates as one "
                    "pipeline and print a ship / no-ship verdict.")
    parser.add_argument("--version", action="version",
                        version=f"agentops-toolkit {__version__}")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    run = sub.add_parser("run", help="run the configured stages")
    run.add_argument("--config", metavar="FILE",
                     help="JSON config overriding stage commands "
                          "(default: sibling-repository commands)")
    run.add_argument("--only", action="append", metavar="STAGE",
                     help="run only this stage (repeatable)")
    run.add_argument("--skip", action="append", metavar="STAGE",
                     help="skip this stage (repeatable)")
    run.add_argument("--format", choices=("text", "json"), default="text")
    run.add_argument("--output", metavar="FILE",
                     help="also write the report to FILE, e.g. as a "
                          "CI artefact")

    demo = sub.add_parser(
        "demo", help="run sample stages; no sibling repositories needed")
    demo.add_argument("--format", choices=("text", "json"), default="text")
    demo.add_argument("--output", metavar="FILE")

    args = parser.parse_args(argv)
    try:
        if args.subcommand == "demo":
            stages = demo_stages()
        else:
            stages = select_stages(load_config(args.config),
                                   args.only, args.skip)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    outcomes = [run_stage(stage) for stage in stages]
    return _emit(outcomes, args.format, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
