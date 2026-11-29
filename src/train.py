"""Train and evaluate models for listed domestic fares."""

import argparse
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import pandas as pd
from filelock import FileLock
from lightgbm import LGBMRegressor
from matplotlib.figure import Figure
from sklearn.compose import ColumnTransformer
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from src.features import CATEGORICAL_FEATURES, FARE_GROUP, FEATURES, NUMERIC_FEATURES

RANDOM_SEED = 42
TEST_DATE_FRACTION = 0.20
TARGET = "price_pkr"


def split_by_departure_date(fares: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hold out the latest 20% of distinct departure dates, rounded up."""
    departure_dates = fares["departure_datetime"].dt.normalize()
    if departure_dates.isna().any():
        raise ValueError("Every listed fare used for training or evaluation needs a departure timestamp")
    unique_dates = departure_dates.drop_duplicates().sort_values()
    if len(unique_dates) < 2:
        raise ValueError("At least two distinct domestic departure dates with listed fares are required")

    test_count = ceil(len(unique_dates) * TEST_DATE_FRACTION)
    test_start = unique_dates.iloc[-test_count]
    test_mask = departure_dates >= test_start
    return fares.loc[~test_mask], fares.loc[test_mask]


def predict_baseline(train: pd.DataFrame, test: pd.DataFrame) -> pd.Series:
    """Predict from training medians with airline and global fallbacks."""
    fare_medians = train.groupby(FARE_GROUP)[TARGET].median()
    airline_medians = train.groupby("airline")[TARGET].median()
    test_groups = pd.MultiIndex.from_frame(test[FARE_GROUP])
    by_fare = pd.Series(fare_medians.reindex(test_groups).to_numpy(), index=test.index)
    return by_fare.fillna(test["airline"].map(airline_medians)).fillna(train[TARGET].median())


def fit_fare_model(train: pd.DataFrame) -> Pipeline:
    """Fit the feature encoder and LightGBM regressor on training rows."""
    encoder = ColumnTransformer(
        [
            ("categorical", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_FEATURES),
            ("numeric", "passthrough", NUMERIC_FEATURES),
        ],
    ).set_output(transform="pandas")
    model = Pipeline(
        [
            ("features", encoder),
            (
                "regressor",
                LGBMRegressor(
                    n_estimators=200,
                    learning_rate=0.05,
                    num_leaves=15,
                    min_child_samples=40,
                    reg_lambda=1.0,
                    random_state=RANDOM_SEED,
                    n_jobs=1,
                    deterministic=True,
                    force_col_wise=True,
                    verbosity=-1,
                ),
            ),
        ],
    )
    model.fit(train[FEATURES], train[TARGET])
    fare_options = train.dropna(subset=FARE_GROUP).groupby("airline")["baggage_tier"].unique()
    model.baggage_tiers_by_airline_ = {airline: sorted(tiers) for airline, tiers in fare_options.items()}
    return model


def _print_split(label: str, rows: pd.DataFrame) -> None:
    departures = rows["departure_datetime"]
    print(
        f"{label}: {len(rows):,} fares, {rows['flight_id'].nunique():,} flights, "
        f"{departures.dt.normalize().nunique()} dates "
        f"({departures.min().date()} to {departures.max().date()})"
    )


def _print_scores(actual: pd.Series, predictions: dict[str, pd.Series]) -> None:
    print()
    print(f"{'Model':<20}{'MAE (PKR)':>15}{'RMSE (PKR)':>15}{'R^2':>10}")
    for label, predicted in predictions.items():
        mae = mean_absolute_error(actual, predicted)
        rmse = root_mean_squared_error(actual, predicted)
        r2 = f"{r2_score(actual, predicted, force_finite=False):.4f}" if actual.nunique() > 1 else "n/a"
        print(f"{label:<20}{mae:>15,.2f}{rmse:>15,.2f}{r2:>10}")


def _plot_importance(model: Pipeline, test: pd.DataFrame, path: Path) -> None:
    scores = permutation_importance(
        model,
        test[FEATURES],
        test[TARGET],
        scoring="neg_mean_absolute_error",
        n_repeats=10,
        random_state=RANDOM_SEED,
    )
    importance = pd.DataFrame(
        {"increase": scores.importances_mean, "spread": scores.importances_std},
        index=FEATURES,
    ).sort_values("increase")
    figure = Figure(figsize=(7.4, 4), layout="constrained")
    axis = figure.subplots()
    axis.barh(
        importance.index.str.replace("_", " "),
        importance["increase"],
        xerr=importance["spread"],
        color="#246c88",
        capsize=3,
    )
    axis.axvline(0, color="#374151", linewidth=0.8)
    axis.set(title="LightGBM feature importance on held-out flights", xlabel="Increase in MAE after shuffling (PKR)")
    axis.grid(axis="x", alpha=0.2)
    figure.savefig(path, dpi=160)


def _plot_predictions(actual: pd.Series, predictions: dict[str, pd.Series], path: Path) -> None:
    low = min(actual.min(), *(series.min() for series in predictions.values()))
    high = max(actual.max(), *(series.max() for series in predictions.values()))
    figure = Figure(figsize=(9, 4.6), layout="constrained")
    figure.suptitle("Predicted vs. actual listed fares on held-out flights")
    axes = figure.subplots(1, 2, sharex=True, sharey=True)
    for axis, (label, predicted) in zip(axes, predictions.items(), strict=True):
        axis.scatter(actual, predicted, s=12, alpha=0.35, color="#246c88", edgecolors="none")
        axis.plot([low, high], [low, high], "--", color="#374151", linewidth=1, label="Perfect prediction")
        axis.set(title=label, xlabel="Actual listed fare (PKR)", aspect="equal")
        axis.grid(alpha=0.2)
    axes[0].set_ylabel("Predicted fare (PKR)")
    axes[0].legend(loc="upper left", fontsize=8)
    figure.savefig(path, dpi=160)


def _save_artifacts(
    model: Pipeline, test: pd.DataFrame, predictions: dict[str, pd.Series], output_dir: Path
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with FileLock(str(output_dir / ".training.lock")), TemporaryDirectory(dir=output_dir) as temporary:
        staging = Path(temporary)
        _plot_importance(model, test, staging / "feature_importance.png")
        _plot_predictions(test[TARGET], predictions, staging / "predicted_vs_actual.png")
        joblib.dump(model, staging / "fare_model.joblib")
        for name in ("feature_importance.png", "predicted_vs_actual.png", "fare_model.joblib"):
            (staging / name).replace(output_dir / name)


def main() -> None:
    """Evaluate a median baseline and LightGBM, then save the fitted pipeline and charts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("data/processed/fares.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("models"))
    args = parser.parse_args()

    try:
        columns = [*FEATURES, TARGET, "market", "flight_id", "departure_datetime"]
        fares = pd.read_csv(args.input, usecols=columns)
        domestic = fares.loc[fares["market"].eq("domestic") & fares[TARGET].notna()].copy()
        domestic["departure_datetime"] = pd.to_datetime(domestic["departure_datetime"])
        train, test = split_by_departure_date(domestic)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    _print_split("Training", train)
    _print_split("Test", test)
    baseline = predict_baseline(train, test)
    model = fit_fare_model(train)
    predicted = pd.Series(model.predict(test[FEATURES]), index=test.index)
    model.holdout_error_p90_pkr_ = float((test[TARGET] - predicted).abs().quantile(0.90))
    predictions = {"Median baseline": baseline, "LightGBM": predicted}
    _print_scores(test[TARGET], predictions)
    _save_artifacts(model, test, predictions, args.output_dir)
    print(f"\nSaved fare_model.joblib, feature_importance.png, and predicted_vs_actual.png in {args.output_dir}")


if __name__ == "__main__":
    main()
