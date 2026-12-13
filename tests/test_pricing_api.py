"""Exercise the v2 public market, recommendation, and audit contract."""

import hashlib
import json

import joblib
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from sklearn.dummy import DummyRegressor

from src.pricing.api.main import create_app
from src.pricing.config import load_config
from src.pricing.data.clean import data_summary, read_fares
from src.pricing.data.features import LONG_COLUMNS
from src.pricing.data.loads import LOAD_COLUMNS
from src.pricing.rl.policy import COMPARISON_POLICIES, STUDY_VERSION, study_settings_hash
from src.pricing.rl.qlearn import Q_SHAPE


def test_refresh_endpoint_imports_new_raw_files_and_updates_cached_views(tmp_path):
    raw = tmp_path / "raw"
    (raw / "scrapes").mkdir(parents=True)
    fares_path = tmp_path / "fares.csv"
    quality_path = tmp_path / "quality.md"
    model_path = tmp_path / "unused-model.joblib"
    common = {"origin": "ISB", "destination": "KHI", "airline": "PIA", "departure_dt": "2026-12-05T19:00:00", "baggage": "nil"}
    pd.DataFrame([{**common, "flight_code": "PK-301", "scrape_ts": "2026-11-26T12:00:00", "price": 30_000}]).to_csv(raw / "initial.csv", index=False)
    app = create_app(fares_path=fares_path, model_path=model_path, audit_path=tmp_path / "audit.sqlite3",
                     raw_dir=raw, quality_report_path=quality_path)
    market = "/market-prices?origin=ISB&destination=KHI&date=2026-12-05"

    with TestClient(app) as client:
        assert client.post("/refresh-data").json()["new_rows"] == 1
        assert client.get("/data-info").json()["rows"] == 1
        assert len(client.get(market).json()) == 1

        pd.DataFrame([{**common, "flight_code": "PK-309", "scrape_ts": "2026-11-27T12:00:00", "price": 33_000}]).to_csv(raw / "scrapes/followup.csv", index=False)
        refreshed = client.post("/refresh-data")
        assert refreshed.status_code == 200, refreshed.text
        assert refreshed.json()["new_rows"] == 1
        assert refreshed.json()["scrape_days"] == 2
        assert client.get("/data-info").json()["rows"] == 2
        assert {row["flight_code"] for row in client.get(market).json()} == {"PK-301", "PK-309"}

        archive = fares_path.read_bytes()
        assert client.post("/refresh-data").json()["new_rows"] == 0
        assert fares_path.read_bytes() == archive
        assert "scrapes/followup.csv" in quality_path.read_text(encoding="utf-8")
        assert not model_path.exists()


def test_reload_marks_raw_changes_then_trains_only_for_a_new_archive(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    (raw / "scrapes").mkdir(parents=True)
    archive = tmp_path / "fares.csv"
    model = tmp_path / "fare_model.joblib"
    training_runs = []
    training_fails = False

    def train(data_path, *, model_path, **kwargs):
        digest = data_summary(read_fares(data_path), data_path)["data_hash"]
        training_runs.append(digest)
        if training_fails:
            raise ValueError("Insufficient holdout observations")
        joblib.dump({"metadata": {"data_hash": digest, "model_version": digest[:12]}}, model_path)

    monkeypatch.setattr("src.pricing.api.main.train_fare_model", train)
    row = {
        "origin": "ISB", "destination": "KHI", "airline": "PIA", "flight_code": "PK-301", "departure_dt": "2026-12-05T19:00:00",
        "baggage": "nil", "price": 30_000, "scrape_ts": "2026-11-26T12:00:00",
    }
    pd.DataFrame([row]).to_csv(raw / "start.csv", index=False)
    app = create_app(fares_path=archive, model_path=model, audit_path=tmp_path / "audit.sqlite3", raw_dir=raw,
                     quality_report_path=tmp_path / "quality.md")
    with TestClient(app) as client:
        endpoint = "/refresh-data?retrain=true"
        assert client.post(endpoint).json()["model_retrained"]
        assert client.get("/data-info").json()["pending_raw_files"] == []
        assert len(training_runs) == 1

        (raw / "~$ignored.xlsx").touch()
        followup = pd.DataFrame([{**row, "scrape_ts": "2026-11-27T12:00:00"}])
        followup.to_csv(raw / "scrapes/followup.csv", index=False)
        assert client.get("/data-info").json()["pending_raw_files"] == ["scrapes/followup.csv"]
        refreshed = client.post(endpoint).json()
        assert refreshed["model_retrained"] and refreshed["new_rows"] == 1
        fresh = client.get("/data-info").json()
        assert fresh["pending_raw_files"] == [] and fresh["model_stale"] is False
        assert client.post(endpoint).json()["last_refreshed"] == fresh["last_refreshed"]
        assert len(training_runs) == 2

        followup.to_csv(raw / "scrapes/duplicate.csv", index=False)
        assert client.post(endpoint).json()["model_retrained"] is False
        assert client.get("/data-info").json()["pending_raw_files"] == []
        assert len(training_runs) == 2

        training_fails = True
        pd.DataFrame([{**row, "scrape_ts": "2026-11-28T12:00:00"}]).to_csv(raw / "scrapes/followup.csv", index=False)
        failed = client.post(endpoint).json()
        assert failed["new_rows"] == 1 and failed["training_error"] == "Insufficient holdout observations"
        assert client.get("/data-info").json()["model_stale"] is True
        assert client.get("/data-info").json()["pending_raw_files"] == []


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
    pd.DataFrame(rows, columns=[column for column in LONG_COLUMNS if column not in LOAD_COLUMNS]).to_csv(fares_path, index=False)
    estimator = DummyRegressor(strategy="constant", constant=40_000).fit([[0] * 6], [40_000])
    joblib.dump({"estimator": estimator, "metadata": {"model_version": "fixture"}}, model_path)
    audit_path = tmp_path / "audit.sqlite3"
    study_path, table_path = tmp_path / "study.json", tmp_path / "q_table.npy"
    app = create_app(fares_path=fares_path, model_path=model_path, audit_path=audit_path,
                     rl_study_path=study_path, q_table_path=table_path)
    day = "?origin=ISB&destination=KHI&date=2026-12-05"
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok", "model_version": "fixture"}
        data_info = client.get("/data-info").json()
        assert data_info["model_stale"] and data_info["scrape_days"] == 1
        assert data_info["policy_study_current"] is False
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
        assert advice["simulated_bookings"]["is_simulated"]
        assert 0 < advice["simulated_bookings"]["recommended"] <= advice["simulated_bookings"]["capacity"]
        assert advice["seat_factor"]["source"] == "simulated"
        assert advice["seat_factor"]["simulation_scenario"] == "baseline"
        assert advice["simulated_bookings"]["recommended_departure_seat_factor"] >= advice["seat_factor"]["value"]
        load_url = f"/load?flight_id={advice['flight_id']}&origin=ISB&destination=KHI"
        assert client.get(load_url).json()["history"][0]["value"] == advice["seat_factor"]["value"]
        stress = client.post("/recommend", json={**body, "simulation_scenario": "stress_test"}).json()
        assert stress["seat_factor"]["simulation_scenario_label"] == "Stress test"
        assert stress["simulated_bookings"]["simulation_scenario"] == "stress_test"
        assert client.get(load_url + "&simulation_scenario=stress_test").json()["current"]["value"] == stress["seat_factor"]["value"]
        assert client.get(load_url).json()["current"]["value"] == advice["seat_factor"]["value"]
        grid = client.get("/recommendation-behaviour").json()
        assert len(grid["cases"]) == 84
        assert all(grid["floor"] <= case["recommended_price"] <= grid["ceiling"] for case in grid["cases"])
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
        accepted = client.post("/decisions/bulk", json={
            "recommendation_ids": [advice["recommendation_id"]], "analyst": "Fixture analyst", "confirmed": True,
            "scope": "all_pending",
        })
        assert accepted.status_code == 201 and accepted.json()[0]["final_price"] == advice["recommended_price"]
        assert len(client.get("/decisions").json()) == 4
        assert client.get("/model-info").json()["simulator"]["is_simulated"]

        table = np.zeros(Q_SHAPE)
        table[..., -1] = 1.0
        np.save(table_path, table)
        study = {
            "study_version": STUDY_VERSION, "data_hash": data_info["data_hash"], "model_version": "fixture-refreshed",
            "settings_hash": study_settings_hash(load_config()), "heldout_episodes": 1000, "eligible": True,
            "best_serving_baseline": "fixed_multiplier", "fixed_multiplier": 1.05,
            "q_table_sha256": hashlib.sha256(table_path.read_bytes()).hexdigest(),
            "variants": [{"policies": [{"policy": policy, "mean_revenue": 11 if policy == "q_learning" else 10}
                                       for policy in COMPARISON_POLICIES]} for _ in range(3)],
        }
        study_path.write_text(json.dumps(study), encoding="utf-8")
        served = client.post("/recommend", json=body).json()
        assert (served["policy_used"], served["recommended_price"]) == ("rl:q_learning", 36_300)
        assert served["baseline_recommendation"] == {"policy": "fixed_multiplier", "price": 34_650}
        assert client.get("/model-info").json()["rl"]["status"] == "served"
        table_path.write_bytes(b"invalid table")
        assert client.get("/model-info").json()["rl"]["status"] == "table_unavailable"
        assert client.post("/recommend", json=body).json()["policy_used"] == "baseline:fixed_multiplier"
        study["eligible"] = False
        study["variants"][1]["policies"][-1]["mean_revenue"] = 10  # A sensitivity tie fails the strict gate.
        study_path.write_text(json.dumps(study), encoding="utf-8")
        assert client.get("/model-info").json()["rl"]["status"] == "baseline_retained"
        assert client.post("/recommend", json=body).json()["recommended_price"] == 34_650
        study["data_hash"] = "stale"
        study_path.write_text(json.dumps(study), encoding="utf-8")
        assert client.get("/model-info").json()["rl"]["status"] == "needs_evaluation"
        assert client.post("/recommend", json=body).json()["policy_used"] == "baseline:market_index"

        entry_load = {"flight_id": advice["flight_id"], "analyst": "Fixture analyst", "source": "manual"}
        assert client.post("/load", json=entry_load).status_code == 422
        entry_load.pop("source")
        assert client.post("/load", json={**entry_load, "seats_sold": 121, "capacity": 120}).status_code == 422
        assert client.post("/load", json={**entry_load, "seats_sold": 72, "capacity": 120, "as_of_ts": "2026-11-28T13:30:00"}).status_code == 201
        actual = client.post("/recommend", json=body).json()["seat_factor"]
        assert (actual["source"], actual["value"], actual["seats_remaining"], actual["is_simulated"]) == ("manual", .6, 48, False)
        assert client.post("/recommend", json={**body, "simulation_scenario": "stress_test"}).json()["seat_factor"] == actual
        assert {row["source"] for row in client.get(load_url).json()["history"]} == {"manual", "simulated"}
        assert client.post("/recommend", json={**body, "seat_factor": .52}).json()["seat_factor"]["value"] == .52
        assert client.post("/recommend", json=body).json()["seat_factor"]["value"] == .6
        current_fares = pd.read_csv(fares_path).reindex(columns=LONG_COLUMNS)
        dcs = current_fares.iloc[0].copy()
        dcs[["load_source", "load_asof_ts", "seat_factor", "capacity", "seats_sold"]] = ["dcs", "2026-11-30T13:30:00", .75, 120, 90]
        pd.concat([current_fares, dcs.to_frame().T], ignore_index=True).to_csv(fares_path, index=False)
        imported = client.post("/recommend", json=body).json()["seat_factor"]
        assert (imported["source"], imported["value"], imported["seats_remaining"]) == ("dcs", .75, 30)
        assert len(client.get("/decisions").json()) == 4

    other_config = tmp_path / "airblue.yaml"
    other_config.write_text(load_config().model_copy(update={"client_airline": "Airblue"}).model_dump_json(), encoding="utf-8")
    other = create_app(config_path=other_config, fares_path=fares_path, model_path=model_path, audit_path=audit_path)
    with TestClient(other) as client:
        assert client.get("/decisions").json() == []
        assert client.post("/decisions", json={**entry, "final_price": 30_000}).status_code == 404
