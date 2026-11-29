"""Feature names and timestamp calculations shared by training and serving."""

from datetime import datetime

FARE_GROUP = ["airline", "baggage_tier"]
CATEGORICAL_FEATURES = [*FARE_GROUP, "day_of_week"]
NUMERIC_FEATURES = ["hour_of_day", "hours_to_departure"]
FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES


def departure_features(departure: datetime, snapshot: datetime) -> dict[str, int | float | bool]:
    """Derive local departure fields and elapsed time from two timestamps."""
    lead_time = departure - snapshot
    weekday = departure.weekday()
    return {
        "days_to_departure": lead_time.days,
        "hours_to_departure": lead_time.total_seconds() / 3600,
        "day_of_week": weekday,
        "hour_of_day": departure.hour,
        "is_weekend": weekday >= 5,
    }
