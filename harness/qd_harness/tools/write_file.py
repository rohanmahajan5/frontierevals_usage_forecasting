"""write_file: create or overwrite a file (subagents only)."""
from . import repo_fs
from .base import ToolError

NAME = "write_file"
SCHEMA = {
    "description": "Create or overwrite a file in the repository with the given content. "
                   "Parent directories are created as needed.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path relative to the repository root."},
            "content": {"type": "string", "description": "The full new content of the file."},
        },
        "required": ["path", "content"],
    },
}


async def run(ctx, path, content):
    target = repo_fs.resolve(ctx, path)
    if target.is_dir():
        raise ToolError(f"'{path}' is a directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    ctx.note_write(path)
    return f"Wrote {len(content)} chars to {repo_fs.rel(ctx, target)}"
