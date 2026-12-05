# Hollowed real-repo task builder (spec 8.2)

Builds `datasets/hollowed/toon_format` from toon-format v1.2.0 (MIT) and TOON spec v4.4.0.

```bash
python3 builder/hollowed/build_task.py      # clones upstream into builder/hollowed/.cache
builder/hollowed/verify.sh                   # needs pytest, hypothesis, pydantic, attrs
```

- `units.py`: units, hollowed functions, test mapping.
- `hollow.py`: Commit0-style hollowing (bodies -> `raise NotImplementedError`, keep
  signatures/docstrings; private constants used only by hollowed bodies are dropped).
- `derive_dag.py`: `ast` reference graph -> `truth_dag.json` `depends_on`.
- `extra_tests/test_text.py`: upstream cases retargeted at `_text.py` (see the task's `tests/SOURCE.md`).
- `verify.sh`: hollowed repo fails every hidden file, oracle gets reward 1, and each unit's
  tests fail when only that unit is hollowed.
