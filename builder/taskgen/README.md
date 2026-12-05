# taskgen: tasks from modules + a dependency graph

```
python3 builder/taskgen/generate.py    # tasks/*.toml -> datasets/<dataset>/<shape>/
bash builder/taskgen/check.sh          # oracle passes every hidden test, stub repo fails
```

A **module** is one file of the package the model implements (e.g. `tabkit/clean.py`).
A **task** is a config, `tasks/<shape>.toml`, that picks one module per unit and the units it depends on.

## Module layout: `modules/<package>/<module>/`

| File | Becomes |
|---|---|
| `module.toml` | `provides` (unit name and file `<package>/<provides>.py`), `imports` (units its code imports), `api` (public names for the instruction table) |
| `spec.md` | its section of `instruction.md` |
| `stub.py` | `environment/workdir/<package>/<provides>.py` (signatures + docstrings) |
| `oracle.py` | `solution/files/<package>/<provides>.py` |
| `tests.py` | `tests/hidden_tests/test_<provides>.py` |
| `smoke.py` | `environment/workdir/tests_visible/test_<provides>.py` |

Per package: `library.toml` (description, integration expectations), `_shared/` (fragments pulled in by a
line `@include <file>`, so variants of one module share their core), `_integration/<name>.py` (the
`test_integration.py` pipeline; `EXPECTED_*` constants are computed by running the oracle).

Dependencies are real: the generator parses each `oracle.py` and fails unless its relative imports
(`from .reader import Table`) equal `module.toml` `imports` and the config's `deps`.

## Add a module

1. Copy a module folder, e.g. `modules/tabkit/profile/`, and edit the six files.
2. Import upstream units relatively in `oracle.py` and list them in `module.toml` `imports`.
3. Use it from a task config, then run `generate.py` and `check.sh`.

## Add a shape

Write `tasks/<shape>.toml`; the file name is the shape:

```toml
dataset = "shape_twins"
package = "tabkit"
integration = "fork"          # modules/tabkit/_integration/fork.py

[graph]                       # unit = { module = <folder>, deps = [units it imports] }
reader = { module = "reader", deps = [] }
profile = { module = "profile", deps = ["reader"] }
```

Shapes today: `wide` (4 independent), `chain` (reader -> coerce -> clean -> report), `diamond`
(reader -> {coerce, clean} -> report), `fork` (reader -> coerce -> clean -> report -> digest, and
reader -> profile -> digest).
