# Job: implement `facet_lang`

This repository is `facet-lang`, the reference parser and canonizer for FACET (Feature-Aware Contracted Extension for Text), a markup language for AI instructions that canonizes to JSON. The language is specified in `docs/FACET_LANGUAGE_SPEC.md`. Its code has been removed; the documentation and
other files remain. Implement the package `facet_lang/` at the repository
root so that it behaves as the documentation describes.

## Public contract

The package must provide this public API. Everything else, including internal modules,
helpers and data structures, is up to you.

```python
# facet_lang

def canonize(text: str, *, host_vars: dict[str, Any] | None=None, resolve_mode: str='host', import_roots: list | None=None, strict_merge: bool=False, config: Any | None=None, current_file: str | None=None) -> dict:
    ...

class FacetError(Exception):

    def __init__(self, code: str, msg: str, pos: Pos | None=None, snippet: str | None=None):
        ...

__version__: str  # the installed distribution's version



# facet_lang.errors

class FacetError(Exception):

    def __init__(self, code: str, msg: str, pos: Pos | None=None, snippet: str | None=None):
        ...



# facet_lang.lenses

def choose(x: Any, *, seed: Any | None=None) -> Any:
    ...

def shuffle(x: Any, *, seed: Any | None=None) -> Any:
    ...
```

## Working in the repo

- Python 3.12. No runtime dependencies.
- `pytest tests_visible` runs a minimal smoke test (also available through
  `run_visible_tests()`). It does not check everything.
