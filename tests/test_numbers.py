"""docs/NUMBERS.md must match the current artifacts (skipped until the bootstrap has built them)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ["data/processed/fares_long.csv", "models/v2/fare_model.joblib", "models/v2/policy_uncertainty.json", "models/v2/demand_sensitivity.json"]


@pytest.mark.skipif(not all((ROOT / path).exists() for path in ARTIFACTS), reason="run scripts\\setup_and_run.bat first")
def test_numbers_md_is_up_to_date(monkeypatch):
    import re

    monkeypatch.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "scripts"))
    from make_numbers import OUTPUT, build

    existing = OUTPUT.read_text(encoding="utf-8").replace("\r\n", "\n")
    recorded = int(re.search(r"Tests passing: \*\*(\d+)\*\*", existing).group(1))
    assert build(recorded) == existing, "docs/NUMBERS.md is out of date: run python scripts/make_numbers.py"
