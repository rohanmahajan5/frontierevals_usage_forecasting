import json
import shutil
import subprocess
import sys
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent
TOY = HARNESS / "tests" / "fixtures" / "toy_task"


def test_cli_scripted_noop(tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(TOY / "workdir", repo)
    art = tmp_path / "art"
    out = subprocess.run(
        [sys.executable, str(HARNESS / "run_agent.py"), "--problem-statement", str(TOY / "instruction.md"),
         "--model", "scripted:noop", "--artifacts-dir", str(art),
         "--config", str(HARNESS / "tests" / "fixtures" / "test_config.json")],
        cwd=repo, capture_output=True, text=True, check=True)
    summary = json.loads(out.stdout.strip().splitlines()[-1])
    assert summary["status"] == "finished" and summary["quote_valid"]
    for name in ("quote.json", "ledger.jsonl", "exec_dag.json", "transcript/orchestrator.json"):
        assert (art / name).exists()
