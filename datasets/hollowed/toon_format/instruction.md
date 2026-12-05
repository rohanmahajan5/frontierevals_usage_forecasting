# Job: implement `toon_format`

This repository is `toon-format`, a pure-Python implementation of TOON (Token-Oriented Object Notation, specification version 4.4, included as `docs/SPEC.md`), a compact line-oriented encoding of the JSON data model. Its code has been removed; the documentation and
other files remain. Implement the package `toon_format/` at the repository
root so that it behaves as the documentation describes.

## Public contract

The package must provide this public API. Everything else, including internal modules,
helpers and data structures, is up to you.

```python
# toon_format

class Delimiter(str, Enum):
    """The delimiters TOON supports (§11). Members compare equal to their character."""
    COMMA = ','
    TAB = '\t'
    PIPE = '|'

    def __str__(self) -> str:
        ...

decode = loads

def dump(obj: Any, fp: IO[str], *, indent_size: int=2, delimiter: str=',', default: Callable[[Any], Any] | None=None, sort_keys: bool=False) -> None:
    """Serialize ``obj`` as a TOON document to the text file ``fp``.

    Accepts the same options as :func:`dumps`.
    """
    ...

def dumps(obj: Any, *, indent_size: int=2, delimiter: str=',', default: Callable[[Any], Any] | None=None, sort_keys: bool=False) -> str:
    """Serialize ``obj`` to a TOON document.

    Args:
        obj: The value to encode. ``dict``, ``list``, ``tuple``, ``str``,
            ``int``, ``float``, ``bool``, and ``None`` map directly onto the
            JSON data model; see the documentation for other supported types.
        indent_size: Spaces per indentation level.
        delimiter: Document delimiter: ``","``, ``"\\t"``, or ``"|"``
            (or a :class:`Delimiter` member).
        default: Called with any value that has no TOON representation; it
            should return an encodable replacement or raise :class:`TypeError`.
        sort_keys: Sort the keys of every object.

    Returns:
        The TOON document, without a trailing newline.

    Raises:
        TypeError: A value, or a mapping key, cannot be encoded.
        ValueError: An option is invalid, the object contains a reference
            cycle, a string contains an unpaired surrogate, or the object is
            nested too deeply.
    """
    ...

encode = dumps

def load(fp: IO[str] | IO[bytes], *, strict: bool=True, indent_size: int=2, parse_float: Callable[[str], Any] | None=None, parse_int: Callable[[str], Any] | None=None, object_hook: Callable[[dict[str, Any]], Any] | None=None, object_pairs_hook: Callable[[list[tuple[str, Any]]], Any] | None=None) -> Any:
    """Deserialize a TOON document read from the file object ``fp``.

    Accepts the same options as :func:`loads`; ``fp`` may be opened in text
    or binary mode.
    """
    ...

def loads(s: str | bytes | bytearray, *, strict: bool=True, indent_size: int=2, parse_float: Callable[[str], Any] | None=None, parse_int: Callable[[str], Any] | None=None, object_hook: Callable[[dict[str, Any]], Any] | None=None, object_pairs_hook: Callable[[list[tuple[str, Any]]], Any] | None=None) -> Any:
    """Deserialize a TOON document to a Python object.

    Args:
        s: The document. Bytes are decoded as UTF-8; ill-formed UTF-8 is an error.
        strict: Enforce every check of §14. With ``strict=False``, declared
            lengths are advisory, and duplicate keys (last one wins), tab or
            uneven indentation, blank lines inside arrays and keyed objects,
            and a block that starts too deep are tolerated (§14.4); every
            other check applies.
        indent_size: Spaces per indentation level.
        parse_float: Called with the text of every number that has a fraction
            or an exponent, as in :func:`json.loads`. Use
            :class:`decimal.Decimal` for lossless decoding.
        parse_int: Called with the text of every integer.
        object_hook: Called with every decoded object; its return value is
            used instead of the ``dict``.
        object_pairs_hook: Called with every decoded object as a list of
            ``(key, value)`` pairs; takes priority over ``object_hook``.

    Returns:
        The decoded value.

    Raises:
        ToonDecodeError: The document is not valid TOON.
        ValueError: An option is invalid.
    """
    ...

class ToonDecodeError(ValueError):
    """Raised when a TOON document cannot be decoded.

    Subclasses :class:`ValueError`, like :class:`json.JSONDecodeError`, so
    existing ``except ValueError`` handlers keep working.

    Attributes:
        msg: The unformatted error message.
        line: 1-based line number of the offending line, or ``None`` when the
            error is not tied to a line (for example, invalid UTF-8 input).
        source: The offending line as it appears in the document, or ``None``.
    """
    msg: str
    line: int | None
    source: str | None

    def __init__(self, msg: str, line: int | None=None, source: str | None=None) -> None:
        ...

__toon_spec__ = '4.4'

__version__: str  # the installed distribution's version

__all__ = ['Delimiter', 'ToonDecodeError', '__toon_spec__', '__version__', 'decode', 'dump', 'dumps', 'encode', 'load', 'loads']



# toon_format.pydantic

class ToonPydanticModel(BaseModel):
    """A :class:`pydantic.BaseModel` that reads and writes TOON."""

    @classmethod
    def schema_to_toon(cls, *, indent_size: int=2, delimiter: str=',') -> str:
        """Return the model's JSON schema encoded as TOON, for use in prompts."""
        ...

    def model_dump_toon(self, *, indent_size: int=2, delimiter: str=',', **kwargs: Any) -> str:
        """Serialize the model to TOON, like ``BaseModel.model_dump_json``.

        Extra keyword arguments go to :meth:`pydantic.BaseModel.model_dump`
        (for example ``exclude_none=True``).
        """
        ...

    @classmethod
    def model_validate_toon(cls, text: str | bytes, *, strict: bool | None=None, **kwargs: Any) -> Self:
        """Decode and validate TOON, like ``BaseModel.model_validate_json``.

        Args:
            text: The TOON document.
            strict: Passed to both :func:`toon_format.loads` and
                :meth:`pydantic.BaseModel.model_validate`. ``None`` decodes
                in strict mode and leaves validation to the model's
                configuration.
            **kwargs: Passed to :meth:`pydantic.BaseModel.model_validate`.

        Raises:
            toon_format.ToonDecodeError: The text is not valid TOON.
            pydantic.ValidationError: The data does not match the model.
        """
        ...
```

## Working in the repo

- Python 3.12. No runtime dependencies, except `pydantic` for `toon_format.pydantic`.
- `pytest tests_visible` runs a minimal smoke test (also available through
  `run_visible_tests()`). It does not check everything.
