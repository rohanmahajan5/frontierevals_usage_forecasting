"""Everything one episode knows: agents, subagents, the plan, the quote, the ledger."""
import asyncio
from dataclasses import dataclass, field
from pathlib import Path

from .accounting.sim_clock import SimClock


@dataclass
class Agent:
    """One conversation with its own SimClock (the orchestrator or a subagent)."""
    name: str
    clock: SimClock
    messages: list = field(default_factory=list)
    sub: "Subagent" = None


@dataclass
class Subagent:
    unit_id: str
    agent: Agent
    planned: bool
    spawn_s: float
    realized_depends_on: list
    task: asyncio.Task = None
    status: str = "running"
    summary: str = None
    finish_s: float = None
    files_written: list = field(default_factory=list)
    returned: bool = False


@dataclass
class EpisodeState:
    cfg: dict
    client: object
    model: str
    repo: Path
    artifacts: Path
    instruction: str
    ledger: object
    orchestrator: Agent
    fixed_tool_seconds: float = None
    subagents: list = field(default_factory=list)
    returned_units: list = field(default_factory=list)
    subagent_returns: int = 0
    plan: dict = None
    plan_error: str = None
    plan_seen_this_turn: bool = False
    quote: dict = None
    quote_in_force: dict = None
    pending_update: dict = None
    quote_error: str = None
    quote_seen_this_turn: bool = False
    quote_updates: list = field(default_factory=list)
    report: str = None
    finished: bool = False
    status: str = "running"
    error: str = None
    abort_reason: str = None
    orch_task: asyncio.Task = None

    @property
    def settings(self):
        return self.cfg["harness"]

    def tools_for(self, role):
        return self.settings["phase_tools"][role]

    def latest_sub(self, unit_id):
        matches = [s for s in self.subagents if s.unit_id == unit_id]
        return matches[-1] if matches else None

    def abort(self, reason):
        """A subagent hit a cap: stop the orchestrator."""
        if self.abort_reason is None:
            self.abort_reason = reason
            if self.orch_task and not self.orch_task.done():
                self.orch_task.cancel()
