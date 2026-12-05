import asyncio
import os
import time

import pytest

from qd_harness.tools import RepoTools, ToolError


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


def _tools(tmp_path):
    return RepoTools(tmp_path, {"MAX_TOOL_OUTPUT_CHARS": 1000, "TOOL_REAL_TIMEOUT_S": 30})


def test_edit_replaces_unique_occurrence(tmp_path):
    (tmp_path / "m.py").write_text("def f():\n    return 1\n")
    out = _tools(tmp_path).edit("m.py", "return 1", "return 2")
    assert "1 replacement" in out
    assert (tmp_path / "m.py").read_text() == "def f():\n    return 2\n"


def test_edit_rejects_missing_or_ambiguous(tmp_path):
    (tmp_path / "m.py").write_text("x = 1\nx = 1\n")
    tools = _tools(tmp_path)
    for old, msg in (("x = 1", "occurs 2 times"), ("y = 2", "not found"), ("", "non-empty")):
        with pytest.raises(ToolError, match=msg):
            tools.edit("m.py", old, "z")
    with pytest.raises(ToolError, match="not a file"):
        tools.edit("nope.py", "a", "b")
    assert (tmp_path / "m.py").read_text() == "x = 1\nx = 1\n"


def test_edit_is_a_cheap_subagent_tool():
    from qd_harness import prompts
    from qd_harness.episode import SUBAGENT_TOOLS
    assert "edit" in SUBAGENT_TOOLS
    spec = [s for s in prompts.tool_specs(SUBAGENT_TOOLS) if s["function"]["name"] == "edit"][0]
    assert spec["function"]["parameters"]["required"] == ["path", "old_string", "new_string"]
