import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from toy.c import combo  # noqa: E402


def test_combo():
    assert combo(3) == 7
