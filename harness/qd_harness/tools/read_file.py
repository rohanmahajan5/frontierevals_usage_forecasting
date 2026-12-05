"""read_file: read a text file, optionally a line range (read-only)."""
from . import repo_fs
from .base import ToolError

NAME = "read_file"
SCHEMA = {
    "description": "Read a text file from the repository. Long output is truncated.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path relative to the repository root."},
            "start_line": {"type": "integer", "description": "First line to return (1-based, inclusive). Optional."},
            "end_line": {"type": "integer", "description": "Last line to return (1-based, inclusive). Optional."},
        },
        "required": ["path"],
    },
}


async def run(ctx, path, start_line=None, end_line=None):
    target = repo_fs.resolve(ctx, path)
    if not target.is_file():
        raise ToolError(f"'{path}' is not a file")
    with open(target, encoding="utf-8", errors="replace", newline="") as f:
        text = f.read()
    if start_line or end_line:
        lines = text.splitlines(keepends=True)
        start = max(int(start_line or 1), 1) - 1
        end = int(end_line) if end_line else len(lines)
        text = "".join(lines[start:end])
    return repo_fs.truncate(ctx, text)
