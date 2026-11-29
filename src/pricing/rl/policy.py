"""Select deployable policies and check the provenance of tabular evaluations."""

import hashlib
import json
from functools import lru_cache
from io import BytesIO
from math import isfinite
from pathlib import Path

import numpy as np

from src.pricing.config import PricingConfig
from src.pricing.rl.qlearn import Q_SHAPE
from src.pricing.sim.evaluate import POLICIES, settings_hash
from src.pricing.sim.scenarios import DEFAULT_SCENARIO, SimulationScenario

STUDY_PATH = Path("models/v2/varied_seat_factor_policy.json")
Q_TABLE_PATH = Path("models/v2/q_table_varied_seat_factor.npy")
STUDY_VERSION = 3
SERVEABLE_RULES = (*POLICIES, "fixed_multiplier", "seat_factor")
COMPARISON_POLICIES = (*SERVEABLE_RULES, "random", "q_learning")
POLICY_LABELS = dict(zip(COMPARISON_POLICIES, (
    "Keep current", "Match lowest", "Index to median", "Time-based", "Fixed multiplier", "Seat factor", "Random control", "Q-learning",
), strict=True))


def study_settings_hash(config: PricingConfig) -> str:
    """Fingerprint both the market assumptions and the learning configuration."""
    payload = (STUDY_VERSION, settings_hash(config), config.rl.model_dump(), config.seat_factor.model_dump(mode="json"))
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def scenario_path(path: Path, scenario: SimulationScenario) -> Path:
    """Keep each scenario's results separate and retain the baseline path for default reads."""
    return path if scenario == DEFAULT_SCENARIO else path.with_stem(f"{path.stem}_{scenario}")


def qualifies(variants: list[dict]) -> bool:
    """Require a strict mean revenue advantage over every comparator in each condition."""
    if len(variants) != 3:
        return False
    for variant in variants:
        means = {row["policy"]: row["mean_revenue"] for row in variant["policies"]}
        if (set(means) != set(COMPARISON_POLICIES) or not all(isfinite(value) for value in means.values())
                or means["q_learning"] <= max(means[policy] for policy in COMPARISON_POLICIES if policy != "q_learning")):
            return False
    return True


@lru_cache(maxsize=4)
def _read_study(path: Path, modified: int, size: int) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def active_study(path: Path, config: PricingConfig, model: dict, data_hash: str,
                 scenario: SimulationScenario = DEFAULT_SCENARIO) -> dict | None:
    """Use a study only with its original current fare model, archive and settings."""
    metadata = model["metadata"]
    try:
        stat = path.stat()
        study = _read_study(path, stat.st_mtime_ns, stat.st_size)
        if (
            study.get("study_version") == STUDY_VERSION and study.get("data_hash") == data_hash == metadata.get("data_hash")
            and study.get("model_version") == metadata["model_version"]
            and study.get("settings_hash") == study_settings_hash(config)
            and study.get("simulation_scenario", DEFAULT_SCENARIO) == scenario
            and study["best_serving_baseline"] in SERVEABLE_RULES and study["heldout_episodes"] >= 1000
            and isfinite(study["fixed_multiplier"]) and study["fixed_multiplier"] > 0
            and len(study["variants"]) == 3 and study["eligible"] is qualifies(study["variants"])
        ):
            return study
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    return None


@lru_cache(maxsize=4)
def _read_table(path: Path, modified: int, size: int, digest: str) -> np.ndarray | None:
    contents = path.read_bytes()
    if hashlib.sha256(contents).hexdigest() != digest:
        return None
    table = np.load(BytesIO(contents), allow_pickle=False)
    if isinstance(table, np.ndarray) and table.shape == Q_SHAPE and table.dtype.kind == "f" and np.isfinite(table).all():
        table.flags.writeable = False
        return table
    return None


def promoted_table(path: Path, study: dict | None) -> np.ndarray | None:
    """Load the exact learned table examined in a qualifying study, or use the rule."""
    if not study or not study["eligible"]:
        return None
    try:
        stat = path.stat()
        return _read_table(path, stat.st_mtime_ns, stat.st_size, study["q_table_sha256"])
    except (OSError, ValueError, EOFError, KeyError):
        return None
