"""grep: regex search over repository files (read-only)."""
import fnmatch
import re

from . import repo_fs
from .base import ToolError

NAME = "grep"
SCHEMA = {
    "description": "Search file contents in the repository with a Python regular expression. "
                   "Returns matching lines as 'path:line: text'.",
    "parameters": {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "Python regular expression."},
            "path": {"type": "string", "description": "File or directory to search, relative to the repository "
                                                      "root. Default '.'."},
            "glob": {"type": "string", "description": "Only search files whose name matches this glob, "
                                                      "e.g. '*.py'. Optional."},
        },
        "required": ["pattern"],
    },
}


async def run(ctx, pattern, path=".", glob=None):
    try:
        regex = re.compile(pattern)
    except re.error as exc:
        raise ToolError(f"bad regex: {exc}")
    hits = []
    for f in repo_fs.walk_files(ctx, repo_fs.resolve(ctx, path)):
        if glob and not fnmatch.fnmatch(f.name, glob):
            continue
        try:
            text = f.read_text(errors="strict")
        except (UnicodeDecodeError, OSError):
            continue
        hits += [f"{repo_fs.rel(ctx, f)}:{n}: {line}" for n, line in enumerate(text.splitlines(), 1)
                 if regex.search(line)]
    return repo_fs.truncate(ctx, "\n".join(hits) or "(no matches)")
