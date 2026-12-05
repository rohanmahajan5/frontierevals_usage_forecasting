"""What gets hollowed in toon-format v1.2.0, one unit per file."""

from __future__ import annotations

UPSTREAM_REPO = "https://github.com/toon-format/toon-python.git"
UPSTREAM_TAG = "v1.2.0"
SPEC_REPO = "https://github.com/toon-format/spec.git"
SPEC_TAG = "v4.4.0"

PACKAGE = "src/toon_format"

# unit id -> (file, qualified names whose bodies are replaced)
UNITS: dict[str, tuple[str, list[str]]] = {
    "text": (
        f"{PACKAGE}/_text.py",
        [
            "is_number_token",
            "_escape_char",
            "quote",
            "_needs_quotes",
            "encode_string",
            "encode_key",
            "format_decimal",
            "format_float",
        ],
    ),
    "encoder": (
        f"{PACKAGE}/_encoder.py",
        [
            "_is_primitive",
            "_shape",
            "_keyed_shape",
            "_leaves",
            "_Encoder.emit",
            "_Encoder.root",
            "_Encoder.primitive",
            "_Encoder.join",
            "_Encoder.field_list",
            "_Encoder.fields",
            "_Encoder.field",
            "_Encoder.array",
            "_Encoder.keyed",
            "_Encoder.item",
        ],
    ),
    "decoder": (
        f"{PACKAGE}/_decoder.py",
        [
            "_split_lines",
            "_quoted_end",
            "_find_unquoted",
            "_split",
            "_Parser.unescape",
            "_Parser.quoted",
            "_Parser.key",
            "_Parser.primitive",
            "_Parser.number",
            "_Parser.values",
        ],
    ),
    "pydantic": (
        f"{PACKAGE}/pydantic.py",
        [
            "ToonPydanticModel.schema_to_toon",
            "ToonPydanticModel.model_dump_toon",
            "ToonPydanticModel.model_validate_toon",
        ],
    ),
}

# Hidden test files per unit (library tests; test_text.py is adapted, see SOURCE.md).
UNIT_TESTS = {
    "text": ["test_text.py"],
    "encoder": ["test_encode.py"],
    "decoder": ["test_decode.py"],
    "pydantic": ["test_pydantic.py"],
}
INTEGRATION_TESTS = ["test_api.py", "test_spec_fixtures.py", "test_roundtrip.py"]
