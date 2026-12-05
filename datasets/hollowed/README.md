# Hollowed real-library tasks

Built by `builder/hollowed/build.py`; per-task details in `<task>/tests/SOURCE.md` and `<task>/tests/validation.json`.

Selection criteria: pure Python; MIT/Apache/BSD; first released recently (2025-2026, to limit
training contamination); about 1-5k LOC across at least 4 source files with real cross-file
imports; its own pytest suite running in under 60 s on CPU; no network or heavy dependencies.

| Task | Library | Licence | First release | LOC / files | Tests (oracle) | F2P / P2P | Import graph |
|---|---|---|---|---|---|---|---|
| `toon_format` | toon-format 1.2.0 | MIT | 2025-11-01 (0.1.0 on PyPI) | 1275 / 7 | 1320 in 6 files, 8 s | 1320 / 0 | __init__ -> _api, _errors; _api -> _decoder, _encoder, _errors, _text; _decoder -> _errors, _text; _encoder -> _text; pydantic -> _api |
| `facet_lang` | facet-lang 0.0.2 | MIT | 2025-09-13 (0.0.1 on PyPI) | 1595 / 16 | 11 in 5 files, 4 s | 11 / 0 | __init__ -> canon, errors; anchors -> errors; ast -> errors; canon -> anchors, ast, errors, expr, imports, interpolator, lenses, lexer, limits, parser, typing_vars; cli -> canon, errors; expr -> errors; imports -> ast, errors, lexer, limits, parser; interpolator -> errors; lenses -> errors; lexer -> errors, limits, tokens; parser -> ast, errors, tokens; tokens -> errors; typing_vars -> errors |
| `cargo_manifest` | cargo-manifest 0.1.0 | MIT | 2026-10-07 (GitHub repository created; not on PyPI) | 999 / 10 | 151 in 3 files, 3 s | 151 / 0 | __init__ -> errors, manifest; __main__ -> cli; _cfg -> errors; _registry -> errors; _semver -> errors; _workspace -> _globs, errors; cli -> errors, manifest; manifest -> _cfg, _registry, _semver, _workspace, errors |
