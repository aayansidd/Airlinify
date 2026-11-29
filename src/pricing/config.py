"""Load the local pricing configuration."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

CONFIG_PATH = Path("config/config.yaml")


class Guardrails(BaseModel):
    """Relative price bounds and an optional absolute client minimum."""

    floor_multiplier: float = Field(gt=0, le=1)
    ceiling_multiplier: float = Field(ge=1, allow_inf_nan=False)
    min_price_pkr: int | None = Field(default=None, gt=0)


class Rules(BaseModel):
    """Configurable pricing position and flag thresholds."""

    over_price_index: float = Field(gt=1, allow_inf_nan=False)
    under_price_index: float = Field(gt=0, lt=1)
    target_price_index: float = Field(gt=0, allow_inf_nan=False)
    near_departure_days: int = Field(gt=0)
    near_departure_uplift: float = Field(ge=0, allow_inf_nan=False)


class Workflow(BaseModel):
    """Guarded bulk review settings for the analyst."""

    bulk_change_threshold_pct: float = Field(default=3.0, ge=0, le=100)


class RLSettings(BaseModel):
    """Reproducible tabular training and independent policy evaluation settings."""

    training_episodes: int = Field(default=12_000, gt=0)
    tuning_episodes: int = Field(default=1_000, gt=0)
    heldout_episodes: int = Field(default=1_000, ge=1_000)
    learning_rate: float = Field(default=0.10, gt=0, le=1)
    discount: float = Field(default=0.99, ge=0, le=1)
    initial_exploration: float = Field(default=1.0, ge=0, le=1)
    final_exploration: float = Field(default=0.05, ge=0, le=1)


class PricingConfig(BaseModel):
    """Settings for a single local client deployment."""

    client_airline: str = Field(min_length=1)
    domestic_airlines: list[str] = Field(min_length=1)
    price_guardrails: Guardrails
    recommender: Rules
    simulator: dict
    workflow: Workflow = Field(default_factory=Workflow)
    rl: RLSettings = Field(default_factory=RLSettings)

    @model_validator(mode="after")
    def validate_airlines(self) -> "PricingConfig":
        """Require the client to belong to the configured domestic market."""
        if self.client_airline not in self.domestic_airlines:
            raise ValueError("Add the client airline to domestic_airlines")
        return self


def load_config(path: Path = CONFIG_PATH) -> PricingConfig:
    """Read the YAML configuration from disk."""
    return PricingConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
