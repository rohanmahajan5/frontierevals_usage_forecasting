"""edit: exact string replace; old_string must occur exactly once (subagents only)."""
from . import repo_fs
from .base import ToolError

NAME = "edit"
SCHEMA = {
    "description": "Edit a file by exact string replacement: replaces old_string with new_string. old_string "
                   "must match the file's current text exactly (including whitespace and indentation) and occur "
                   "exactly once; otherwise nothing is changed and an error is returned, so include enough "
                   "surrounding lines to make it unique. Use write_file to create a file or rewrite it entirely.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path relative to the repository root."},
            "old_string": {"type": "string", "description": "Exact text to replace; must occur exactly once."},
            "new_string": {"type": "string", "description": "Replacement text."},
        },
        "required": ["path", "old_string", "new_string"],
    },
}


def count_occurrences(text, sub):
    """Occurrences of `sub`, counting overlapping ones ('aa' occurs twice in 'aaa')."""
    n, i = 0, text.find(sub)
    while i != -1:
        n, i = n + 1, text.find(sub, i + 1)
    return n


async def run(ctx, path, old_string, new_string):
    target = repo_fs.resolve(ctx, path)
    if not target.is_file():
        raise ToolError(f"'{path}' is not a file")
    if not old_string:
        raise ToolError("old_string must be non-empty")
    text = repo_fs.read_exact(target, path)
    n = count_occurrences(text, old_string)
    if n == 0:
        raise ToolError(f"old_string not found in '{path}'")
    if n > 1:
        raise ToolError(f"old_string occurs {n} times in '{path}'; include more context so it occurs exactly once")
    repo_fs.write_exact(target, text.replace(old_string, new_string, 1))
    ctx.note_write(path)
    return f"Edited {repo_fs.rel(ctx, target)} (1 replacement)"
