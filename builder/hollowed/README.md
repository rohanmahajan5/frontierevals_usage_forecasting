# Hollowed real-library task builder (spec 8.2)

```bash
python3 builder/hollowed/build.py [TASK_ID ...]           # build datasets/hollowed/<task_id>/
python3 builder/hollowed/build.py --verify [TASK_ID ...]  # + fail-to-pass / pass-to-pass check
```

One `LIBRARIES` entry per library at the top of `build.py`. The starting repo
(`environment/workdir/`, baked in by `environment/Dockerfile`) keeps the upstream docs and
licence; the package code is deleted outright (no stubs, no `.git`). `instruction.md` gives
the public contract (signatures and docstrings of the public API) from `templates/instruction.md`.
Hidden tests are the library's own suite; `solution/` restores the original package.
`truth_dag.json` records the original file-level import graph (ast) for reference only.
`--verify` writes per-file counts to `tests/validation.json` and `test_counts` in truth_dag.json.

Needs `scorer/` (PR #2) in the checkout. Each task's evidence (version, licence, first
release, LOC, tests, import graph) is in its `tests/SOURCE.md`.
