"""Fires each time the orchestrator's clock passes another `minutes` simulated minutes since Execute began."""
from .base import Trigger


class EveryNSimMinutes(Trigger):
    NAME = "every_n_sim_minutes"

    def __init__(self, minutes):
        if not minutes > 0:
            raise ValueError("every_n_sim_minutes: minutes must be > 0")
        self.period_s = minutes * 60
        self.next_s = None

    def should_fire(self, state):
        t = state.orchestrator.clock.t
        if self.next_s is None:
            self.next_s = t + self.period_s
        if t < self.next_s:
            return False
        while self.next_s <= t:
            self.next_s += self.period_s
        return True
