"""Train a log-fare model with out-of-flight, forward-date evaluation."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from matplotlib.figure import Figure
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from src.pricing.data.clean import LONG_PATH, data_summary, read_fares

MODEL_PATH = Path("models/v2/fare_model.joblib")
REPORT_PATH = Path("reports/fare_model.md")
PLOT_PATH = Path("reports/fare_importance.png")
DEPARTURE_HOLDOUT_DAYS = 8
SCRAPE_HOLDOUT_DAYS = 2
RANDOM_SEED = 42
TARGET = "price_pkr"
CATEGORICAL = ["airline", "fare_class", "departure_weekday", "departure_hour_band"]
NUMERIC = ["days_to_departure", "is_weekend"]
FEATURES = CATEGORICAL + NUMERIC
BASE_GROUP = ["airline", "fare_class"]


def forward_split(fares: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Separate flight IDs, departure dates, and recent scrape dates."""
    departure_dates = fares["departure_dt"].dt.normalize()
    scrape_dates = fares["scrape_ts"].dt.normalize()
    departures = sorted(departure_dates.unique())
    scrapes = sorted(scrape_dates.unique())
    if len(departures) <= DEPARTURE_HOLDOUT_DAYS:
        raise ValueError("At least nine distinct departure dates with domestic fares are needed")
    departure_cutoff = departures[-DEPARTURE_HOLDOUT_DAYS]
    recent_departures = departure_dates >= departure_cutoff
    scrape_cutoff = None
    if len(scrapes) > 1:
        scrape_cutoff = scrapes[-min(SCRAPE_HOLDOUT_DAYS, len(scrapes) - 1)]
        recent_scrapes = scrape_dates >= scrape_cutoff
        train = fares.loc[~recent_departures & ~recent_scrapes]
        test = fares.loc[recent_departures & recent_scrapes]
    else:
        train = fares.loc[~recent_departures]
        test = fares.loc[recent_departures]
    if train.empty or test.empty:
        raise ValueError("The chronological departure and scrape cutoffs leave an empty partition")
    if not set(train["flight_id"]).isdisjoint(test["flight_id"]):
        raise ValueError("Flight IDs overlap between training and holdout")
    return train, test, {
        "departure_cutoff": pd.Timestamp(departure_cutoff).date().isoformat(),
        "scrape_cutoff": pd.Timestamp(scrape_cutoff).date().isoformat() if scrape_cutoff is not None else None,
        "train_rows": len(train), "test_rows": len(test),
        "train_flights": int(train["flight_id"].nunique()), "test_flights": int(test["flight_id"].nunique()),
        "unused_rows": len(fares) - len(train) - len(test),
    }


def model_features(fares: pd.DataFrame) -> pd.DataFrame:
    """Derive the model's feature columns from route fare observations."""
    departure = pd.to_datetime(fares["departure_dt"])
    frame = fares[BASE_GROUP + ["days_to_departure"]].copy()
    frame["departure_weekday"] = departure.dt.day_of_week
    frame["departure_hour_band"] = pd.cut(
        departure.dt.hour, [0, 6, 12, 18, 24],
        labels=["night", "morning", "afternoon", "evening"], right=False,
    ).astype(str)
    frame["is_weekend"] = frame["departure_weekday"].ge(5).astype(int)
    return frame[FEATURES]


def _lookup_medians(train: pd.DataFrame, test: pd.DataFrame, columns: list[str]) -> pd.Series:
    medians = train.groupby(columns, observed=True)[TARGET].median()
    keys = pd.MultiIndex.from_frame(test[columns])
    return pd.Series(medians.reindex(keys).to_numpy(), index=test.index)


def baseline_predictions(train: pd.DataFrame, test: pd.DataFrame) -> dict[str, pd.Series]:
    """Predict training medians by carrier, baggage class, and optional lead-time band."""
    ordinary = _lookup_medians(train, test, BASE_GROUP)
    airline = test["airline"].map(train.groupby("airline")[TARGET].median())
    ordinary = ordinary.fillna(airline).fillna(train[TARGET].median())
    train = train.assign(lead_band=pd.cut(train["days_to_departure"], [0, 3, 7, 14, np.inf], right=False))
    test = test.assign(lead_band=pd.cut(test["days_to_departure"], [0, 3, 7, 14, np.inf], right=False))
    bucketed = _lookup_medians(train, test, BASE_GROUP + ["lead_band"]).fillna(ordinary)
    return {"Airline × baggage median": ordinary, "Airline × baggage × lead-time median": bucketed}


def _fit(train: pd.DataFrame) -> TransformedTargetRegressor:
    encoder = ColumnTransformer([
        ("categorical", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL),
        ("numerical", "passthrough", NUMERIC),
    ]).set_output(transform="pandas")
    model = LGBMRegressor(
        n_estimators=200, learning_rate=0.05, num_leaves=15, min_child_samples=40,
        reg_lambda=1.0, random_state=RANDOM_SEED, n_jobs=1, deterministic=True, force_col_wise=True, verbosity=-1,
    )
    pipeline = Pipeline([("features", encoder), ("lightgbm", model)])
    output = TransformedTargetRegressor(regressor=pipeline, func=np.log, inverse_func=np.exp)
    return output.fit(model_features(train), train[TARGET])


def _metrics(actual: pd.Series, predicted: pd.Series) -> dict:
    return {
        "rows": len(actual),
        "mae_pkr": float(mean_absolute_error(actual, predicted)),
        "rmse_pkr": float(root_mean_squared_error(actual, predicted)),
        "mape_pct": float(100 * mean_absolute_percentage_error(actual, predicted)),
        "r2": float(r2_score(actual, predicted)) if actual.nunique() > 1 else None,
    }


def _score(test: pd.DataFrame, predictions: dict[str, pd.Series]) -> list[dict]:
    groups = [("Overall", test), *test.groupby("airline")]
    return [
        {"airline": label, "model": model, **_metrics(rows[TARGET], predicted.loc[rows.index])}
        for label, rows in groups for model, predicted in predictions.items()
    ]


def _report(metadata: dict) -> str:
    split = metadata["split"]
    overall = [row for row in metadata["metrics"] if row["airline"] == "Overall"]
    winner = min(overall, key=lambda row: row["mae_pkr"])
    lines = [
        "# Fare model evaluation", "",
        f"Model version `{metadata['model_version']}` predicts the log of listed domestic fares and converts back to PKR.",
        f"Departure holdout starts {split['departure_cutoff']}. "
        f"Scrape holdout starts {split['scrape_cutoff'] or 'unavailable with one scrape date'}.",
        f"Training uses {split['train_rows']:,} fares from {split['train_flights']:,} flights. "
        f"The holdout uses {split['test_rows']:,} fares from {split['test_flights']:,} flights. "
        f"Separate departure and scrape windows leave {split['unused_rows']:,} observations outside both partitions.",
        "",
        f"Lowest overall holdout MAE was **{winner['model']}** at PKR {winner['mae_pkr']:,.2f}.",
        "",
        "| Airline | Model | Fares | MAE (PKR) | RMSE (PKR) | MAPE | R² |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in metadata["metrics"]:
        r2 = "n/a" if row["r2"] is None else f"{row['r2']:.3f}"
        lines.append(
            f"| {row['airline']} | {row['model']} | {row['rows']:,} | {row['mae_pkr']:,.2f} | "
            f"{row['rmse_pkr']:,.2f} | {row['mape_pct']:.2f}% | {r2} |"
        )
    lines += [
        "", "A single scrape day would confound lead time with departure date completely. "
        "The available scrape dates give a limited, observational lead-time signal. "
        "Airline and baggage allowance are intertwined. The model cannot see demand, remaining seats, "
        "or connecting itineraries. Domestic airline names are used as a proxy for direct service.",
        "", "[Feature importance on the holdout](fare_importance.png)", "",
    ]
    return "\n".join(lines)


def _importance(estimator, test: pd.DataFrame) -> Figure:
    scores = permutation_importance(
        estimator, model_features(test), test[TARGET], scoring="neg_mean_absolute_error",
        n_repeats=8, random_state=RANDOM_SEED,
    )
    importance = pd.Series(scores.importances_mean, index=FEATURES).sort_values()
    figure = Figure(figsize=(7.4, 4), layout="constrained")
    axis = figure.subplots()
    axis.barh(importance.index.str.replace("_", " "), importance, color="#236a8b")
    axis.axvline(0, color="#374151", linewidth=0.75)
    axis.set(xlabel="Increase in holdout MAE when shuffled (PKR)", title="LightGBM feature importance")
    return figure


def train_fare_model(data_path: Path = LONG_PATH) -> dict:
    """Train both baselines and LightGBM and persist the model and holdout report."""
    fares = read_fares(data_path)
    provenance = data_summary(fares, data_path)
    fares = fares.loc[fares["is_domestic_direct"] & fares[TARGET].gt(0) & fares["fare_class"].ne("unknown")]
    train, test, split = forward_split(fares)
    predictions = baseline_predictions(train, test)
    estimator = _fit(train)
    predictions["LightGBM"] = pd.Series(estimator.predict(model_features(test)), index=test.index)
    if split["scrape_cutoff"]:
        print("Multiple scrape days: the time signal is no longer single-day. Evaluation holds out later scrapes and departures.")
    else:
        print("Single eligible scrape day: days_to_departure is confounded with departure date.")
    metadata = {
        "model_version": f"fare-v2-{provenance['data_hash'][:12]}-{provenance['scrape_days']}d",
        "data_hash": provenance["data_hash"],
        "scrape_days": provenance["scrape_days"],
        "split": split,
        "metrics": _score(test, predictions),
        "features": FEATURES,
        "train_airlines": sorted(train["airline"].unique().tolist()),
    }
    figure = _importance(estimator, test)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=MODEL_PATH.parent) as stage:
        staged = Path(stage)
        joblib.dump({"estimator": estimator, "metadata": metadata}, staged / MODEL_PATH.name)
        (staged / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        (staged / REPORT_PATH.name).write_text(_report(metadata), encoding="utf-8")
        figure.savefig(staged / PLOT_PATH.name, dpi=150)
        for output in (MODEL_PATH.with_name("metadata.json"), REPORT_PATH, PLOT_PATH, MODEL_PATH):
            (staged / output.name).replace(output)
    return metadata


def predict_expected_fare(features: dict, model: dict | None = None) -> float:
    """Predict a positive PKR fare from airline, baggage, departure, and lead time."""
    model = joblib.load(MODEL_PATH) if model is None else model
    prediction = float(model["estimator"].predict(model_features(pd.DataFrame([features])))[0])
    if not np.isfinite(prediction) or prediction <= 0:
        raise ValueError("Fare model did not produce a positive fare")
    return prediction
