# Source

| Field | Value |
|---|---|
| Library | `toon-format` (import name `toon_format`), official Python implementation of TOON |
| Version | 1.2.0 (git tag `v1.2.0`, commit `536a508d486847cb01ec1869cf21d1f7556b0db0`) |
| License | MIT (`workdir/LICENSE`) |
| First release on PyPI | 2025-11-01 (`toon-format` 0.1.0, upload 2025-11-01T20:59:58Z); this version, 1.2.0, released 2026-10-18 (TOON spec 4.4) |
| Source | https://github.com/toon-format/toon-python/tree/v1.2.0 |
| PyPI | https://pypi.org/project/toon-format/ |
| Specification | TOON 4.4, https://github.com/toon-format/spec/tree/v4.4.0 (commit `d09c3d33e37389345a74bd96981eb96dd9be6c5e`), MIT; shipped as `workdir/docs/SPEC.md` + `workdir/docs/SPEC-LICENSE` |

Pure Python, no runtime dependencies; `pydantic` is an optional extra (installed in the image).
Upstream suite: 1320 tests in about 7 s.

Built by `builder/hollowed/build_task.py`; verified by `builder/hollowed/verify.sh`.

## Hidden tests

All upstream test files are hidden tests, unchanged, plus their support files
(`conftest.py`, `strategies.py`, `fixtures/` = the official TOON 4.4 conformance fixtures).

- `test_text.py` is **adapted**, not upstream: upstream has no test file for `_text.py`, so
  the parametrized cases of upstream `test_encode.py` (`test_numbers_and_literals`,
  `test_floats_round_trip`, `test_string_quoting`, `test_delimiter_aware_quoting`,
  `test_key_quoting`) and `test_decode.py` (`test_number_types`) are retargeted from
  `dumps`/`loads` to the `_text` functions that produce those tokens, plus the
  `1_000`/`inf` number-grammar cases from upstream AGENTS.md. Every case passes on the
  original code.
- Workdir keeps no upstream tests; `workdir/tests_visible/` has two smoke tests.

## Removed from the upstream repo in `workdir/`

`tests/`, `scripts/`, `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `mkdocs.yml`, `uv.lock`,
CI/editor config. Kept: `src/`, `docs/`, `README.md`, `LICENSE`, `CHANGELOG.md`, `pyproject.toml`.
