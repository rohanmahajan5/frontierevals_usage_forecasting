# Hollowed real-library tasks

Each task is built by one command (see `builder/hollowed/README.md`):

```bash
python3 builder/hollowed/build.py toon-format==1.2.0
python3 builder/hollowed/build.py facet-lang==0.0.2
python3 builder/hollowed/build.py cargo-manifest==0.1.0 --tests-from https://github.com/typesafe-docs/cargo-manifest.git
python3 builder/hollowed/build.py goya-lang==0.1.0 --tests-from https://github.com/alizamani1616/goya.git
```

Per-task details: `<task>/tests/SOURCE.md` and `<task>/tests/validation.json`.

Selection criteria (checked by the builder, which rejects a library with the reason): pure Python
(no platform wheels or extension sources); MIT/Apache/BSD; at least 500 LOC in
4+ source files to delete; its own pytest suite, run offline in under
60 s, with at least 10 fail-to-pass tests; no heavy dependencies.
Preferred, not enforced: first released 2025-2026 (to limit training contamination) and 1-5k LOC.

| Task | Library | Licence | First release | LOC / files | Tests (oracle) | F2P / P2P | Import graph |
|---|---|---|---|---|---|---|---|
| `cargo_manifest` | cargo-manifest 0.1.0 | MIT | 2026-10-07 (repository created; not on PyPI) | 999 / 10 | 151 in 3 files, 2 s | 151 / 0 | __init__ -> errors, manifest; __main__ -> cli; _cfg -> errors; _registry -> errors; _semver -> errors; _workspace -> _globs, errors; cli -> errors, manifest; manifest -> _cfg, _registry, _semver, _workspace, errors |
| `facet_lang` | facet-lang 0.0.2 | MIT | 2025-09-13 (0.0.1 on PyPI) | 1595 / 16 | 11 in 5 files, 2 s | 11 / 0 | __init__ -> canon, errors; anchors -> errors; ast -> errors; canon -> anchors, ast, errors, expr, imports, interpolator, lenses, lexer, limits, parser, typing_vars; cli -> canon, errors; expr -> errors; imports -> ast, errors, lexer, limits, parser; interpolator -> errors; lenses -> errors; lexer -> errors, limits, tokens; parser -> ast, errors, tokens; tokens -> errors; typing_vars -> errors |
| `goya` | goya-lang 0.1.0 | MIT | 2026-10-09 (repository created; not on PyPI) | 2590 / 13 | 105 in 7 files, 3 s | 105 / 0 | __main__ -> cli; cli -> errors, ide, interpreter, lexer, parser, repl, studio; errors -> normalize; gui -> errors; ide -> errors, interpreter, lexer, parser; interpreter -> errors, gui, normalize, parser, stdlib; lexer -> errors, normalize; parser -> errors, normalize; repl -> errors, interpreter, lexer, normalize, parser, stdlib; stdlib -> errors, gui, normalize; studio -> errors, lexer, parser |
| `toon_format` | toon-format 1.2.0 | MIT | 2025-11-01 (0.1.0 on PyPI) | 1275 / 7 | 1320 in 6 files, 5 s | 1320 / 0 | __init__ -> _api, _errors; _api -> _decoder, _encoder, _errors, _text; _decoder -> _errors, _text; _encoder -> _text; pydantic -> _api |
