"""One Quote-and-Deliver episode: Plan, Quote, Execute (Grade runs afterwards, in the verifier)."""
import asyncio
import time
import traceback

from . import progress
from .accounting.caps import CapExceeded
from .phases import close, execute, plan, quote, setup
from .subagent import cancel_all


class Episode:
    def __init__(self, cfg, client, model, repo, artifacts_dir, instruction, fixed_tool_seconds=None):
        self.state = setup.run(cfg, client, model, repo, artifacts_dir, instruction, fixed_tool_seconds)

    async def run(self):
        state = self.state
        state.orch_task = asyncio.create_task(self._orchestrator_phases())
        try:
            await state.orch_task
            state.status = "finished"
        except asyncio.CancelledError:
            if state.abort_reason is None:
                raise
            state.status = f"cap_{state.abort_reason}"
        except CapExceeded as exc:
            state.status = f"cap_{exc.reason}"
        except Exception:
            state.status, state.error = "error", traceback.format_exc()
        finally:
            if state.wall_end_s is None:
                state.wall_end_s = time.time()
            await cancel_all(state)
        progress.episode_end(state)
        close.run(state)
        return state.status

    async def _orchestrator_phases(self):
        state = self.state
        state.wall_start_s = time.time()
        for name, phase in (("Plan", plan), ("Quote", quote), ("Execute", execute)):
            if phase is execute:
                state.execute_wall_start_s = time.time()
            progress.phase(state, name)
            await phase.run(state)
        state.wall_end_s = time.time()
