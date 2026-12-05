import asyncio
import os
import time
from pathlib import Path

import pytest

from qd_harness.accounting import timing
from qd_harness.config import load_config
from qd_harness.phases import setup
from qd_harness.tools import TOOLS, specs
from qd_harness.tools.base import ToolContext, ToolError

CFG = load_config()


def ctx(tmp_path, **settings):
    cfg = dict(CFG, harness=dict(CFG["harness"], **settings))
    state = setup.run(cfg, None, "m", tmp_path, tmp_path.parent / f"{tmp_path.name}_art", "job")
    return ToolContext(state, state.orchestrator)


def run(c, name, **args):
    return asyncio.run(TOOLS[name].run(c, **args))


def test_bash_kills_background_processes(tmp_path):
    out = run(ctx(tmp_path), "bash", command="sleep 300 >/dev/null 2>&1 & echo $!").output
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
    out = run(ctx(tmp_path, tool_real_timeout_s=0.5), "bash", command="sleep 1; touch late.txt").output
    assert "real timeout" in out
    time.sleep(1.5)
    assert not (tmp_path / "late.txt").exists()


def test_bash_strips_api_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("MODAL_MODEL_KEY", "secret-value")
    out = run(ctx(tmp_path), "bash", command="echo key=${MODAL_MODEL_KEY:-none}").output
    assert "key=none" in out


def test_edit_replaces_unique_occurrence(tmp_path):
    (tmp_path / "m.py").write_text("def f():\n    return 1\n")
    assert "1 replacement" in run(ctx(tmp_path), "edit", path="m.py", old_string="return 1", new_string="return 2")
    assert (tmp_path / "m.py").read_text() == "def f():\n    return 2\n"


def test_edit_rejects_missing_or_ambiguous(tmp_path):
    (tmp_path / "m.py").write_text("x = 1\nx = 1\naaa\n")
    c = ctx(tmp_path)
    for old, msg in (("x = 1", "occurs 2 times"), ("y = 2", "not found"), ("", "non-empty"), ("aa", "occurs 2 times")):
        with pytest.raises(ToolError, match=msg):
            run(c, "edit", path="m.py", old_string=old, new_string="z")
    with pytest.raises(ToolError, match="not a file"):
        run(c, "edit", path="nope.py", old_string="a", new_string="b")
    assert (tmp_path / "m.py").read_text() == "x = 1\nx = 1\naaa\n"


def test_edit_keeps_crlf_and_rejects_non_utf8(tmp_path):
    (tmp_path / "w.txt").write_bytes(b"a = 1\r\nb = 2\r\n")
    run(ctx(tmp_path), "edit", path="w.txt", old_string="b = 2", new_string="b = 3")
    assert (tmp_path / "w.txt").read_bytes() == b"a = 1\r\nb = 3\r\n"
    (tmp_path / "bin.dat").write_bytes(b"\xff\xfe x")
    with pytest.raises(ToolError, match="not valid UTF-8"):
        run(ctx(tmp_path), "edit", path="bin.dat", old_string="x", new_string="y")


def test_every_tool_has_schema_and_time_class():
    phase_tools = CFG["harness"]["phase_tools"]
    offered = {t for tools in phase_tools.values() for t in tools} | set(CFG["harness"]["update_quote_tools"])
    assert set(TOOLS) == offered
    assert "edit" in phase_tools["subagent"]
    spec = specs(["edit"])[0]["function"]
    assert spec["parameters"]["required"] == ["path", "old_string", "new_string"]
    assert specs(["spawn_subagent"])[0]["function"]["parameters"]["required"] == ["task_id", "prompt"]
    classes = {t: timing.time_class(CFG, t) for t in TOOLS}
    assert classes["edit"] == timing.CHEAP
    # scorer: ZERO_TIME_TOOLS / JUMP_TOOLS / measured; every other tool is CHEAP_TOOL_S
    assert {t for t, c in classes.items() if c == timing.ZERO} == {"spawn_subagent", "submit_plan", "submit_quote",
                                                                         "update_quote", "done"}
    assert {t for t, c in classes.items() if c == timing.JUMP} == {"wait", "finish"}
    assert {t for t, c in classes.items() if c == timing.MEASURED} == {"bash", "run_visible_tests"}


def test_read_file_keeps_crlf_so_edit_matches(tmp_path):
    (tmp_path / "w.txt").write_bytes(b"one\r\ntwo\r\n")
    shown = run(ctx(tmp_path), "read_file", path="w.txt")
    run(ctx(tmp_path), "edit", path="w.txt", old_string=shown, new_string="x\r\n")
    assert (tmp_path / "w.txt").read_bytes() == b"x\r\n"


def test_partial_config_override_keeps_defaults_and_secret_names(tmp_path):
    import json
    from pathlib import Path
    from qd_harness.config import load_config, secret_env_names
    base = json.loads((Path(__file__).parent / "fixtures" / "test_config.json").read_text())
    base["harness"] = {"model_request": {"timeout_s": 5},
                       "providers": {"openai": {"key_env": ["MY_KEY"]}}}
    path = tmp_path / "c.json"
    path.write_text(json.dumps(base))
    cfg = load_config(path)
    assert cfg["harness"]["model_request"]["timeout_s"] == 5 and cfg["harness"]["model_request"]["retries"] == 4
    assert {"MY_KEY", "QD_API_KEY", "MODAL_MODEL_KEY"} <= set(secret_env_names(cfg))


def test_progress_never_breaks_the_episode(monkeypatch):
    from types import SimpleNamespace
    from qd_harness import progress
    state = SimpleNamespace(ledger=SimpleNamespace(token_totals=lambda: (0, 0)), artifacts=Path("/nonexistent/dir"))
    agent = SimpleNamespace(name="orchestrator", clock=SimpleNamespace(t=0.0))
    rec = {"sim_start_s": 0.0, "sim_end_s": 0.0}
    for bad in (1, True, None):
        progress.tool(state, agent, "quote", "submit_quote", {"tasks": bad}, rec, "Quote rejected")
    monkeypatch.setenv("QD_PROGRESS", "0")
    progress.tool(state, agent, "quote", "submit_quote", {"tasks": 1}, None, "x")


def test_progress_strips_terminal_controls(tmp_path, capsys):
    from types import SimpleNamespace
    from qd_harness import progress
    state = SimpleNamespace(ledger=SimpleNamespace(token_totals=lambda: (0, 0)), artifacts=tmp_path)
    agent = SimpleNamespace(name="sub:a", clock=SimpleNamespace(t=0.0))
    progress.tool(state, agent, "execute", "read_file", {"path": "x"}, {"sim_start_s": 0.0, "sim_end_s": 0.5},
                  "\x1b[2J\x1b]0;owned\x07hello")
    err = capsys.readouterr().err
    assert "\x1b" not in err and "\x07" not in err and "hello" in err
    assert "\x1b" not in (tmp_path / "progress.log").read_text()
