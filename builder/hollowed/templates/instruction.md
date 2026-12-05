# Job: implement `{{package}}`

This repository is `{{name}}` {{version}}: {{summary}}. Its code has been
removed; the documentation and other files remain. Implement the package `{{package}}/`
at the repository root so that it behaves as the documentation describes.

## Public contract

The package must provide this public API. Everything else, including internal modules,
helpers and data structures, is up to you.

```python
{{contract}}
```

## Working in the repo

- Python 3.12. {{runtime_note}}
- `pytest tests_visible` runs a minimal smoke test (also available through
  `run_visible_tests()`). It does not check everything.
