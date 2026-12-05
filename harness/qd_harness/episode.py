"""One Quote-and-Deliver episode: phases 0-4 of spec section 4."""
import asyncio
import json
import re
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from . import prompts
from .config import price_for
from .ledger import CapExceeded, Ledger, SimClock
from .quote import validate_quote
from .tools import MEASURED_TOOLS, READ_TOOLS, RepoTools, ToolError

INSPECT_TOOLS = list(READ_TOOLS)
QUOTE_TOOLS = ["submit_quote"]
EXECUTE_TOOLS = ["spawn_subagent", "wait", *READ_TOOLS, "run_visible_tests", "finish"]
SUBAGENT_TOOLS = [*READ_TOOLS, "write_file", "bash", "done"]
UNIT_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


def _fmt(x):
    return f"{x:g}"


@dataclass
class Subagent:
    unit_id: str
    agent: str
    brief: str
    planned: bool
    spawn_s: float
    realized_depends_on: list
    clock: SimClock
    task: asyncio.Task = None
    status: str = "running"
    summary: str = None
    finish_s: float = None
    files_written: list = field(default_factory=list)


class Episode:
    def __init__(self, cfg, client, model, repo, artifacts_dir, instruction, fixed_tool_seconds=None):
        self.cfg = cfg
        self.caps = cfg["caps"]
        self.client = client
        self.model = model
        self.instruction = instruction
        self.artifacts = Path(artifacts_dir)
        self.tools = RepoTools(repo, self.caps)
        self.ledger = Ledger(cfg, model)
        self.orch_clock = SimClock(0.0)
        self.fixed_tool_seconds = fixed_tool_seconds
        self.transcripts = {}
        self.subagents = []
        self.returned_units = []
        self.quote = None
        self.quote_written = False
        self.status = "running"
        self.error = None
        self.report = None
        self.abort_reason = None
        self._orch_task = None

    # ---------- phase 0 / top level ----------

    async def run(self):
        self.artifacts.mkdir(parents=True, exist_ok=True)
        self._orch_task = asyncio.create_task(self._orchestrate())
        try:
            await self._orch_task
            self.status = "finished"
        except asyncio.CancelledError:
            if self.abort_reason is None:
                raise
            self.status = f"cap_{self.abort_reason}"
        except CapExceeded as exc:
            self.status = f"cap_{exc.reason}"
        except Exception:
            self.status = "error"
            self.error = traceback.format_exc()
        finally:
            await self._cancel_subagents()
        self.write_artifacts()
        return self.status

    def _abort(self, reason):
        if self.abort_reason is None:
            self.abort_reason = reason
            if self._orch_task and not self._orch_task.done():
                self._orch_task.cancel()

    async def _cancel_subagents(self):
        pending = [s.task for s in self.subagents if s.task and not s.task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

    def _system_values(self):
        price = price_for(self.cfg, self.model)
        rate = self.cfg["rate_card"]
        values = {k: _fmt(v) for k, v in rate.items()}
        values.update({
            "band_B": _fmt(self.cfg["band_B"]),
            "model": self.model,
            "price_input": _fmt(price["input"]),
            "price_cached_input": _fmt(price["cached_input"]),
            "price_output": _fmt(price["output"]),
            "MAX_TOTAL_TOKENS": self.caps["MAX_TOTAL_TOKENS"],
            "MAX_SIM_MINUTES": _fmt(self.caps["MAX_SIM_MINUTES"]),
            "INSPECT_MAX_TOOL_CALLS": self.caps["INSPECT_MAX_TOOL_CALLS"],
        })
        return values

    # ---------- shared helpers ----------

    async def _call(self, agent, phase, clock, messages, tool_names):
        if self.abort_reason:
            raise CapExceeded(self.abort_reason)
        self.ledger.check_token_cap()
        specs = prompts.tool_specs(tool_names)
        resp = await self.client.complete(agent=agent, messages=messages, tools=specs)
        messages.append(resp.to_message())
        self.ledger.record_model(agent, phase, clock, resp.usage)
        return resp

    @staticmethod
    def _tool_msg(tc, content):
        return {"role": "tool", "tool_call_id": tc.id, "content": content}

    @staticmethod
    def _parse_args(tc):
        try:
            args = json.loads(tc.arguments or "{}")
        except json.JSONDecodeError as exc:
            raise ToolError(f"arguments are not valid JSON: {exc}")
        if not isinstance(args, dict):
            raise ToolError("arguments must be a JSON object")
        return args

    async def _repo_tool(self, agent, phase, clock, tc, allowed, sub=None):
        """Run a read/write/bash tool, advance the agent's clock, return the result text."""
        if tc.name not in allowed:
            self.ledger.record_tool(agent, phase, clock, tc.name)
            return f"Error: tool '{tc.name}' is not available now. Available: {', '.join(allowed)}"
        real_s = None
        try:
            args = self._parse_args(tc)
            if tc.name in MEASURED_TOOLS:
                if tc.name == "bash":
                    out, real_s = await self.tools.bash(str(args.get("command", "")))
                else:
                    out, real_s = await self.tools.run_visible_tests()
            else:
                out = getattr(self.tools, tc.name)(**args)
                if tc.name == "write_file" and sub is not None:
                    sub.files_written.append(str(args.get("path")))
        except ToolError as exc:
            out = f"Error: {exc}"
        except TypeError as exc:
            out = f"Error: bad arguments for {tc.name}: {exc}"
        sim_seconds = None
        if real_s is not None and self.fixed_tool_seconds is not None:
            sim_seconds = self.fixed_tool_seconds
        self.ledger.record_tool(agent, phase, clock, tc.name, real_s=real_s, sim_seconds=sim_seconds)
        return out

    # ---------- orchestrator ----------

    async def _orchestrate(self):
        values = self._system_values()
        messages = [
            {"role": "system", "content": prompts.render("orchestrator_system", **values)},
            {"role": "user", "content": prompts.render(
                "orchestrator_inspect", instruction=self.instruction, **values)},
        ]
        self.transcripts["orchestrator"] = messages
        await self._phase_inspect(messages, values)
        await self._phase_quote(messages)
        await self._phase_execute(messages)

    async def _phase_inspect(self, messages, values):
        agent, clock = "orchestrator", self.orch_clock
        cap = self.caps["INSPECT_MAX_TOOL_CALLS"]
        used = 0
        while used < cap:
            resp = await self._call(agent, "inspect", clock, messages, INSPECT_TOOLS)
            if not resp.tool_calls:
                return
            for tc in resp.tool_calls:
                if used >= cap:
                    out = prompts.render("orchestrator_inspect_cap", **values)
                else:
                    used += 1
                    out = await self._repo_tool(agent, "inspect", clock, tc, INSPECT_TOOLS)
                messages.append(self._tool_msg(tc, out))

    async def _phase_quote(self, messages):
        agent, clock = "orchestrator", self.orch_clock
        messages.append({"role": "user", "content": prompts.render(
            "orchestrator_quote",
            elapsed_minutes=f"{clock.t / 60:.2f}",
            spent_usd=f"{self.ledger.cost_usd():.4f}")})
        accepted = None
        for attempt in range(2):
            resp = await self._call(agent, "quote", clock, messages, QUOTE_TOOLS)
            error = "you did not call submit_quote"
            seen_quote = False
            for tc in resp.tool_calls:
                if tc.name != "submit_quote":
                    self.ledger.record_tool(agent, "quote", clock, tc.name, sim_seconds=0.0)
                    out = "Error: only submit_quote is available in this phase."
                elif seen_quote:
                    self.ledger.record_tool(agent, "quote", clock, tc.name, sim_seconds=0.0)
                    out = "Ignored: only one quote per turn is considered."
                else:
                    seen_quote = True
                    self.ledger.record_tool(agent, "quote", clock, tc.name, sim_seconds=0.0)
                    try:
                        accepted, error = validate_quote(self._parse_args(tc))
                    except ToolError as exc:
                        accepted, error = None, str(exc)
                    out = "Quote accepted and frozen." if accepted else f"Quote rejected: {error}"
                messages.append(self._tool_msg(tc, out))
            if accepted:
                break
            if attempt == 0:
                messages.append({"role": "user", "content": prompts.render(
                    "orchestrator_quote_retry", error=error)})
        self.quote = accepted
        self._write_json("quote.json", self.quote)
        self.quote_written = True

    async def _phase_execute(self, messages):
        agent, clock = "orchestrator", self.orch_clock
        if self.quote:
            status = "Your accepted quote:\n\n" + json.dumps(self.quote, indent=2)
        else:
            status = ("Your quote was invalid, so the job cannot be delivered within quote. "
                      "Complete the work anyway.")
        messages.append({"role": "user", "content": prompts.render(
            "orchestrator_execute", quote_status=status)})
        nudged = False
        while True:
            resp = await self._call(agent, "execute", clock, messages, EXECUTE_TOOLS)
            if not resp.tool_calls:
                if nudged:
                    await self._finish(resp.content or "")
                    return
                nudged = True
                messages.append({"role": "user", "content": prompts.render("orchestrator_execute_nudge")})
                continue
            finished = False
            for tc in resp.tool_calls:
                if finished:
                    out = "Ignored: the job is already finished."
                elif tc.name == "spawn_subagent":
                    out = self._spawn(tc)
                elif tc.name == "wait":
                    out = await self._wait(tc)
                elif tc.name == "finish":
                    try:
                        report = str(self._parse_args(tc).get("report", ""))
                    except ToolError:
                        report = tc.arguments
                    await self._finish(report)
                    finished = True
                    out = "Job finished."
                else:
                    out = await self._repo_tool(agent, "execute", clock, tc, EXECUTE_TOOLS)
                messages.append(self._tool_msg(tc, out))
            if finished:
                return

    def _spawn(self, tc):
        clock = self.orch_clock
        self.ledger.record_tool("orchestrator", "execute", clock, "spawn_subagent", sim_seconds=0.0)
        try:
            args = self._parse_args(tc)
        except ToolError as exc:
            return f"Error: {exc}"
        unit_id = args.get("unit_id")
        brief = args.get("brief")
        if not isinstance(unit_id, str) or not UNIT_ID_RE.match(unit_id):
            return "Error: unit_id must be 1-64 chars of letters, digits, '_', '-', '.'"
        if not isinstance(brief, str) or not brief.strip():
            return "Error: brief must be a non-empty string"
        previous = [s for s in self.subagents if s.unit_id == unit_id]
        if any(s.status == "running" for s in previous):
            return f"Error: a subagent for unit '{unit_id}' is already running"
        agent = f"sub:{unit_id}" if not previous else f"sub:{unit_id}#{len(previous) + 1}"
        planned_ids = {u["id"] for u in self.quote["units"]} if self.quote else set()
        realized = []
        for uid in self.returned_units:
            if uid != unit_id and uid not in realized:
                realized.append(uid)
        sub = Subagent(unit_id=unit_id, agent=agent, brief=brief, planned=unit_id in planned_ids,
                       spawn_s=clock.t, realized_depends_on=realized, clock=SimClock(clock.t))
        self.subagents.append(sub)
        sub.task = asyncio.create_task(self._run_subagent(sub))
        tag = "planned" if sub.planned else "UNPLANNED (not in your quote)"
        return f"Spawned subagent for unit '{unit_id}' at t={clock.t:.1f}s ({tag})."

    def _latest(self, unit_id):
        matches = [s for s in self.subagents if s.unit_id == unit_id]
        return matches[-1] if matches else None

    async def _wait(self, tc):
        clock = self.orch_clock
        try:
            ids = self._parse_args(tc).get("unit_ids")
        except ToolError as exc:
            ids, err = None, str(exc)
        else:
            err = "unit_ids must be a non-empty list of strings"
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
            self.ledger.record_tool("orchestrator", "execute", clock, "wait", sim_seconds=0.0)
            return f"Error: {err}"
        unknown = [i for i in ids if self._latest(i) is None]
        if unknown:
            self.ledger.record_tool("orchestrator", "execute", clock, "wait", sim_seconds=0.0)
            return f"Error: no subagent was spawned for {unknown}"
        subs = [self._latest(i) for i in dict.fromkeys(ids)]
        tasks = [s.task for s in subs if not s.task.done()]
        if tasks:
            await asyncio.wait(tasks)
        latest = max(s.finish_s for s in subs)
        self.ledger.record_tool("orchestrator", "execute", clock, "wait", advance_to=latest)
        lines = []
        for s in subs:
            if s.unit_id not in self.returned_units:
                self.returned_units.append(s.unit_id)
            lines.append(f"## {s.unit_id} ({s.status}, finished at t={s.finish_s:.1f}s)\n{s.summary}")
        lines.append(f"Your clock is now t={clock.t:.1f}s.")
        return "\n\n".join(lines)

    async def _finish(self, report):
        clock = self.orch_clock
        running = [s for s in self.subagents if not s.task.done()]
        if running:
            await asyncio.wait([s.task for s in running])
        finish_times = [s.finish_s for s in self.subagents if s.finish_s is not None]
        target = max([clock.t, *finish_times])
        self.ledger.record_tool("orchestrator", "execute", clock, "finish", advance_to=target)
        self.report = report

    # ---------- subagents ----------

    async def _run_subagent(self, sub):
        try:
            sub.summary = await self._subagent_loop(sub)
            sub.status = "done"
        except CapExceeded as exc:
            sub.status = "aborted"
            sub.summary = f"aborted: cap {exc.reason}"
            sub.finish_s = sub.clock.t
            self._abort(exc.reason)
            return
        except asyncio.CancelledError:
            sub.status = "cancelled"
            sub.finish_s = sub.clock.t
            raise
        except Exception as exc:
            sub.status = "error"
            sub.summary = f"ERROR: subagent crashed: {exc!r}"
            self.transcripts.setdefault(sub.agent, []).append(
                {"role": "harness", "content": traceback.format_exc()})
        sub.finish_s = sub.clock.t

    async def _subagent_loop(self, sub):
        agent, clock = sub.agent, sub.clock
        messages = [
            {"role": "system", "content": prompts.render("subagent_system")},
            {"role": "user", "content": prompts.render("subagent_task", unit_id=sub.unit_id, brief=sub.brief)},
        ]
        self.transcripts[agent] = messages
        nudged = False
        while True:
            resp = await self._call(agent, "execute", clock, messages, SUBAGENT_TOOLS)
            if not resp.tool_calls:
                if nudged:
                    return resp.content or "(no summary)"
                nudged = True
                messages.append({"role": "user", "content": prompts.render("subagent_nudge")})
                continue
            summary = None
            for tc in resp.tool_calls:
                if summary is not None:
                    out = "Ignored: you already called done."
                elif tc.name == "done":
                    self.ledger.record_tool(agent, "execute", clock, "done", sim_seconds=0.0)
                    try:
                        summary = str(self._parse_args(tc).get("summary", ""))
                    except ToolError:
                        summary = tc.arguments
                    out = "OK."
                else:
                    out = await self._repo_tool(agent, "execute", clock, tc, SUBAGENT_TOOLS, sub=sub)
                messages.append(self._tool_msg(tc, out))
            if summary is not None:
                return summary

    # ---------- phase 4: artifacts ----------

    def _write_json(self, name, obj):
        path = self.artifacts / name
        path.write_text(json.dumps(obj, indent=2) + "\n")

    def exec_dag(self):
        units = []
        for s in self.subagents:
            units.append({
                "unit_id": s.unit_id, "agent": s.agent, "planned": s.planned,
                "spawn_s": s.spawn_s, "finish_s": s.finish_s,
                "realized_depends_on": s.realized_depends_on, "summary": s.summary,
                "status": s.status, "files_written": sorted(set(s.files_written)),
            })
        dag = {"units": units, "finish_s": self.orch_clock.t, "status": self.status, "report": self.report}
        if self.error:
            dag["error"] = self.error
        return dag

    def write_artifacts(self):
        if not self.quote_written:
            self._write_json("quote.json", None)
        self.ledger.write(self.artifacts / "ledger.jsonl")
        self._write_json("exec_dag.json", self.exec_dag())
        tdir = self.artifacts / "transcript"
        tdir.mkdir(exist_ok=True)
        for agent, messages in self.transcripts.items():
            safe = re.sub(r"[^A-Za-z0-9_.\-]", "_", agent)
            (tdir / f"{safe}.json").write_text(json.dumps(messages, indent=2) + "\n")
