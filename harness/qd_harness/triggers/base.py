"""What every trigger provides. A trigger opens an update point in Execute: the orchestrator may call
update_quote on its next turn. Parameters come from config (harness.triggers.<NAME>)."""


class Trigger:
    NAME = None

    def should_fire(self, state) -> bool:
        """Checked before each orchestrator turn in Execute."""
        raise NotImplementedError
