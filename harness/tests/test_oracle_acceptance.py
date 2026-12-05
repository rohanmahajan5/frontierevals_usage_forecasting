"""Spec build-order steps 1-2 on the real shape-twin tasks: oracle model -> harness -> test.sh -> scorecard.

Skips if the datasets are not present (set QD_DATASETS_DIR to point elsewhere)."""
import os
import sys
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HARNESS / "scripts"))

import oracle_acceptance  # noqa: E402

DATASETS = Path(os.environ.get("QD_DATASETS_DIR", HARNESS.parent / "datasets"))


@pytest.mark.parametrize("variant", ["wide", "chain", "diamond"])
def test_oracle_delivers(variant, tmp_path):
    task = DATASETS / "shape_twins" / variant
    if not (task / "tests" / "test.sh").exists():
        pytest.skip(f"{task} not present")
    card = oracle_acceptance.run(task, tmp_path)
    assert oracle_acceptance.failures(card) == [], oracle_acceptance.summarize(card)
    assert card["reward"] == 1
    assert card["parallelism_used"]["makespan_s"] <= card["parallelism_used"]["serial_s"] + 1e-6
