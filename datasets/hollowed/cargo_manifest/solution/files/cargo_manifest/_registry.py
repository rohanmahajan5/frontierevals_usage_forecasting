"""Alternate registry lookup for ``registry = "name"`` dependencies."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .errors import ManifestError

CRATES_IO_INDEX = "https://github.com/rust-lang/crates.io-index"


def normalize_index_url(url: str) -> str:
    """Lowercase scheme and host and give a bare host the path ``/``, like the ``url`` crate."""
    prefix = ""
    rest = url
    if rest.startswith("sparse+"):
        prefix, rest = "sparse+", rest[len("sparse+") :]
    parts = urlsplit(rest)
    if not parts.scheme or not parts.netloc:
        return url
    path = parts.path or "/"
    return prefix + urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, parts.fragment))


def _config_files(start: Path) -> list[Path]:
    files: list[Path] = []
    for directory in (start, *start.parents):
        for name in ("config.toml", "config"):
            files.append(directory / ".cargo" / name)
    home = os.environ.get("CARGO_HOME")
    home_dir = Path(home) if home else Path.home() / ".cargo"
    files.extend([home_dir / "config.toml", home_dir / "config"])
    return files


def registry_index(name: str, manifest_dir: Path) -> str:
    """Return the normalised index URL for registry ``name``.

    Looks at ``CARGO_REGISTRIES_<NAME>_INDEX``, then ``.cargo/config.toml`` files
    from ``manifest_dir`` upward, then ``$CARGO_HOME``. Cargo itself searches from
    the working directory instead of the manifest directory.
    """
    if name == "crates-io":
        return CRATES_IO_INDEX
    env_key = "CARGO_REGISTRIES_" + name.upper().replace("-", "_") + "_INDEX"
    if env_key in os.environ:
        return normalize_index_url(os.environ[env_key])
    for path in _config_files(manifest_dir):
        if not path.is_file():
            continue
        try:
            with open(path, "rb") as fh:
                config = tomllib.load(fh)
        except (OSError, tomllib.TOMLDecodeError):
            continue
        registries = config.get("registries")
        if isinstance(registries, dict):
            entry = registries.get(name)
            if isinstance(entry, dict) and isinstance(entry.get("index"), str):
                return normalize_index_url(entry["index"])
    raise ManifestError(f"registry index was not found in any configuration: `{name}`")
