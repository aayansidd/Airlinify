"""Train the v2 fare model and print its overall chronological holdout scores."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.models.fare_model import REPORT_PATH, train_fare_model


if __name__ == "__main__":
    result = train_fare_model()
    print(f"Trained {result['model_version']}. Report at {REPORT_PATH}.")
    for row in result["metrics"]:
        if row["airline"] == "Overall":
            print(f"{row['model']} | MAE PKR {row['mae_pkr']:,.2f} | RMSE PKR {row['rmse_pkr']:,.2f}")
