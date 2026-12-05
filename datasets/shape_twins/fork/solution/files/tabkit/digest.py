"""Report of a cleaned table plus a profile of the raw table (unit: digest)."""
from .profile import profile_table, render_profile
from .report import build_report


def build_digest(result, table) -> str:
    return build_report(result) + "\n" + render_profile(profile_table(table))
