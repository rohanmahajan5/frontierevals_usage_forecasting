#!/usr/bin/env python3
"""Quote-and-Deliver harness entry point.

python run_agent.py --problem-statement PATH --model MODEL [--provider auto|modal|openai]
    [--repo DIR] [--artifacts-dir DIR] [--config PATH]
"""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from qd_harness.config import load_config  # noqa: E402
from qd_harness.episode import Episode  # noqa: E402
from qd_harness.providers import PROVIDERS, make_client  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--problem-statement", required=True, help="path to instruction.md (the job)")
    p.add_argument("--model", required=True, help="model name; scripted:noop (no-API smoke run) or scripted:oracle (tests only, needs QD_ORACLE_TASK_DIR)")
    p.add_argument("--provider", choices=PROVIDERS, default=os.environ.get("QD_PROVIDER", "auto"),
                   help="model endpoint: modal (Modal Model API), openai (QD_BASE_URL/QD_API_KEY), "
                        "or auto = modal when MODAL_MODEL_API_URL is set (default; env QD_PROVIDER)")
    p.add_argument("--repo", default=os.getcwd(), help="repository the agent works in (default: cwd)")
    p.add_argument("--artifacts-dir", default=os.environ.get("QD_ARTIFACTS_DIR", "/tmp/qd_artifacts"))
    p.add_argument("--config", default=None, help="qd_config.json (default: $QD_CONFIG, bundled, or repo config/)")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    repo = Path(args.repo).resolve()
    artifacts = Path(args.artifacts_dir).resolve()
    if artifacts == repo or repo in artifacts.parents:
        sys.exit(f"artifacts dir {artifacts} must be outside the repo {repo}")
    cfg = load_config(args.config)
    instruction = Path(args.problem_statement).read_text()
    try:
        client = make_client(args.model, cfg, args.provider)
    except ValueError as exc:
        sys.exit(f"error: {exc}")
    episode = Episode(cfg, client, args.model, repo, artifacts, instruction)
    status = asyncio.run(episode.run())
    state = episode.state
    summary = {
        "status": status,
        "makespan_s": round(state.orchestrator.clock.t, 3),
        "cost_usd": round(state.ledger.cost_usd(), 6),
        "model_calls": sum(1 for r in state.ledger.records if r["kind"] == "model"),
        "quote_valid": state.quote is not None,
        "provider": getattr(client, "provider", "scripted"),
        "artifacts_dir": str(artifacts),
    }
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
