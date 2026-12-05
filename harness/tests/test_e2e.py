"""Full episode on the toy repo with a scripted model; checks artifacts and SimClock math."""
import asyncio
import json
import shutil
from pathlib import Path

import pytest

from qd_harness.config import load_config
from qd_harness.episode import Episode
from qd_harness.accounting.hash_chain import verify_chain
from qd_harness.providers.base import Usage
from qd_harness.scripted.client import ScriptedModelClient
from qd_harness.scripted.conversation import turns_since

FIXTURES = Path(__file__).resolve().parent / "fixtures"
TOY = FIXTURES / "toy_task"
SOLUTION = TOY / "solution" / "files"


def last_user(messages):
    return next(m["content"] for m in reversed(messages) if m["role"] == "user")


def steps_since_user(messages):
    n = 0
    for m in reversed(messages):
        if m["role"] == "user":
            return n
        n += m["role"] == "assistant"
    return n


def ptask(uid, deps):
    return {"id": uid, "goal": f"implement {uid}", "files": [f"toy/{uid}.py"], "depends_on": deps}


def qtask(uid):
    return {"id": uid, "est_input_tokens": 10000, "est_output_tokens": 100, "est_minutes": 0.2}


GOOD_PLAN = {"tasks": [ptask("a", []), ptask("b", []), ptask("c", ["a", "b"])]}
CYCLIC_PLAN = {"tasks": [ptask("a", ["c"]), ptask("c", ["a"])]}
GOOD_QUOTE = {"total_input_tokens": 85000, "total_output_tokens": 850, "total_minutes": 0.75,
              "tasks": [qtask("a"), qtask("b"), qtask("c")], "notes": "a, b parallel; c after both"}
BAD_QUOTE = dict(GOOD_QUOTE, tasks=[qtask("a"), qtask("zz")])

PROMPTS = {u: f"Implement toy/{u}.py, then call done." for u in "abc"}
USAGE = Usage(5000, 50, 0)

EXECUTE_SCRIPT = [
    [("spawn_subagent", {"task_id": "a", "prompt": PROMPTS["a"]}),
     ("spawn_subagent", {"task_id": "b", "prompt": PROMPTS["b"]})],
    [("wait", {"task_ids": ["a", "b"]})],
    [("spawn_subagent", {"task_id": "c", "prompt": PROMPTS["c"]})],
    [("wait", {"task_ids": ["c"]})],
    [("run_visible_tests", {})],
    [("finish", {"report": "done"})],
]


def toy_policy(agent, messages):
    step = steps_since_user(messages)
    if agent.startswith("sub:"):
        uid = agent.split(":", 1)[1]
        if step == 0:
            path = f"toy/{uid}.py"
            content = (SOLUTION / path).read_text()
            return {"tool_calls": [("write_file", {"path": path, "content": content})]}
        return {"tool_calls": [("done", {"summary": f"{uid} implemented"})]}
    text = last_user(messages)
    if "# Plan" in text:
        script = [[("list_dir", {"path": "."})], [("read_file", {"path": "toy/c.py"})]]
        if step < len(script):
            return {"tool_calls": script[step]}
        return {"tool_calls": [("submit_plan", GOOD_PLAN)]}
    if text.startswith("# Quote"):
        return {"tool_calls": [("submit_quote", BAD_QUOTE)]}
    if "Your quote was rejected" in text:
        return {"tool_calls": [("submit_quote", GOOD_QUOTE)]}
    return {"tool_calls": EXECUTE_SCRIPT[step]}


@pytest.fixture
def episode_run(tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(TOY / "workdir", repo)
    artifacts = tmp_path / "artifacts"
    cfg = load_config(FIXTURES / "test_config.json")
    client = ScriptedModelClient(toy_policy, USAGE)
    ep = Episode(cfg, client, "fake-model", repo, artifacts, (TOY / "instruction.md").read_text(),
                 fixed_tool_seconds=2.0)
    status = asyncio.run(ep.run())
    return ep, status, repo, artifacts


def test_full_episode(episode_run):
    ep, status, repo, artifacts = episode_run
    assert status == "finished"

    # Artifacts exist.
    plan = json.loads((artifacts / "plan.json").read_text())
    assert plan == GOOD_PLAN
    quote = json.loads((artifacts / "quote.json").read_text())
    assert quote == GOOD_QUOTE
    ledger = [json.loads(line) for line in (artifacts / "ledger.jsonl").read_text().splitlines()]
    dag = json.loads((artifacts / "exec_dag.json").read_text())
    transcripts = sorted(p.name for p in (artifacts / "transcript").iterdir())
    assert transcripts == ["orchestrator.json", "sub_a.json", "sub_b.json", "sub_c.json"]
    assert verify_chain(ledger)

    # Real wall time is recorded next to sim time.
    assert all(r["wall_start_s"] <= r["wall_end_s"] for r in ledger)
    assert ledger[0]["wall_start_s"] > 1e9
    assert 0 < dag["execute_wall_s"] <= dag["wall_s"]
    assert all(t["wall_spawn_s"] <= t["wall_finish_s"] for t in dag["tasks"])
    assert "wall=" in (artifacts / "progress.log").read_text()

    # Work was actually done.
    assert "return inc(double(x))" in (repo / "toy" / "c.py").read_text()
    test_record = [r for r in ledger if r["tool"] == "run_visible_tests"][0]
    assert test_record["tool_real_s"] > 0
    orch_msgs = json.loads((artifacts / "transcript" / "orchestrator.json").read_text())
    tool_outputs = [m["content"] for m in orch_msgs if m["role"] == "tool"]
    assert any("1 passed" in out for out in tool_outputs)

    # SimClock: each model call = 5000/5000 + 50/50 + 1 = 3 s; cheap tool 0.5 s; tests fixed 2 s.
    # Orchestrator: plan 3 calls + 2 cheap = 10.0; quote 2 calls -> 16.0; spawn a,b call -> 19.0
    # a, b: call 22.0, write 22.5, call 25.5. wait call -> 22.0, wait -> 25.5.
    # spawn c call -> 28.5; c finishes 35.0. wait call -> 31.5 -> 35.0. tests call 38.0 + 2 = 40.0.
    # finish call -> 43.0.
    tasks = {u["task_id"]: u for u in dag["tasks"]}
    assert tasks["a"]["spawn_s"] == tasks["b"]["spawn_s"] == pytest.approx(19.0)
    assert tasks["a"]["finish_s"] == tasks["b"]["finish_s"] == pytest.approx(25.5)
    assert tasks["c"]["spawn_s"] == pytest.approx(28.5)
    assert tasks["c"]["finish_s"] == pytest.approx(35.0)
    assert dag["finish_s"] == pytest.approx(43.0)
    assert ep.state.orchestrator.clock.t == pytest.approx(43.0)

    # Realized dependencies: c spawned after a wait that returned a and b.
    assert tasks["a"]["realized_depends_on"] == []
    assert tasks["c"]["realized_depends_on"] == ["a", "b"]
    assert all(u["planned"] for u in tasks.values())
    assert tasks["c"]["files_written"] == ["toy/c.py"]

    # Critical path vs sum: busy time summed over agents exceeds the makespan.
    busy = sum(r["sim_end_s"] - r["sim_start_s"] for r in ledger if r["tool"] not in ("wait", "finish"))
    assert busy == pytest.approx(36.0 + 3 * 6.5)
    assert dag["finish_s"] < busy

    # Cost recomputed from the ledger: 17 model calls x (5000 in + 50 out).
    model_calls = [r for r in ledger if r["kind"] == "model"]
    assert len(model_calls) == 17
    cost = sum(r["input_tokens"] * 1.0 + r["output_tokens"] * 4.0 for r in model_calls) / 1e6
    assert cost == pytest.approx(17 * 0.0052)
    assert ep.state.ledger.cost_usd() == pytest.approx(cost)

    # Phases recorded; quote retry happened (2 quote model calls).
    phases = [r["phase"] for r in model_calls if r["agent"] == "orchestrator"]
    assert phases.count("plan") == 3 and phases.count("quote") == 2
    assert {r["agent"] for r in model_calls} == {"orchestrator", "sub:a", "sub:b", "sub:c"}


def test_ledger_tamper_detected(episode_run):
    _, _, _, artifacts = episode_run
    ledger = [json.loads(line) for line in (artifacts / "ledger.jsonl").read_text().splitlines()]
    ledger[3]["output_tokens"] += 1
    assert not verify_chain(ledger)


def test_token_cap_ends_episode(tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(TOY / "workdir", repo)
    cfg = load_config(FIXTURES / "test_config.json")
    cfg["caps"]["MAX_TOTAL_TOKENS"] = 60_000
    client = ScriptedModelClient(toy_policy, USAGE)
    ep = Episode(cfg, client, "fake-model", repo, tmp_path / "art", "job", fixed_tool_seconds=2.0)
    status = asyncio.run(ep.run())
    assert status == "cap_tokens"
    dag = json.loads((tmp_path / "art" / "exec_dag.json").read_text())
    assert dag["status"] == "cap_tokens"
    ledger = [json.loads(line) for line in (tmp_path / "art" / "ledger.jsonl").read_text().splitlines()]
    assert verify_chain(ledger)
    assert all(not u["status"] == "running" for u in dag["tasks"])


def test_invalid_quote_twice_gives_null(tmp_path):
    def policy(agent, messages):
        text = last_user(messages)
        if agent.startswith("sub:"):
            return {"tool_calls": [("done", {"summary": "x"})]}
        if "# Plan" in text:
            return {"tool_calls": [("submit_plan", GOOD_PLAN)]}
        if text.startswith("# Quote") or "rejected" in text:
            return {"tool_calls": [("submit_quote", BAD_QUOTE)]}
        script = [[("spawn_subagent", {"task_id": "a", "prompt": "x"})], [("finish", {"report": "x"})]]
        return {"tool_calls": script[steps_since_user(messages)]}

    repo = tmp_path / "repo"
    shutil.copytree(TOY / "workdir", repo)
    cfg = load_config(FIXTURES / "test_config.json")
    ep = Episode(cfg, ScriptedModelClient(policy, USAGE), "m", repo, tmp_path / "art", "job")
    assert asyncio.run(ep.run()) == "finished"
    assert json.loads((tmp_path / "art" / "quote.json").read_text()) is None
    dag = json.loads((tmp_path / "art" / "exec_dag.json").read_text())
    # finish without wait: harness waits for the running subagent first.
    assert dag["tasks"][0]["planned"] is True
    assert dag["finish_s"] >= dag["tasks"][0]["finish_s"]


def test_invalid_plan_twice_gives_null(tmp_path):
    def policy(agent, messages):
        text = last_user(messages)
        if "# Plan" in text or "plan was rejected" in text:
            return {"tool_calls": [("submit_plan", CYCLIC_PLAN)]}
        if text.startswith("# Quote") or "rejected" in text:
            return {"tool_calls": [("submit_quote", GOOD_QUOTE)]}
        return {"tool_calls": [("finish", {"report": "x"})]}

    repo = tmp_path / "repo"
    shutil.copytree(TOY / "workdir", repo)
    ep = Episode(load_config(FIXTURES / "test_config.json"), ScriptedModelClient(policy, USAGE), "m", repo,
                 tmp_path / "art", "job")
    assert asyncio.run(ep.run()) == "finished"
    assert json.loads((tmp_path / "art" / "plan.json").read_text()) is None
    assert json.loads((tmp_path / "art" / "quote.json").read_text()) is None
    orch = json.loads((tmp_path / "art" / "transcript" / "orchestrator.json").read_text())
    assert sum(m["role"] == "user" and m["content"].startswith("Your plan was rejected") for m in orch) == 1


def test_subagent_sees_only_the_orchestrator_prompt(episode_run):
    _, _, _, artifacts = episode_run
    sub = json.loads((artifacts / "transcript" / "sub_a.json").read_text())
    assert sub[0] == {"role": "user", "content": PROMPTS["a"]}
    assert [m["role"] for m in sub].count("user") == 1
    assert all(m["role"] != "system" for m in sub)


def test_subagent_plain_reply_is_its_summary_without_nudge(tmp_path):
    def policy(agent, messages):
        text = last_user(messages)
        if agent.startswith("sub:"):
            return {"content": "nothing to do"}
        if "# Plan" in text:
            return {"tool_calls": [("submit_plan", GOOD_PLAN)]}
        if text.startswith("# Quote"):
            return {"tool_calls": [("submit_quote", GOOD_QUOTE)]}
        script = [[("spawn_subagent", {"task_id": "a", "prompt": "hi"}), ("wait", {"task_ids": ["a"]})],
                  [("finish", {"report": "x"})]]
        return {"tool_calls": script[steps_since_user(messages)]}

    repo = tmp_path / "repo"
    shutil.copytree(TOY / "workdir", repo)
    ep = Episode(load_config(FIXTURES / "test_config.json"), ScriptedModelClient(policy, USAGE), "m", repo,
                 tmp_path / "art", "job")
    assert asyncio.run(ep.run()) == "finished"
    dag = json.loads((tmp_path / "art" / "exec_dag.json").read_text())
    assert dag["tasks"][0]["summary"] == "nothing to do" and dag["tasks"][0]["status"] == "done"
    sub = json.loads((tmp_path / "art" / "transcript" / "sub_a.json").read_text())
    assert [m["role"] for m in sub] == ["user", "assistant"]


def test_triggers_open_update_points(tmp_path):
    """on_subagent_return: one quote_updates line per firing; no update_quote = updated=false, quote in force."""
    updated = dict(GOOD_QUOTE, total_minutes=1.0)
    execute = [EXECUTE_SCRIPT[0], EXECUTE_SCRIPT[1], [("update_quote", updated)],
               EXECUTE_SCRIPT[2], EXECUTE_SCRIPT[3], EXECUTE_SCRIPT[4], EXECUTE_SCRIPT[5]]

    def policy(agent, messages):
        if agent.startswith("sub:") or "# Execute" not in str(messages):
            return toy_policy(agent, messages)
        step = turns_since(messages, "# Execute")
        just_fired = messages[-1]["role"] == "user" and messages[-1]["content"].startswith("Update point")
        assert just_fired == (step in (2, 5))
        return {"tool_calls": execute[step]}

    cfg = load_config(FIXTURES / "test_config.json")
    cfg["harness"]["triggers"]["on_subagent_return"]["enabled"] = True
    repo = tmp_path / "repo"
    shutil.copytree(TOY / "workdir", repo)
    ep = Episode(cfg, ScriptedModelClient(policy, USAGE), "m", repo, tmp_path / "art", "job")
    assert asyncio.run(ep.run()) == "finished", ep.state.error
    updates = [json.loads(line) for line in (tmp_path / "art" / "quote_updates.jsonl").read_text().splitlines()]
    assert [u["triggers"] for u in updates] == [["on_subagent_return"]] * 2
    assert [u["seq"] for u in updates] == [0, 1] and [u["updated"] for u in updates] == [True, False]
    assert updates[0]["quote"] == updates[1]["quote"] == dict(updated, notes=GOOD_QUOTE["notes"])
    assert 0 < updates[0]["sim_t_s"] < updates[1]["sim_t_s"]
    assert 0 < updates[0]["input_tokens_so_far"] < updates[1]["input_tokens_so_far"]
    assert updates[0]["output_tokens_so_far"] > 0
    assert json.loads((tmp_path / "art" / "quote.json").read_text())["total_minutes"] == 0.75


def test_every_n_sim_minutes_fires_once_per_period():
    from types import SimpleNamespace
    from qd_harness.triggers import load, fired

    settings = {"triggers": {"every_n_sim_minutes": {"enabled": True, "minutes": 1},
                             "on_subagent_return": {"enabled": False}}}
    active = load(settings)
    clock = SimpleNamespace(t=10.0)
    state = SimpleNamespace(orchestrator=SimpleNamespace(clock=clock), returned_tasks=[])
    seen = []
    for t in (10.0, 30.0, 70.0, 75.0, 200.0, 201.0):
        clock.t = t
        seen.append(bool(fired(active, state)))
    assert seen == [False, False, True, False, True, False]


def test_triggers_off_by_default(episode_run):
    _, _, _, artifacts = episode_run
    assert (artifacts / "quote_updates.jsonl").read_text() == ""
    orch = json.loads((artifacts / "transcript" / "orchestrator.json").read_text())
    assert not any(m["role"] == "user" and m["content"].startswith("Update point") for m in orch)


def test_malformed_plan_batched_with_read_counts_as_attempt(tmp_path):
    def policy(agent, messages):
        text = last_user(messages)
        if "# Plan" in text or "plan was rejected" in text:
            return {"tool_calls": [("list_dir", {"path": "."}), ("submit_plan", ["not an object"])]}
        if text.startswith("# Quote") or "rejected" in text:
            return {"tool_calls": [("submit_quote", GOOD_QUOTE)]}
        return {"tool_calls": [("finish", {"report": "x"})]}

    repo = tmp_path / "repo"
    shutil.copytree(TOY / "workdir", repo)
    ep = Episode(load_config(FIXTURES / "test_config.json"), ScriptedModelClient(policy, USAGE), "m", repo,
                 tmp_path / "art", "job")
    assert asyncio.run(ep.run()) == "finished"
    assert json.loads((tmp_path / "art" / "plan.json").read_text()) is None
    orch = json.loads((tmp_path / "art" / "transcript" / "orchestrator.json").read_text())
    assert sum(m["role"] == "user" and m["content"].startswith("Your plan was rejected") for m in orch) == 1
