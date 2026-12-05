"""Repository file helpers shared by the file tools. Paths are confined to the repo."""
import os
from pathlib import Path

from .base import ToolError


def resolve(ctx, path):
    repo = ctx.state.repo
    target = (repo / (path or ".")).resolve()
    if target != repo and repo not in target.parents:
        raise ToolError(f"path '{path}' is outside the repository")
    return target


def rel(ctx, p):
    return p.relative_to(ctx.state.repo).as_posix() or "."


def truncate(ctx, text):
    limit = int(ctx.settings["max_tool_output_chars"])
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n...[truncated {len(text) - limit} chars]"


def skip_dirs(ctx):
    return set(ctx.settings["repo_skip_dirs"])


def walk_files(ctx, root):
    if root.is_file():
        yield root
        return
    skip = skip_dirs(ctx)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip)
        for name in sorted(filenames):
            yield Path(dirpath) / name


def read_exact(target, path):
    """File text with line endings untouched; ToolError if it is not UTF-8."""
    try:
        with open(target, encoding="utf-8", newline="") as f:
            return f.read()
    except UnicodeDecodeError as exc:
        raise ToolError(f"'{path}' is not valid UTF-8 text: {exc}")


def write_exact(target, text):
    with open(target, "w", encoding="utf-8", newline="") as f:
        f.write(text)
