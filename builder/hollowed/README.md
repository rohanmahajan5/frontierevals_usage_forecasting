# Hollowed real-library task builder (spec 8.2)

```bash
python3 builder/hollowed/build.py <pypi-name>==<version> [--tests-from <git url | sdist url>]
python3 builder/hollowed/build.py        # rebuild every task in tasks.txt
```

One command per task; everything is derived from the release (see the docstring of `build.py`):
source (PyPI sdist + the repo at the release tag), public API (names the library's own tests
import, plus the package's exports), `instruction.md` (their signatures and docstrings, from
`templates/instruction.md`), the starting repo (the package deleted outright, no stubs, no
`.git`, no build or coding-agent files), hidden tests (the library's own suite), the oracle
`solution/`, `truth_dag.json` (ast import graph of the original package, reference only),
the image's pinned test dependencies, and fail-to-pass / pass-to-pass validation with the
oracle run offline (`tests/validation.json`, `tests/SOURCE.md`).

A library is rejected with the reason if it fails a check: licence, native extensions, heavy
dependencies, Python version, too little code to delete, tests needing network or over 60 s,
or too few fail-to-pass tests. Test files that collect nothing, return verdicts instead of
asserting, or fail on the original code are dropped and listed in `SOURCE.md`.

`overrides/<pypi-name>.json` (optional, small) may set `task_name`, `repo`, `ref`,
`extra_files` (docs from another repo) and `exclude_tests`. Needs `scorer/` and
`config/qd_config.json` (PR #2) and Python 3.12 (the image's) for validation.
