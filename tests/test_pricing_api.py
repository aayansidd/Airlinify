"""Exercise the v2 public market, recommendation, and audit contract."""

import joblib
import pandas as pd
from fastapi.testclient import TestClient
from sklearn.dummy import DummyRegressor

from src.pricing.api.main import create_app
from src.pricing.config import load_config
from src.pricing.data.features import LONG_COLUMNS


def test_client_day_can_be_reviewed_and_audited(tmp_path):
    rows = []
    for airline, code, price, domestic in (
        ("PIA", "PK-301", 33_000, True),
        ("Airblue", "PA-207", 26_000, True),
        ("Qatar Airways", "QR-001", 150_000, False),
    ):
        rows.append([
            "2026-11-26T12:00:00", "ISB", "KHI", airline, code, f"2026-12-05_19:00:00_{code}",
            "2026-12-05T19:00:00", "nil", "Basic", price, 9.29, domestic,
        ])
    fares_path, model_path = tmp_path / "fares.csv", tmp_path / "model.joblib"
    pd.DataFrame(rows, columns=LONG_COLUMNS).to_csv(fares_path, index=False)
    estimator = DummyRegressor(strategy="constant", constant=40_000).fit([[0] * 6], [40_000])
    joblib.dump({"estimator": estimator, "metadata": {"model_version": "fixture"}}, model_path)
    audit_path = tmp_path / "audit.sqlite3"
    app = create_app(fares_path=fares_path, model_path=model_path, audit_path=audit_path)
    day = "?origin=ISB&destination=KHI&date=2026-12-05"
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok", "model_version": "fixture"}
        data_info = client.get("/data-info").json()
        assert data_info["model_stale"] and data_info["scrape_days"] == 1
        joblib.dump({"estimator": estimator, "metadata": {
            "model_version": "fixture-refreshed", "data_hash": data_info["data_hash"],
        }}, model_path)
        assert client.get("/data-info?reload=true").json()["model_stale"] is False
        assert client.get("/routes").json()["client_airline"] == "PIA"
        market = client.get("/market-prices" + day).json()
        assert {row["airline"] for row in market} == {"Airblue", "PIA", "Qatar Airways"}
        assert client.get("/market-prices" + day.replace("05", "06")).status_code == 404
        rivals = client.get("/competitors?origin=ISB&destination=KHI&airline=PIA&from=2026-12-05&to=2026-12-05")
        assert rivals.json()[0]["index_vs_median"] == 33_000 / 26_000
        body = {
            "origin": "ISB", "destination": "KHI", "airline": "PIA", "flight_code": "PK-301",
            "departure_dt": "2026-12-05T19:00:00", "fare_class": "nil",
        }
        response = client.post("/recommend", json=body)
        assert response.status_code == 200, response.text
        advice = response.json()
        assert advice["recommended_price"] == 28_000
        assert advice["guardrails"]["applied"]
        assert advice["competitor_snapshot"]["n_rivals"] == 1
        assert advice["expected_revenue"]["is_simulated"]
        assert advice["expected_revenue"]["current"] > 0
        assert advice["expected_revenue"]["recommended"] > 0
        assert client.post("/recommend", json={**body, "airline": "Airblue"}).status_code == 403
        assert client.post("/recommend", json={**body, "fare_class": "30kg"}).status_code == 404
        history = client.get("/price-history" + day + "&flight_id=2026-12-05_19:00:00_PK-301&fare_class=nil")
        assert history.json()["points"][0]["rival_low"] == 26_000
        entry = {"recommendation_id": advice["recommendation_id"], "analyst": "Fixture analyst", "decision": "edited"}
        assert client.post("/decisions", json={**entry, "final_price": 27_999}).status_code == 422
        assert client.post("/decisions", json={**entry, "final_price": 30_000}).status_code == 201
        old_entry = client.get("/decisions").json()[0]
        assert old_entry["advice"]["recommended_price"] == 28_000
        decline = {**entry, "decision": "rejected"}
        assert client.post("/decisions", json=decline).status_code == 422
        rejected = client.post("/decisions", json={**decline, "reason": "Market moved"}).json()
        assert rejected["supersedes_id"] == old_entry["id"]
        pending = client.post("/decisions", json={**entry, "decision": "pending"}).json()
        assert pending["supersedes_id"] == rejected["id"]
        assert client.post("/decisions/bulk", json={
            "recommendation_ids": [advice["recommendation_id"]], "analyst": "Fixture analyst", "confirmed": True,
        }).status_code == 422
        assert len(client.get("/decisions").json()) == 3
        assert client.get("/model-info").json()["simulator"]["is_simulated"]

    other_config = tmp_path / "airblue.yaml"
    other_config.write_text(load_config().model_copy(update={"client_airline": "Airblue"}).model_dump_json(), encoding="utf-8")
    other = create_app(config_path=other_config, fares_path=fares_path, model_path=model_path, audit_path=audit_path)
    with TestClient(other) as client:
        assert client.get("/decisions").json() == []
        assert client.post("/decisions", json={**entry, "final_price": 30_000}).status_code == 404
