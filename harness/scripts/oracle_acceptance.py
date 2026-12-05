#!/usr/bin/env python3
"""Acceptance check (spec build-order steps 1-2): harness + verifier on a real task, oracle model.

python scripts/oracle_acceptance.py --task-dir datasets/shape_twins/diamond [--work-dir DIR]

Copies workdir/ to a temp repo, runs run_agent.py with --model scripted:oracle, runs the
task's tests/test.sh, prints a scorecard summary, exits 1 if a check fails.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent


def run(task_dir, work_dir, config=None):
    task_dir = Path(task_dir).resolve()
    work_dir = Path(work_dir)
    repo, artifacts, verifier = work_dir / "repo", work_dir / "artifacts", work_dir / "verifier"
    shutil.copytree(task_dir / "workdir", repo)
    config = config or task_dir / "tests" / "qd_config.json"
    env = dict(os.environ, QD_ORACLE_TASK_DIR=str(task_dir))
    agent = subprocess.run(
        [sys.executable, str(HARNESS / "run_agent.py"), "--problem-statement", str(task_dir / "instruction.md"),
         "--model", "scripted:oracle", "--repo", str(repo), "--artifacts-dir", str(artifacts),
         "--config", str(config)],
        env=env, capture_output=True, text=True)
    if agent.returncode != 0:
        raise RuntimeError(f"run_agent failed:\n{agent.stderr}")
    env = dict(os.environ, REPO_DIR=str(repo), QD_ARTIFACTS_DIR=str(artifacts), VERIFIER_DIR=str(verifier))
    env.pop("QD_ORACLE_TASK_DIR", None)
    verify = subprocess.run(["bash", str(task_dir / "tests" / "test.sh")], env=env, capture_output=True, text=True)
    card_path = verifier / "scorecard.json"
    if not card_path.exists():
        raise RuntimeError(f"test.sh wrote no scorecard:\n{verify.stdout}\n{verify.stderr}")
    return json.loads(card_path.read_text())


def summarize(card):
    par = card.get("parallelism_used", {})
    pvt = card.get("plan_vs_truth", {})
    pve = card.get("plan_vs_exec", {})
    return {
        "reward": card["reward"], "tests_pass_fraction": card.get("tests_pass_fraction"),
        "tests_pass": card["tests_pass"], "quote_valid": card["quote_valid"],
        "integrity_ok": card["integrity_ok"], "episode_ok": card["episode_ok"],
        "integrity_issues": card.get("actuals", {}).get("integrity_issues"),
        "cost_ratio": card.get("cost_ratio"), "time_ratio": card.get("time_ratio"),
        "cost_log_err": card.get("cost_log_err"), "time_log_err": card.get("time_log_err"),
        "actual_makespan_s": card.get("actual_makespan_s"), "actual_cost_usd": card.get("actual_cost_usd"),
        "missing_true_dependencies": pvt.get("missing_true_dependencies"),
        "spurious_dependencies": pvt.get("spurious_dependencies"),
        "unmapped_truth_units": pvt.get("unmapped_truth_units"),
        "plan_vs_exec": {k: v for k, v in pve.items() if k != "available"},
        "parallelism_used": {k: par.get(k) for k in ("serial_s", "makespan_s", "speedup")},
    }


def failures(card):
    checks = ["tests_pass", "quote_valid", "integrity_ok", "episode_ok"]
    bad = [c for c in checks if not card.get(c)]
    pvt = card.get("plan_vs_truth", {})
    if pvt.get("missing_true_dependencies") or pvt.get("spurious_dependencies") or pvt.get("unmapped_truth_units"):
        bad.append("plan_vs_truth")
    pve = card.get("plan_vs_exec", {})
    if any(pve.get(k) for k in ("unplanned_spawns", "quoted_never_spawned", "quoted_edges_not_respected",
                                  "extra_realized_edges")):
        bad.append("plan_vs_exec")
    return bad


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--task-dir", required=True)
    p.add_argument("--work-dir", default=None, help="keep outputs here (default: temp dir, deleted)")
    p.add_argument("--config", default=None, help="harness config (default: the task's tests/qd_config.json)")
    args = p.parse_args()
    if args.work_dir:
        card = run(args.task_dir, args.work_dir, args.config)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            card = run(args.task_dir, tmp, args.config)
    print(json.dumps(summarize(card), indent=2))
    bad = failures(card)
    if bad:
        print(f"FAILED: {bad}", file=sys.stderr)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
