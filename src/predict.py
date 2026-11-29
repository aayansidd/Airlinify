"""Load the trained fare model and estimate listed domestic fares."""

from datetime import date, datetime, time
from math import ceil, isfinite
from pathlib import Path
from pickle import UnpicklingError
from typing import Literal
from zoneinfo import ZoneInfo

import joblib
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from sklearn.pipeline import Pipeline

from src.features import FEATURES, departure_features

PAKISTAN_TIME = ZoneInfo("Asia/Karachi")
MODEL_PATH = Path("models/fare_model.joblib")
ISO_PARSERS = {
    "departure_date": date.fromisoformat,
    "departure_time": time.fromisoformat,
    "snapshot": datetime.fromisoformat,
}


class PredictionRequest(BaseModel):
    """Parameters for estimating an ISB to KHI fare."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    airline: str = Field(min_length=1, examples=["Airblue"])
    baggage_tier: str = Field(pattern=r"^(0|[1-9]\d*)kg$", examples=["20kg"])
    departure_date: date
    departure_time: time = Field(description="Departure time in Pakistan local time", examples=["19:30"])
    snapshot: datetime | date | Literal["today"] | None = Field(
        default=None,
        description="ISO datetime, local calendar date starting at midnight, or 'today' for the current Pakistan time",
        examples=["2026-11-26T12:00:00"],
    )

    @field_validator("departure_date", "departure_time", "snapshot", mode="before")
    @classmethod
    def validate_iso_input(cls, value: object, info: ValidationInfo) -> object:
        """Interpret date and time strings without accepting numeric epoch values."""
        if value is None or isinstance(value, (date, time)):
            return value
        if isinstance(value, str):
            text = value.strip()
            if info.field_name == "snapshot" and text == "today":
                return text
            try:
                return ISO_PARSERS[info.field_name](text)
            except ValueError:
                pass
        raise ValueError("Use an ISO date or time string")

    @field_validator("departure_time")
    @classmethod
    def validate_departure_time(cls, value: time) -> time:
        """Require a local clock time with no UTC offset."""
        if value.tzinfo is not None:
            raise ValueError("Departure time must be Pakistan local time without a UTC offset")
        return value

    @property
    def departure_datetime(self) -> datetime:
        """Combine the departure date and clock time in Pakistan local time."""
        return datetime.combine(self.departure_date, self.departure_time, PAKISTAN_TIME)


class PredictionResponse(BaseModel):
    """Whole-rupee estimate and heuristic range based on held-out errors."""

    predicted_fare_pkr: int
    lower_pkr: int
    upper_pkr: int
    snapshot_datetime: datetime


class PredictionInputError(ValueError):
    """An unsupported fare option or invalid snapshot for the requested flight."""


def _snapshot_time(value: datetime | date | Literal["today"] | None) -> datetime:
    if value is None or value == "today":
        return datetime.now(PAKISTAN_TIME)
    if isinstance(value, datetime):
        return value.astimezone(PAKISTAN_TIME) if value.tzinfo else value.replace(tzinfo=PAKISTAN_TIME)
    return datetime.combine(value, time.min, PAKISTAN_TIME)


def load_fare_model(model_path: Path = MODEL_PATH) -> Pipeline:
    """Read and validate the locally trained model artifact."""
    try:
        model = joblib.load(model_path)
        if not isinstance(model, Pipeline) or not getattr(model, "baggage_tiers_by_airline_", None):
            raise ValueError("The trained model has no supported fare options")
        error_p90 = getattr(model, "holdout_error_p90_pkr_", None)
        if error_p90 is None or not isfinite(error_p90) or error_p90 < 0:
            raise ValueError("The trained model has no valid holdout error data")
    except (OSError, EOFError, UnpicklingError, ImportError, AttributeError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Could not load fare model from {model_path}: {error}") from error
    return model


def predict_fare(model: Pipeline, parameters: PredictionRequest) -> PredictionResponse:
    """Estimate a listed fare and its heuristic range for a validated request."""
    fare_options = model.baggage_tiers_by_airline_
    airline_names = {name.casefold(): name for name in fare_options}
    airline = airline_names.get(parameters.airline.casefold())
    if airline is None:
        supported = ", ".join(fare_options)
        raise PredictionInputError(f"Unsupported airline. Choose from {supported}.")
    if parameters.baggage_tier not in fare_options[airline]:
        supported = ", ".join(fare_options[airline])
        raise PredictionInputError(f"Unsupported baggage tier for {airline}. Choose from {supported}.")

    departure = parameters.departure_datetime
    snapshot = _snapshot_time(parameters.snapshot)
    if snapshot > departure:
        raise PredictionInputError("Snapshot must be at or before departure.")

    row = {
        "airline": airline,
        "baggage_tier": parameters.baggage_tier,
        **departure_features(departure, snapshot),
    }
    features = pd.DataFrame([row], columns=FEATURES)
    fare = max(0, round(float(model.predict(features)[0])))
    half_width = ceil(model.holdout_error_p90_pkr_)
    return PredictionResponse(
        predicted_fare_pkr=fare,
        lower_pkr=max(0, fare - half_width),
        upper_pkr=fare + half_width,
        snapshot_datetime=snapshot,
    )
