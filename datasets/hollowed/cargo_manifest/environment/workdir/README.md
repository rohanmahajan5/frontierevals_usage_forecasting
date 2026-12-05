# cargo-manifest

Pure-Python Cargo.toml reader that reports what `cargo metadata --no-deps` reports for a package, without cargo.

```python
from cargo_manifest import read_manifest

pkg = read_manifest("crates/member/Cargo.toml")   # workspace root found and applied
print(pkg.version, pkg.edition)
for dep in pkg.dependencies:
    print(dep.name, dep.req, dep.kind, dep.target, dep.optional)
```

```
$ cargo-manifest crates/member/Cargo.toml   # JSON shaped like packages[0]
```

## Why

`cargo metadata` is the only complete reader of a manifest, and it needs a Rust toolchain. Reading `Cargo.toml` by hand misses most of what cargo does:

- `version = "1.2"` is reported as `^1.2`, `1.x` as `1.*`, `>= 1, < 2` as `>=1, <2`.
- `dep.workspace = true` takes version, source, `package` and default features from `[workspace.dependencies]`, and adds features and `optional` from the member.
- `package = "real"` renames the dependency; the crate name and the `rename` field differ.
- `[target.'cfg(...)'.dependencies]` keys are normalized (`cfg( unix )` is reported as `cfg(unix)`).
- `field.workspace = true` inherits package metadata, with `license-file` and `readme` rewritten relative to the member.
- The member's workspace root is found by walking up, honoring `members`, `exclude` and `package.workspace`.

Measured: `python scripts/differential.py --dest DIR` against real cargo 1.98.1 (`cargo metadata --no-deps --offline`) on 13 workspaces pinned by commit SHA (tokio, serde, clap, ripgrep, uv, tauri, cargo, hyper, starship, bat, bevy, rust-analyzer, burn). Every package is read with `read_manifest` and compared to cargo's entry.

```
packages compared: 361; fully identical (all fields, order included): 361/361 = 100.00%
dependency entries in cargo output: 4943; all fields equal: 4943/4943 = 100.00%
  missing in reader: 0; extra in reader: 0
per dependency kind:
  build: 46/46      dev: 577/577      normal: 4052/4052
  target-build: 1/1      target-dev: 24/24      target-normal: 243/243
```

Each of the 11 dependency fields and each of the 21 package fields is 100.00% on this corpus (`scripts/differential.py` prints the full per-field table). Dependency order matches cargo's in all 361 packages. The comparison is sensitive: with the requirement normalization disabled, the same script reports 1/57 dependency entries equal on bat.

Incumbents, measured on the same 4,943 entries with the same scoring (name, requirement, kind, optional, default features all correct):

| Reader | Language | Correct entries | Notes |
|---|---|---:|---|
| cargo-manifest | Python | 100.0% | this package |
| cdxgen `parseCargoTomlData` | Node | 98.3% | 4857/4943 in the earlier research run; not importable as a library, and it aggregates members of a root that is both package and workspace |
| osv-scalibr `cargotoml` | Go | 35.7% | reads only `[dependencies]`; ignores `workspace = true`, `package =` and target tables |
| scancode-toolkit parse step | Python | 31.7% | see below |

The cdxgen and osv-scalibr figures come from the research run that preceded this package (361 manifests from the same 13 repositories at earlier commits), not from a re-run here. The scancode figure is the parse step only: `python bench/scancode_parse_step.py --dest DIR` scores a replica of `CargoTomlHandler.parse` and `dependency_mapper` written from scancode's source, not the shipped package, on the pinned corpus: 1565/4943 = 31.7% fully correct (94.6% identified by name and kind). Scancode resolves workspace inheritance in a separate assemble step that this measurement does not run. The PyPI packages `cargo-parse` (fails on manifests without `version`) and `cargo2rpm` (shells out to cargo) were also checked.

## Installation

```
pip install cargo-manifest
```

Python 3.11 or newer. No runtime dependencies (the standard library `tomllib` does the TOML parsing).

## Usage

### Read a package

```python
from cargo_manifest import read_manifest

pkg = read_manifest("Cargo.toml")     # a file, or a directory containing Cargo.toml
pkg.to_dict()                         # cargo metadata packages[0] subset, JSON-ready
```

### Find the workspace root

```python
from cargo_manifest import find_workspace_root

find_workspace_root("crates/member/Cargo.toml")   # Path to the root Cargo.toml, or None
```

### Command line

```
cargo-manifest [--compact] <path/to/Cargo.toml | dir>
```

## Reference

### `read_manifest(path) -> Package`

Reads the manifest at `path`. Raises `ManifestError` for anything cargo would also reject (and a few things it would not verify without a registry; see Limitations).

`Package` fields, all as in `cargo metadata`: `name`, `version`, `license`, `license_file`, `description`, `dependencies`, `features`, `manifest_path`, `metadata`, `publish`, `authors`, `categories`, `keywords`, `readme`, `repository`, `homepage`, `documentation`, `edition`, `links`, `default_run`, `rust_version`. `workspace_root` is the root manifest path or `None`. `to_dict()` also emits `source: null`. `id` and `targets` are not produced.

`Dependency` fields: `name`, `source`, `req`, `kind` (`None`, `"dev"`, `"build"`), `rename`, `optional`, `uses_default_features`, `features`, `target`, `registry`, `path` (only for path dependencies). Dependencies are in cargo's order: normal, dev, build, then per target (sorted by key) normal, build, dev; sorted by table key within each table.

### `find_workspace_root(path) -> Path | None`

Root manifest of the workspace that governs `path`. `None` for a standalone package and for a package matched by `workspace.exclude`. Raises `ManifestError` when a workspace above the package does not include it.

### CLI

| Argument | Description |
|---|---|
| `manifest` | Path to a Cargo.toml or a directory containing one |
| `--compact` | One line of JSON instead of indented JSON |

| Exit code | Meaning |
|---|---|
| 0 | JSON printed on stdout |
| 2 | Manifest could not be read, or invalid arguments; message on stderr |

### Behaviors matched to cargo

- Legacy spellings `dev_dependencies`, `build_dependencies` and `default_features` are accepted; the hyphenated spelling wins when both are present.
- With `workspace = true`, the member's own `version`, `path`, `git` and `package` are ignored. Features are the workspace's followed by the member's, without deduplication. Default features are off only when the workspace entry says `false` and the member does not say `true`.
- Optional dependencies that no feature references with `dep:` get an implicit feature `name = ["dep:name"]`.
- `publish` is `[]` when `publish = false` or when `version` is absent, `None` otherwise unless a registry list is given. A missing `version` is reported as `0.0.0`.
- `readme` defaults to `README.md`, `README.txt` or `README` if present in the package directory.
- `registry = "name"` is resolved from `CARGO_REGISTRIES_<NAME>_INDEX`, then `.cargo/config.toml` files from the manifest directory upward, then `$CARGO_HOME`.
- Path dependencies inside the workspace directory count as members, transitively.

## How it works

`tomllib` parses the manifest. Requirements go through a port of the Rust `semver` crate's parser and printer, target keys through a port of the `cargo-platform` cfg parser and printer. Workspace discovery walks parent directories and matches `members` and `exclude` globs (`*`, `?`, `[...]`, `**`, per path component). Every rule was checked against real cargo, on the fixtures in `tests/fixtures` (expected output captured from cargo, paths made relative) and on the pinned corpus.

## Limitations

- Out of scope: feature resolution, `[patch]`, `[replace]`, lockfiles, version matching.
- `id` and `targets` are not reported. `features` is the manifest table plus implicit features, not a resolved set.
- Cargo searches `.cargo/config.toml` from the working directory; this package searches from the manifest directory. Other config (source replacement, `[env]`) is not read.
- Workspace membership is checked only for the manifest being read. Cargo also rejects a workspace when any glob-matched directory lacks a manifest; this package does not.
- Error messages differ from cargo's. The set of rejected manifests was compared on 33 malformed fixtures, not exhaustively.
- Unstable keys (`artifact`, `lib`) are ignored. Unknown keys are ignored silently.
- Cargo 1.98.1 is the only version compared. Behavior of older or newer cargo may differ.

## Compatibility

Run here: Python 3.14.7, macOS arm64, cargo 1.98.1. Python 3.11 to 3.13 are covered by the CI matrix only and were not run.

## Development

```
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest -q
.venv/bin/python -m mypy --strict src tests scripts bench
```

Offline tests need no cargo. Oracle tests use `CARGO=/path/to/cargo` (or `cargo` on PATH) and skip with a message otherwise. The corpus test is opt-in: `CARGO_MANIFEST_CORPUS=1` (network, shallow clones by commit SHA into a temporary directory; `CARGO_MANIFEST_CORPUS_DIR` reuses a directory). Regenerate fixture expectations with `python scripts/capture_fixtures.py`.

## License

MIT. See [LICENSE](LICENSE).
