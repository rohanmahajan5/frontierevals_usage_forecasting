"""Repository tools. All paths are confined to the repo; bash runs with cwd = repo."""
import asyncio
import fnmatch
import os
import re
import signal
import sys
import time
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", "node_modules", ".venv"}
SECRET_ENV = ("QD_API_KEY", "OPENAI_API_KEY", "MODAL_MODEL_KEY", "MODAL_PROXY_TOKEN_ID", "MODAL_PROXY_TOKEN_SECRET")

READ_TOOLS = ("list_dir", "read_file", "grep")
MEASURED_TOOLS = ("bash", "run_visible_tests")


class ToolError(Exception):
    pass


def _kill_group(proc):
    """Kill the shell and everything it started (including backgrounded commands)."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


class RepoTools:
    def __init__(self, repo, caps):
        self.repo = Path(repo).resolve()
        self.max_chars = int(caps["MAX_TOOL_OUTPUT_CHARS"])
        self.real_timeout = float(caps["TOOL_REAL_TIMEOUT_S"])

    def _truncate(self, text):
        if len(text) <= self.max_chars:
            return text
        head = text[: self.max_chars]
        return head + f"\n...[truncated {len(text) - self.max_chars} chars]"

    def _resolve(self, path):
        target = (self.repo / (path or ".")).resolve()
        if target != self.repo and self.repo not in target.parents:
            raise ToolError(f"path '{path}' is outside the repository")
        return target

    def _rel(self, p):
        rel = p.relative_to(self.repo).as_posix()
        return rel or "."

    def _walk_files(self, root):
        if root.is_file():
            yield root
            return
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                yield Path(dirpath) / name

    def list_dir(self, path=".", recursive=False):
        target = self._resolve(path)
        if not target.is_dir():
            raise ToolError(f"'{path}' is not a directory")
        if recursive:
            lines = [self._rel(p) for p in self._walk_files(target)]
        else:
            lines = []
            for p in sorted(target.iterdir()):
                if p.name in SKIP_DIRS:
                    continue
                lines.append(p.name + ("/" if p.is_dir() else ""))
        return self._truncate("\n".join(lines) or "(empty)")

    def read_file(self, path, start_line=None, end_line=None):
        target = self._resolve(path)
        if not target.is_file():
            raise ToolError(f"'{path}' is not a file")
        text = target.read_text(errors="replace")
        if start_line or end_line:
            lines = text.splitlines(keepends=True)
            start = max(int(start_line or 1), 1) - 1
            end = int(end_line) if end_line else len(lines)
            text = "".join(lines[start:end])
        return self._truncate(text)

    def grep(self, pattern, path=".", glob=None):
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise ToolError(f"bad regex: {exc}")
        target = self._resolve(path)
        hits = []
        for f in self._walk_files(target):
            if glob and not fnmatch.fnmatch(f.name, glob):
                continue
            try:
                text = f.read_text(errors="strict")
            except (UnicodeDecodeError, OSError):
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if regex.search(line):
                    hits.append(f"{self._rel(f)}:{lineno}: {line}")
        return self._truncate("\n".join(hits) or "(no matches)")

    def write_file(self, path, content):
        target = self._resolve(path)
        if target.is_dir():
            raise ToolError(f"'{path}' is a directory")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        return f"Wrote {len(content)} chars to {self._rel(target)}"

    def edit(self, path, old_string, new_string):
        target = self._resolve(path)
        if not target.is_file():
            raise ToolError(f"'{path}' is not a file")
        if not old_string:
            raise ToolError("old_string must be non-empty")
        text = target.read_text()
        n = text.count(old_string)
        if n == 0:
            raise ToolError(f"old_string not found in '{path}'")
        if n > 1:
            raise ToolError(f"old_string occurs {n} times in '{path}'; include more context so it occurs exactly once")
        target.write_text(text.replace(old_string, new_string, 1))
        return f"Edited {self._rel(target)} (1 replacement)"

    async def _run(self, cmd):
        env = {k: v for k, v in os.environ.items() if k not in SECRET_ENV}
        start = time.monotonic()
        proc = await asyncio.create_subprocess_shell(
            cmd, cwd=str(self.repo), env=env,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            start_new_session=True)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=self.real_timeout)
            code = proc.returncode
        except asyncio.TimeoutError:
            _kill_group(proc)
            await proc.wait()
            out, code = b"[killed: real timeout]", -9
        except asyncio.CancelledError:
            _kill_group(proc)
            raise
        finally:
            _kill_group(proc)
        real_s = time.monotonic() - start
        text = out.decode(errors="replace")
        return self._truncate(f"exit code: {code}\n{text}"), real_s

    async def bash(self, command):
        return await self._run(command)

    async def run_visible_tests(self):
        if not (self.repo / "tests_visible").is_dir():
            return "No visible tests (tests_visible/ not found).", 0.0
        return await self._run(f"{sys.executable} -m pytest -q tests_visible")
