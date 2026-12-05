"""Minimal smoke tests: the package imports and the README example works."""

import toon_format


def test_package_imports() -> None:
    assert toon_format.__toon_spec__ == "4.4"


def test_readme_example() -> None:
    users = [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Bob"}]
    assert toon_format.dumps({"users": users}) == "users[2]{id,name}:\n  1,Ada\n  2,Bob"
    assert toon_format.loads("tags[2]: a,b") == {"tags": ["a", "b"]}
