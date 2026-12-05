import asyncio
import os
import time

from qd_harness.tools import RepoTools


def test_bash_kills_background_processes(tmp_path):
    tools = RepoTools(tmp_path, {"MAX_TOOL_OUTPUT_CHARS": 1000, "TOOL_REAL_TIMEOUT_S": 30})
    out, _ = asyncio.run(tools.bash("sleep 300 >/dev/null 2>&1 & echo $!"))
    pid = int(out.splitlines()[-1])
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
    raise AssertionError(f"background pid {pid} survived the bash call")


def test_bash_timeout_kills_children(tmp_path):
    tools = RepoTools(tmp_path, {"MAX_TOOL_OUTPUT_CHARS": 1000, "TOOL_REAL_TIMEOUT_S": 0.5})
    out, _ = asyncio.run(tools.bash("sleep 1; touch late.txt"))
    assert "real timeout" in out
    time.sleep(1.5)
    assert not (tmp_path / "late.txt").exists()
