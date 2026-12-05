"""Differential test of cargo_manifest against ``cargo metadata --no-deps``.

Shallow-fetches a pinned set of real workspaces (by commit SHA) into a scratch
directory, runs cargo and cargo_manifest on every package, and compares the two
field by field. Third-party manifests are never committed.

    python scripts/differential.py --dest /path/to/scratch [--keep] [--json out.json]

Environment: ``CARGO`` names the cargo binary (default: ``cargo`` on PATH). Cargo is
always run with ``--offline``. ``RUSTUP_TOOLCHAIN`` is passed through so a
``rust-toolchain.toml`` in a corpus repo does not trigger a download.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from cargo_manifest import ManifestError, read_manifest  # noqa: E402

# name -> (repository, commit)
CORPUS: dict[str, tuple[str, str]] = {
    "tokio": ("tokio-rs/tokio", "e133b6fec055d5cab447c06f953d330ce34f1517"),
    "serde": ("serde-rs/serde", "6693a89cca77e0151437da1c7f890090b9ebf04c"),
    "clap": ("clap-rs/clap", "6cde7384bc47913bdbf456cd2f0e3ebb94cb3557"),
    "ripgrep": ("BurntSushi/ripgrep", "3fce3b5bb0236da2df6d99672afb8a719642eca7"),
    "uv": ("astral-sh/uv", "4ee26bb3057c2a6e997ae4de5710affc69533996"),
    "tauri": ("tauri-apps/tauri", "c9a3cb892e901e39ca46aad2ff6b14aac21fea0d"),
    "cargo": ("rust-lang/cargo", "523e530d77cce92813eebbf6ac009a04f2df2ac2"),
    "hyper": ("hyperium/hyper", "e60932da8fb37c0060ff929bfc9dc234e2e44e8b"),
    "starship": ("starship/starship", "131bf9552d7e927607e155ea3a9b8c8a170a0356"),
    "bat": ("sharkdp/bat", "4987f76709aae3a1c4db723c53874c9ddcb0c4fd"),
    "bevy": ("bevyengine/bevy", "92a29e701a6b0bf8846484c3999c2ba97d90dd06"),
    "rust-analyzer": ("rust-lang/rust-analyzer", "03fcb77246f2568adb0e9b2fa60d19c6cc1686f4"),
    "burn": ("tracel-ai/burn", "53ebdce405e2e71950e9a7ee511c611040468f98"),
}

DEP_FIELDS = (
    "name",
    "source",
    "req",
    "kind",
    "rename",
    "optional",
    "uses_default_features",
    "features",
    "target",
    "registry",
    "path",
)
PACKAGE_FIELDS = (
    "name",
    "version",
    "license",
    "license_file",
    "description",
    "source",
    "features",
    "manifest_path",
    "metadata",
    "publish",
    "authors",
    "categories",
    "keywords",
    "readme",
    "repository",
    "homepage",
    "documentation",
    "edition",
    "links",
    "default_run",
    "rust_version",
)


def fetch(name: str, dest: Path) -> Path:
    """Fetch one pinned repository into ``dest/name`` (no-op when already there)."""
    repo, sha = CORPUS[name]
    target = dest / name
    if (target / ".git").is_dir():
        head = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
        ).stdout.strip()
        if head == sha:
            return target
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)
    url = f"https://github.com/{repo}.git"
    for cmd in (
        ["git", "init", "-q"],
        ["git", "remote", "add", "origin", url],
        ["git", "fetch", "-q", "--depth", "1", "origin", sha],
        ["git", "checkout", "-q", "FETCH_HEAD"],
    ):
        subprocess.run(cmd, cwd=target, check=True)
    return target


def cargo_metadata(cargo: str, root: Path) -> list[dict[str, Any]]:
    proc = subprocess.run(
        [cargo, "metadata", "--no-deps", "--format-version", "1", "--offline", "--manifest-path", str(root / "Cargo.toml")],
        capture_output=True,
        text=True,
        check=False,
        cwd=root,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[-500:])
    packages: list[dict[str, Any]] = json.loads(proc.stdout)["packages"]
    return packages


def dep_class(dep: dict[str, Any]) -> str:
    return ("target-" if dep["target"] else "") + (dep["kind"] or "normal")


def dep_key(dep: dict[str, Any]) -> tuple[str, str, str]:
    return (dep["kind"] or "", dep["target"] or "", dep["rename"] or dep["name"])


class Tally:
    def __init__(self) -> None:
        self.packages = 0
        self.packages_exact = 0
        self.package_field: collections.Counter[str] = collections.Counter()
        self.deps = 0
        self.deps_exact = 0
        self.deps_missing = 0
        self.deps_extra = 0
        self.dep_field: collections.Counter[str] = collections.Counter()
        self.class_total: collections.Counter[str] = collections.Counter()
        self.class_exact: collections.Counter[str] = collections.Counter()
        self.order_exact = 0
        self.errors: list[str] = []
        self.diffs: list[str] = []


def compare_package(tally: Tally, theirs: dict[str, Any], repo: str) -> None:
    tally.packages += 1
    label = f"{repo}:{theirs['name']}"
    try:
        mine = read_manifest(theirs["manifest_path"]).to_dict()
    except ManifestError as exc:
        tally.errors.append(f"{label}: {exc}")
        tally.deps += len(theirs["dependencies"])
        tally.deps_missing += len(theirs["dependencies"])
        for dep in theirs["dependencies"]:
            tally.class_total[dep_class(dep)] += 1
        return
    exact = True
    for f in PACKAGE_FIELDS:
        if mine[f] == theirs[f]:
            tally.package_field[f] += 1
        else:
            exact = False
            tally.diffs.append(f"{label} package.{f}: cargo={theirs[f]!r} mine={mine[f]!r}")
    their_deps: list[dict[str, Any]] = theirs["dependencies"]
    my_deps: list[dict[str, Any]] = mine["dependencies"]
    if [dep_key(d) for d in their_deps] == [dep_key(d) for d in my_deps]:
        tally.order_exact += 1
    else:
        exact = False
    pool: dict[tuple[str, str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for d in my_deps:
        pool[dep_key(d)].append(d)
    for d in their_deps:
        tally.deps += 1
        cls = dep_class(d)
        tally.class_total[cls] += 1
        candidates = pool.get(dep_key(d))
        if not candidates:
            tally.deps_missing += 1
            exact = False
            tally.diffs.append(f"{label} dep missing in mine: {d['name']} {cls}")
            continue
        m = candidates.pop(0)
        ok = True
        for f in DEP_FIELDS:
            if m.get(f) == d.get(f):
                tally.dep_field[f] += 1
            else:
                ok = False
                tally.diffs.append(f"{label} dep {d['name']} ({cls}) {f}: cargo={d.get(f)!r} mine={m.get(f)!r}")
        if ok:
            tally.deps_exact += 1
            tally.class_exact[cls] += 1
        else:
            exact = False
    leftover = sum(len(v) for v in pool.values())
    if leftover:
        tally.deps_extra += leftover
        exact = False
        tally.diffs.append(f"{label}: {leftover} dependencies only in mine")
    if exact:
        tally.packages_exact += 1


def pct(a: int, b: int) -> str:
    return f"{a}/{b} = {100 * a / b:.2f}%" if b else "n/a"


def report(tally: Tally, per_repo: dict[str, tuple[int, int]]) -> dict[str, Any]:
    lines = [
        f"packages compared: {tally.packages}; fully identical (all fields, order included): {pct(tally.packages_exact, tally.packages)}",
        f"dependency entries in cargo output: {tally.deps}; all fields equal: {pct(tally.deps_exact, tally.deps)}",
        f"  missing in reader: {tally.deps_missing}; extra in reader: {tally.deps_extra}",
        f"  dependency order identical in {pct(tally.order_exact, tally.packages)} of packages",
        "per dependency field (of cargo's entries):",
    ]
    for f in DEP_FIELDS:
        lines.append(f"  {f}: {pct(tally.dep_field[f], tally.deps)}")
    lines.append("per dependency kind:")
    for cls in sorted(tally.class_total):
        lines.append(f"  {cls}: {pct(tally.class_exact[cls], tally.class_total[cls])}")
    lines.append("per package field:")
    for f in PACKAGE_FIELDS:
        lines.append(f"  {f}: {pct(tally.package_field[f], tally.packages)}")
    lines.append("per repository (packages, dependency entries):")
    for repo, (p, d) in per_repo.items():
        lines.append(f"  {repo}: {p} packages, {d} dependency entries")
    lines.append(f"reader errors: {len(tally.errors)}")
    for e in tally.errors[:20]:
        lines.append(f"  {e}")
    lines.append(f"differences: {len(tally.diffs)}")
    for dline in tally.diffs[:60]:
        lines.append(f"  {dline}")
    print("\n".join(lines))
    return {
        "packages": tally.packages,
        "packages_exact": tally.packages_exact,
        "deps": tally.deps,
        "deps_exact": tally.deps_exact,
        "deps_missing": tally.deps_missing,
        "deps_extra": tally.deps_extra,
        "order_exact": tally.order_exact,
        "dep_field": dict(tally.dep_field),
        "class_total": dict(tally.class_total),
        "class_exact": dict(tally.class_exact),
        "package_field": dict(tally.package_field),
        "errors": tally.errors,
        "diffs": tally.diffs,
        "per_repo": {k: list(v) for k, v in per_repo.items()},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dest", required=True, type=Path, help="directory to clone the corpus into")
    parser.add_argument("--only", nargs="*", help="restrict to these corpus names")
    parser.add_argument("--keep", action="store_true", help="keep the clones afterwards")
    parser.add_argument("--json", type=Path, help="write the raw tally here")
    args = parser.parse_args()
    cargo = os.environ.get("CARGO") or shutil.which("cargo")
    if not cargo:
        print("cargo not found: set CARGO or put cargo on PATH", file=sys.stderr)
        return 2
    args.dest.mkdir(parents=True, exist_ok=True)
    tally = Tally()
    per_repo: dict[str, tuple[int, int]] = {}
    try:
        for name in args.only or list(CORPUS):
            root = fetch(name, args.dest)
            packages = cargo_metadata(cargo, root)
            per_repo[name] = (len(packages), sum(len(p["dependencies"]) for p in packages))
            for pkg in packages:
                compare_package(tally, pkg, name)
    finally:
        if not args.keep:
            for name in CORPUS:
                shutil.rmtree(args.dest / name, ignore_errors=True)
    data = report(tally, per_repo)
    if args.json:
        args.json.write_text(json.dumps(data, indent=1))
    return 0 if not tally.diffs and not tally.errors else 1


if __name__ == "__main__":
    sys.exit(main())
