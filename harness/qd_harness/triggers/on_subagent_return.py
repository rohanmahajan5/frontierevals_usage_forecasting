"""Fires after a `wait` has returned results from subagents not returned before."""
from .base import Trigger


class OnSubagentReturn(Trigger):
    NAME = "on_subagent_return"

    def __init__(self):
        self.seen = 0

    def should_fire(self, state):
        returned = len(state.returned_units)
        fire, self.seen = returned > self.seen, returned
        return fire
