"""Join real client load to fare snapshots without look-ahead or fabricated data."""

from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from src.pricing.audit.loads import as_observation, saved_loads
from src.pricing.config import PricingConfig
from src.pricing.data.loads import REAL_SOURCES, load_rows
from src.pricing.recommend.seat_factor import complete_load, demand_profile

REAL_FEATURE = "real_seat_factor"
MATCHED_LOAD = "matched_load_asof_ts"
FLIGHT_KEY = ["origin", "destination", "flight_id"]


def attach_real_loads(fares: pd.DataFrame, config: PricingConfig, audit_path: Path | None) -> pd.DataFrame:
    """Match each fare only to a DCS or manual reading observed by that scrape.

    With audit_path None, only readings in the committed raw data are used, so the result
    does not depend on analyst entries in a local audit database.
    """
    result = fares.copy()
    result[REAL_FEATURE] = np.nan
    result[MATCHED_LOAD] = pd.NaT
    sim = demand_profile(config)
    own = result.loc[result["airline"].eq(config.client_airline)]
    manual = defaultdict(list)
    for entry in saved_loads(audit_path) if audit_path is not None else []:
        origin, destination = entry["route"].split("-")
        manual[origin, destination, entry["flight_id"]].append(as_observation(entry))
    if not manual and not own["load_source"].isin(REAL_SOURCES).any():
        return result
    for key, group in own.groupby(FLIGHT_KEY):
        origin, destination, flight_id = key
        route = f"{origin}-{destination}"
        capacity = sim.seats(config.client_airline, flight_id, route)
        capacity_known = sim.capacity_override(config.client_airline, flight_id, route) is not None
        readings = [complete_load(x, capacity) for x in [*load_rows(group), *reversed(manual[key])]
                    if x.load_source in REAL_SOURCES and (x.seat_factor is not None or x.capacity is not None or capacity_known)]
        valid = sorted((x for x in readings if x.seat_factor is not None), key=lambda x: (x.load_asof_ts, x.load_source == "manual"))
        if valid:
            timestamps = np.array([x.load_asof_ts for x in valid], dtype="datetime64[ns]")
            indexes = np.searchsorted(timestamps, group["scrape_ts"].to_numpy(), side="right") - 1
            matched = indexes >= 0
            target = group.index[matched]
            result.loc[target, REAL_FEATURE] = [valid[i].seat_factor for i in indexes[matched]]
            result.loc[target, MATCHED_LOAD] = timestamps[indexes[matched]]
    return result


def load_feature_gate(train: pd.DataFrame, config: PricingConfig) -> tuple[bool, int, str]:
    """Count distinct real observations usable in training, independent of repeated bags and forward fill."""
    count = len(train.loc[train[REAL_FEATURE].notna(), [*FLIGHT_KEY, MATCHED_LOAD]].drop_duplicates())
    if not config.use_load_in_fare_model:
        return False, count, "use_load_in_fare_model is false"
    if count < config.min_real_load_snapshots:
        return False, count, f"only {count} distinct real training snapshots; {config.min_real_load_snapshots} required"
    return True, count, "enabled using timestamp-matched DCS and manual loads"
