"""Every load reading is labelled by its true source, in the API view and the terminal demo."""

import sys
from datetime import datetime
from pathlib import Path

import pytest

from src.pricing.config import load_config
from src.pricing.data.loads import LoadObservation, SOURCE_LABELS
from src.pricing.recommend.seat_factor import seat_factor_view

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from demo_terminal import seat_line  # noqa: E402


@pytest.mark.parametrize("source, label", [("dcs", "DCS"), ("manual", "Manual"), ("scraper", "Scraper hint"), ("simulated", "Simulated")])
def test_reading_label_follows_its_source(source, label):
    reading = LoadObservation(60, 150, 0.4, source, datetime(2026, 12, 20, 10), simulation_scenario="baseline" if source == "simulated" else None)
    view = seat_factor_view(reading, 150, 10.0, load_config(), capacity_source="reported")
    assert (view["source"], view["source_label"], view["is_simulated"]) == (source, label, source == "simulated")
    assert seat_line(view).endswith(f"({label})")
    assert ("Simulated" in seat_line(view)) is (source == "simulated")


def test_every_source_has_a_label():
    assert set(SOURCE_LABELS) == {"dcs", "manual", "scraper", "simulated"}
