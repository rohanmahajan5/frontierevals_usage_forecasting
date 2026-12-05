"""What every tool module provides (NAME, SCHEMA, async run(ctx, **args)) and gets (ToolContext)."""
from dataclasses import dataclass


class ToolError(Exception):
    """Returned to the model as 'Error: ...'; the agent keeps going."""


@dataclass
class ToolResult:
    output: str
    real_s: float = None       # measured tools: real run time
    advance_to: float = None   # jump tools: absolute time the caller's clock moves to


@dataclass
class ToolContext:
    state: object
    agent: object

    @property
    def settings(self):
        return self.state.settings

    def note_write(self, path):
        if self.agent.sub is not None:
            self.agent.sub.files_written.append(str(path))
