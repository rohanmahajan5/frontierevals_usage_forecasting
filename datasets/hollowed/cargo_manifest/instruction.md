# Job: implement `cargo_manifest`

This repository is `cargo-manifest`, a pure-Python reader for Rust `Cargo.toml` manifests that reports what `cargo metadata` would (workspaces, inheritance, dependency tables, target cfgs, version requirements). Its code has been removed; the documentation and
other files remain. Implement the package `cargo_manifest/` at the repository
root so that it behaves as the documentation describes.

## Public contract

The package must provide this public API. Everything else, including internal modules,
helpers and data structures, is up to you.

```python
# cargo_manifest

class ManifestError(Exception):
    """A manifest could not be read, parsed or resolved."""

@dataclass(frozen=True)
class Dependency:
    """One dependency entry, with the fields ``cargo metadata`` prints."""
    name: str
    source: str | None
    req: str
    kind: str | None
    rename: str | None
    optional: bool
    uses_default_features: bool
    features: tuple[str, ...]
    target: str | None
    registry: str | None
    path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        ...

@dataclass
class Package:
    """The package described by a manifest."""
    name: str
    version: str
    license: str | None
    license_file: str | None
    description: str | None
    dependencies: list[Dependency]
    features: dict[str, list[str]]
    manifest_path: Path
    metadata: Any
    publish: list[str] | None
    authors: list[str]
    categories: list[str]
    keywords: list[str]
    readme: str | None
    repository: str | None
    homepage: str | None
    documentation: str | None
    edition: str
    links: str | None
    default_run: str | None
    rust_version: str | None
    workspace_root: Path | None = field(default=None)

    def to_dict(self) -> dict[str, Any]:
        """Return the ``packages[0]`` subset of ``cargo metadata`` as plain JSON data.

        ``id`` and ``targets`` are not included.
        """
        ...

def find_workspace_root(path: str | os.PathLike[str]) -> Path | None:
    """Return the workspace root manifest that governs ``path``, or None when standalone."""
    ...

def read_manifest(path: str | os.PathLike[str]) -> Package:
    """Read the manifest at ``path`` (a Cargo.toml file or its directory)."""
    ...



# cargo_manifest._cfg

def normalize_target(spec: str) -> str:
    """Return the ``target`` string ``cargo metadata`` reports for a target key."""
    ...



# cargo_manifest._globs

def expand(root: Path, pattern: str) -> Iterator[Path]:
    """Yield existing directories matched by ``pattern`` relative to ``root``."""
    ...

def matches(root: Path, pattern: str, directory: Path) -> bool:
    """True when ``directory`` is matched by ``pattern`` taken relative to ``root``."""
    ...



# cargo_manifest._semver

def normalize_req(text: str) -> str:
    """Return the string ``cargo metadata`` prints for a dependency requirement."""
    ...

def normalize_version(text: str) -> str:
    """Validate a full ``major.minor.patch[-pre][+build]`` version and re-print it."""
    ...



# cargo_manifest.cli

def main(argv: Sequence[str] | None=None) -> int:
    ...
```

## Working in the repo

- Python 3.12. No runtime dependencies (uses `tomllib`).
- `pytest tests_visible` runs a minimal smoke test (also available through
  `run_visible_tests()`). It does not check everything.
