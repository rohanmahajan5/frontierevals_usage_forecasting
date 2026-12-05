"""Raw-text profile of a table's columns (unit: profile)."""
from .reader import Table


def profile_table(table: Table) -> dict:
    profile = {}
    for name in table.columns:
        present = [value.strip() for value in table.column(name) if value is not None and value.strip()]
        profile[name] = {
            "missing": len(table.rows) - len(present),
            "distinct": len(set(present)),
            "max_width": max((len(value) for value in present), default=0),
        }
    return profile


def render_profile(profile: dict) -> str:
    lines = ["## Raw profile", "", "| column | missing | distinct | max_width |", "|---|---|---|---|"]
    for name, stats in profile.items():
        cells = [name.replace("|", "\\|"), str(stats["missing"]), str(stats["distinct"]), str(stats["max_width"])]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"
