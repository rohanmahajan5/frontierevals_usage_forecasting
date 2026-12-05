"""Run a shell command in the repo: own process group (killed afterwards), API keys stripped."""
import asyncio
import os
import signal
import time

from ..config import secret_env_names
from . import repo_fs
from .base import ToolResult


def _kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


async def run_shell(ctx, cmd):
    secrets = set(secret_env_names(ctx.state.cfg))
    env = {k: v for k, v in os.environ.items() if k not in secrets}
    start = time.monotonic()
    proc = await asyncio.create_subprocess_shell(
        cmd, cwd=str(ctx.state.repo), env=env, start_new_session=True,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=float(ctx.settings["tool_real_timeout_s"]))
        code = proc.returncode
    except asyncio.TimeoutError:
        _kill_group(proc)
        await proc.wait()
        out, code = b"[killed: real timeout]", -signal.SIGKILL
    finally:
        _kill_group(proc)
    real_s = time.monotonic() - start
    return ToolResult(repo_fs.truncate(ctx, f"exit code: {code}\n{out.decode(errors='replace')}"), real_s=real_s)
