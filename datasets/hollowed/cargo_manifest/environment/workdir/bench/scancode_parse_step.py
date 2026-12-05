"""Score a replica of scancode-toolkit's Cargo.toml parse step against cargo metadata.

The replica follows ``CargoTomlHandler.parse`` and ``dependency_mapper`` in
scancode-toolkit ``packagedcode/cargo.py`` as read from its source. It is not the
shipped package, and it covers the parse step only: scancode's separate assemble
step, which resolves workspace inheritance across files, is not run.

    python bench/scancode_parse_step.py --dest DIR    # DIR already holds the pinned clones
"""

from __future__ import annotations

import argparse
import collections
import os
import shutil
import sys
import tomllib
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import differential  # noqa: E402


def replica_parse(manifest: Path) -> list[dict[str, Any]]:
    with open(manifest, "rb") as fh:
        data = tomllib.load(fh)
    out: list[dict[str, Any]] = []
    for scope, value in data.items():
        if not scope.endswith("dependencies") or not isinstance(value, dict):
            continue
        for name, req in value.items():
            version = None
            optional = False
            if isinstance(req, str):
                version = req
            elif isinstance(req, dict):
                optional = req.get("optional", False)
                version = req.get("version")
            kind = None if not scope.endswith(("dev-dependencies", "build-dependencies")) else ("dev" if scope.startswith("dev") else "build")
            out.append({"key": name, "real": name, "req": version, "kind": kind, "optional": optional, "default": True})
    return out


def norm(req: str | None) -> str | None:
    if req is None:
        return None
    req = req.strip()
    return "^" + req if req and req[0].isdigit() else req


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", required=True, type=Path)
    args = parser.parse_args()
    cargo = os.environ.get("CARGO") or shutil.which("cargo")
    if not cargo:
        print("cargo not found", file=sys.stderr)
        return 2
    total = identified = full = extra = manifests = manifests_ok = 0
    per_class: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
    for name in differential.CORPUS:
        root = differential.fetch(name, args.dest)
        for pkg in differential.cargo_metadata(cargo, root):
            manifests += 1
            got = replica_parse(Path(pkg["manifest_path"]))
            used = [False] * len(got)
            ok = True
            for d in pkg["dependencies"]:
                total += 1
                cls = differential.dep_class(d)
                per_class[cls][0] += 1
                want_key = d["rename"] or d["name"]
                hit = next(
                    (i for i, g in enumerate(got) if not used[i] and g["key"] == want_key and g["kind"] == d["kind"] and not d["target"]),
                    None,
                )
                if hit is None:
                    ok = False
                    continue
                used[hit] = True
                identified += 1
                g = got[hit]
                req_ok = norm(g["req"]) == d["req"] or (g["req"] in (None, "") and d["req"] == "*")
                if req_ok and g["real"] == d["name"] and g["optional"] == d["optional"] and g["default"] == d["uses_default_features"]:
                    full += 1
                    per_class[cls][1] += 1
                else:
                    ok = False
            leftover = used.count(False)
            extra += leftover
            manifests_ok += ok and not leftover
    print(f"cargo entries: {total}; identified by key+kind: {identified} ({100 * identified / total:.1f}%)")
    print(f"name+req+kind+optional+default-features all correct: {full} ({100 * full / total:.1f}%)")
    print(f"entries the replica emitted that cargo does not report: {extra}")
    print(f"manifests with an exactly right dependency set: {manifests_ok}/{manifests}")
    for cls, (n, ok_n) in sorted(per_class.items()):
        print(f"  {cls}: {ok_n}/{n} = {100 * ok_n / n:.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
