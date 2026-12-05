"""Command line entry point: ``cargo-manifest <path/to/Cargo.toml>``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from .errors import ManifestError
from .manifest import read_manifest


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cargo-manifest",
        description="Print a package as JSON shaped like packages[0] of `cargo metadata --no-deps`.",
        epilog="Exit codes: 0 success, 2 the manifest could not be read or the arguments were invalid.",
    )
    parser.add_argument("manifest", help="path to a Cargo.toml, or a directory that contains one")
    parser.add_argument("--compact", action="store_true", help="print one line of JSON instead of indented JSON")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code in (0, None) else 2
    try:
        package = read_manifest(args.manifest)
    except ManifestError as exc:
        print(f"cargo-manifest: error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(package.to_dict(), indent=None if args.compact else 2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
