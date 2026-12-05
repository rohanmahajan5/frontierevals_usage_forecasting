"""Harness only, before Plan: ledger and orchestrator clock at t = 0, orchestrator system prompt."""
from pathlib import Path

from .. import prompts
from ..accounting.ledger import Ledger
from ..accounting.sim_clock import SimClock
from ..state import Agent, EpisodeState

ORCHESTRATOR = "orchestrator"


def run(cfg, client, model, repo, artifacts_dir, instruction, fixed_tool_seconds=None):
    artifacts = Path(artifacts_dir)
    artifacts.mkdir(parents=True, exist_ok=True)
    system = prompts.render("orchestrator_system", **prompts.prompt_values(cfg, model))
    orchestrator = Agent(ORCHESTRATOR, SimClock(0.0), [{"role": "system", "content": system}])
    return EpisodeState(cfg=cfg, client=client, model=model, repo=Path(repo).resolve(),
                        artifacts=artifacts, instruction=instruction, ledger=Ledger(cfg, model),
                        orchestrator=orchestrator, fixed_tool_seconds=fixed_tool_seconds)
