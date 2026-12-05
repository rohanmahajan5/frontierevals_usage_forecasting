# Job: finish the `toon_format` library

This repository is `toon_format`, a pure-Python implementation of TOON
(Token-Oriented Object Notation), a compact, line-oriented encoding of the JSON data
model. Its public interface mirrors the standard `json` module: `dumps`, `dump`,
`loads`, `load`, `ToonDecodeError`, with `encode`/`decode` as aliases, plus an optional
pydantic integration (`toon_format.pydantic.ToonPydanticModel`).

Parts of the implementation are missing: the functions and methods listed below keep
their signatures and docstrings, but their bodies are `raise NotImplementedError`.
Implement them so that the library fully conforms to the **TOON specification,
version 4.4**, which is included as `docs/SPEC.md`. The user-facing documentation in
`docs/` (in particular "Specification choices" in `docs/data-types.md`) and the
docstrings describe the behavior this package commits to where the specification
leaves a choice to implementations. Strict and non-strict decoding (`strict=False`,
§14.4) must both work, and the error behavior documented in the docstrings
(`TypeError`/`ValueError` from encoding, `ToonDecodeError` with `.line` and `.source`
from decoding) must hold.

Code outside the listed functions is complete and should not need changes; do not
change public signatures. The package has no runtime dependencies; keep it that way
(pydantic is only needed by `toon_format/pydantic.py`).

## What is missing

1. `src/toon_format/_text.py`: the lexical rules shared by both directions:
   number token recognition (§4), quoting and escaping of strings and keys (§7), and
   canonical number formatting (§2). Every function in this file.
2. `src/toon_format/_encoder.py`: form detection and rendering (§8–§11): the
   module-level helpers `_is_primitive`, `_shape`, `_keyed_shape`, `_leaves`, and the
   `_Encoder` methods other than `__init__`. Value normalization (`_Normalizer`) and
   `encode()` are complete.
3. `src/toon_format/_decoder.py`: the line and token layer: `_split_lines`
   (§5.1, §12, §14.4), `_quoted_end`, `_find_unquoted`, `_split` (§11.2), and the
   `_Parser` token methods `unescape`, `quoted`, `key`, `primitive`, `number`, `values`.
   The structural parser that calls them is complete.
4. `src/toon_format/pydantic.py`: the three methods of `ToonPydanticModel`
   (`schema_to_toon`, `model_dump_toon`, `model_validate_toon`).

## Working in the repo

- Python 3.10+. The package lives under `src/`; run code with `PYTHONPATH=src`.
- `pytest tests_visible` runs a minimal smoke test (also available through
  `run_visible_tests()`); it is not a complete check.
