"""Per-agent simulated clock. Each agent's timeline starts where its spawner's clock was."""


class SimClock:
    def __init__(self, start=0.0):
        self.t = float(start)

    def advance(self, seconds):
        start = self.t
        self.t = start + float(seconds)
        return start, self.t

    def advance_to(self, t):
        start = self.t
        self.t = max(self.t, float(t))
        return start, self.t
