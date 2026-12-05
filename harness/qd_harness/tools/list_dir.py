"""list_dir: list a directory (read-only)."""
from . import repo_fs
from .base import ToolError

NAME = "list_dir"
SCHEMA = {
    "description": "List the entries of a directory in the repository. Directories end with '/'. "
                   "Skips .git and __pycache__.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Directory path relative to the repository root. Default '.'."},
            "recursive": {"type": "boolean", "description": "List all files below the directory instead of only "
                                                            "its direct entries. Default false."},
        },
        "required": [],
    },
}


async def run(ctx, path=".", recursive=False):
    target = repo_fs.resolve(ctx, path)
    if not target.is_dir():
        raise ToolError(f"'{path}' is not a directory")
    if recursive:
        lines = [repo_fs.rel(ctx, p) for p in repo_fs.walk_files(ctx, target)]
    else:
        skip = repo_fs.skip_dirs(ctx)
        lines = [p.name + ("/" if p.is_dir() else "") for p in sorted(target.iterdir()) if p.name not in skip]
    return repo_fs.truncate(ctx, "\n".join(lines) or "(empty)")
