"""Exercise the prediction contract using a small synthetic training fixture."""

import asyncio

import httpx
import joblib
import pandas as pd

from src.api import create_app
from src.train import fit_fare_model


def test_fare_api(tmp_path):
    train = pd.DataFrame(
        [{
            "airline": "Airblue",
            "baggage_tier": "20kg",
            "day_of_week": 0,
            "hour_of_day": 19,
            "hours_to_departure": 600.0,
            "price_pkr": 30_000.0,
        }]
    )
    model = fit_fare_model(train)
    model.holdout_error_p90_pkr_ = 1_499.2
    model_path = tmp_path / "fare_model.joblib"
    joblib.dump(model, model_path)
    app = create_app(model_path)
    body = {
        "airline": "airblue",
        "departure_date": "2026-12-21",
        "departure_time": "19:30",
        "baggage_tier": "20kg",
        "snapshot": "2026-11-26T07:00:00Z",
    }

    async def exercise_api():
        transport = httpx.ASGITransport(app=app)
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            health = await client.get("/health")
            assert health.status_code == 200
            assert health.json() == {"status": "ok"}

            response = await client.post("/predict", json=body)
            assert response.status_code == 200
            assert response.json() == {
                "predicted_fare_pkr": 30_000,
                "lower_pkr": 28_500,
                "upper_pkr": 31_500,
                "snapshot_datetime": "2026-11-26T12:00:00+05:00",
            }

            simulated_demand = {"base_demand": 10, "elasticity": 0, "capacity": 12, "lead_time_decay": 0}
            response = await client.post("/recommend", json={**body, "simulated_demand": simulated_demand})
            assert response.status_code == 200
            result = response.json()
            assert result["simulated"] is True
            assert result["market_reference_pkr"] == 30_000
            assert result["recommended_price_pkr"] == 45_000
            assert result["simulated_expected_bookings"] == 10
            assert result["simulated_expected_revenue_pkr"] == 450_000
            invalid = await client.post("/recommend", json={**body, "simulated_demand": {"elasticity": -1}})
            assert invalid.status_code == 422

            for change, expected in (
                ({"airline": "Unknown carrier"}, "Unsupported airline"),
                ({"baggage_tier": "46kg"}, "Unsupported baggage tier"),
                ({"snapshot": "2026-12-22"}, "Snapshot must be at or before departure"),
                ({"departure_time": 1930}, "Use an ISO date or time string"),
            ):
                invalid = await client.post("/predict", json={**body, **change})
                assert invalid.status_code == 422
                assert expected in invalid.text

    asyncio.run(exercise_api())
