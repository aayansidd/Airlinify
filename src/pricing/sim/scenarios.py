"""Names for the reproducible, exploratory booking scenarios."""

from typing import Literal

SimulationScenario = Literal["baseline", "high_variation", "stress_test"]
DEFAULT_SCENARIO: SimulationScenario = "baseline"
SCENARIO_LABELS: dict[SimulationScenario, str] = {
    "baseline": "Baseline (default spread)",
    "high_variation": "High variation",
    "stress_test": "Stress test",
}
