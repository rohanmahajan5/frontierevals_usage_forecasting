"""Hard caps that end an episode as not delivered."""
SECONDS_PER_MINUTE = 60.0


class CapExceeded(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def check_tokens(caps, total_tokens):
    if total_tokens > caps["MAX_TOTAL_TOKENS"]:
        raise CapExceeded("tokens")


def check_sim_time(caps, clock):
    if clock.t > caps["MAX_SIM_MINUTES"] * SECONDS_PER_MINUTE:
        raise CapExceeded("sim_time")
