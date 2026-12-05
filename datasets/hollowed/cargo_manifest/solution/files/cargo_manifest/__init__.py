"""Read Cargo.toml the way ``cargo metadata --no-deps`` reports it, without cargo."""

from .errors import ManifestError
from .manifest import Dependency, Package, find_workspace_root, read_manifest

__all__ = ["Dependency", "ManifestError", "Package", "find_workspace_root", "read_manifest"]
__version__ = "0.1.0"
