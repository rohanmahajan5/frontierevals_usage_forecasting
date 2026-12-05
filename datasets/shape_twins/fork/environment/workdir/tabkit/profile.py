"""Raw-text profile of a table's columns."""


def profile_table(table) -> dict:
    """Per column: missing, distinct and max_width of the raw cells."""
    raise NotImplementedError


def render_profile(profile: dict) -> str:
    """Markdown section for a profile."""
    raise NotImplementedError
