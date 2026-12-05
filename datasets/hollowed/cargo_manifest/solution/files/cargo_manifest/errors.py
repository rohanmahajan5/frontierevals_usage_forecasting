"""Exception type raised for every problem with a manifest."""

from __future__ import annotations


class ManifestError(Exception):
    """A manifest could not be read, parsed or resolved."""
