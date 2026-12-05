"""Trigger registry. Each trigger is enabled and parameterised in config (harness.triggers); all off by default."""
from .every_n_sim_minutes import EveryNSimMinutes
from .on_subagent_return import OnSubagentReturn

REGISTRY = {t.NAME: t for t in (OnSubagentReturn, EveryNSimMinutes)}


def load(settings):
    """Instances of the enabled triggers; the other keys of each config entry are constructor arguments."""
    return [REGISTRY[name](**{k: v for k, v in conf.items() if k != "enabled"})
            for name, conf in settings["triggers"].items() if conf.get("enabled")]


def fired(triggers, state):
    """Names of the triggers that fire now (every trigger is checked, so each keeps its own state)."""
    return [t.NAME for t in triggers if t.should_fire(state)]
