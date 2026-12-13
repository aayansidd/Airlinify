"""Serve the v2 analyst dashboard and public-fare advice on localhost."""

import json
import os
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Annotated

import joblib
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.predict import PAKISTAN_TIME
from src.pricing.api.schemas import BulkDecisionRequest, DecisionRequest, ManualLoadRequest, RecommendationRequest, RecommendationResponse
from src.pricing.audit.loads import as_observation, manual_load_version, save_load, saved_loads, scenario_opening
from src.pricing.audit.log import AUDIT_PATH, bulk_accept, initialize, list_decisions, record_decision, record_recommendation
from src.pricing.config import CONFIG_PATH, load_config
from src.pricing.data.clean import LONG_PATH, QUALITY_PATH, RAW_DIR, data_summary, read_fares, run_pipeline
from src.pricing.data.features import pakistan_datetime
from src.pricing.data.load import raw_file_inventory
from src.pricing.data.loads import LoadObservation, REAL_SOURCES, load_rows
from src.pricing.models.fare_model import MODEL_PATH, REPORT_PATH, train_fare_model
from src.pricing.recommend.behaviour import behaviour_grid
from src.pricing.recommend.service import (
    DEFAULT_POLICY, MARKET_FIELDS, NoMarketData, competitor_series, day_prices, latest_options, prepare_quote, recommend_flight, representative_fares,
)
from src.pricing.recommend.seat_factor import complete_load, demand_profile, seat_factor_view, select_real, simulated_opening
from src.pricing.rl.policy import Q_TABLE_PATH, STUDY_PATH, active_study, promoted_table, scenario_path
from src.pricing.sim.evaluate import POLICY_PATH, active_evaluation
from src.pricing.sim.opening_demand import opening_version
from src.pricing.sim.scenarios import DEFAULT_SCENARIO, SCENARIO_LABELS, SimulationScenario

Airport = Annotated[str, Query(pattern=r"^[A-Z]{3}$")]
DEFAULT_DASHBOARD = Path("dashboard/dist")


def _model(request: Request) -> dict:
    return request.app.state.read_model()


def create_app(
    config_path: Path = CONFIG_PATH,
    fares_path: Path = LONG_PATH,
    model_path: Path = MODEL_PATH,
    audit_path: Path = AUDIT_PATH,
    dashboard_path: Path = DEFAULT_DASHBOARD,
    rl_study_path: Path = STUDY_PATH,
    q_table_path: Path = Q_TABLE_PATH,
    raw_dir: Path = RAW_DIR,
    quality_report_path: Path = QUALITY_PATH,
) -> FastAPI:
    """Create a single-client app using local data, model, and audit paths."""
    settings = load_config(config_path)
    sim = demand_profile(settings)
    refresh_lock = Lock()

    @asynccontextmanager
    async def lifespan(api: FastAPI):
        initialize(audit_path)
        yield

    api = FastAPI(title="Airlinify Revenue Pricing API", version="2.0", lifespan=lifespan)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @lru_cache(maxsize=1)
    def cached_model(modified_ns: int, size: int):
        return joblib.load(model_path)

    def read_model():
        try:
            stat = model_path.stat()
            return cached_model(stat.st_mtime_ns, stat.st_size)
        except (OSError, ValueError, EOFError) as error:
            raise HTTPException(503, "Fare model unavailable. Run python scripts/refresh_data.py --retrain.") from error

    api.state.read_model = read_model

    @lru_cache(maxsize=1)
    def cached_fares(modified_ns: int):
        return read_fares(fares_path)

    def fares():
        try:
            return cached_fares(fares_path.stat().st_mtime_ns)
        except (OSError, ValueError) as error:
            raise HTTPException(503, "Fare data unavailable. Run python scripts/run_pipeline.py.") from error

    @lru_cache(maxsize=1)
    def cached_data_info(modified_ns: int):
        return data_summary(cached_fares(modified_ns), fares_path)

    def clear_fare_cache():
        cached_fares.cache_clear()
        cached_data_info.cache_clear()

    def refresh_marker() -> dict:
        try:
            return json.loads(fares_path.with_suffix(".refresh.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def pending_raw_files(marker: dict) -> list[str]:
        imported = marker.get("raw_inventory", {})
        return [name for name, version in raw_file_inventory(raw_dir).items() if imported.get(name) != version]

    def policies(model: dict, scenario: SimulationScenario):
        """Resolve the current experiment, fallback rule and verified learned table once per request."""
        try:
            data_hash = cached_data_info(fares_path.stat().st_mtime_ns)["data_hash"]
        except (OSError, ValueError):
            return None, None, DEFAULT_POLICY, None
        rules = active_evaluation(POLICY_PATH, settings, model, data_hash)
        study = active_study(scenario_path(rl_study_path, scenario), settings, model, data_hash, scenario)
        fallback = study["best_serving_baseline"] if study else rules["winner"] if rules else DEFAULT_POLICY
        return rules, study, fallback, promoted_table(scenario_path(q_table_path, scenario), study)

    @api.get("/data-info")
    def data_info(reload: bool = False, simulation_scenario: SimulationScenario = DEFAULT_SCENARIO):
        if reload:
            clear_fare_cache()
        try:
            stat = fares_path.stat()
            summary = cached_data_info(stat.st_mtime_ns)
            marker = refresh_marker()
            last_refreshed = datetime.fromtimestamp(stat.st_mtime, UTC).isoformat()
            if marker.get("data_hash") == summary["data_hash"]:
                last_refreshed = marker.get("last_refreshed", last_refreshed)
            pending = pending_raw_files(marker)
        except (OSError, KeyError, ValueError) as error:
            raise HTTPException(503, "Fare data unavailable. Run python scripts/refresh_data.py.") from error
        try:
            model = read_model()
            metadata = model["metadata"]
            _, study, fallback, table = policies(model, simulation_scenario)
            policy_current = study is not None
            policy_version = f"rl:{study['q_table_sha256']}" if table is not None else f"baseline:{fallback}"
            if fallback == "fixed_multiplier" and table is None:
                policy_version += f":{study['fixed_multiplier']}"
        except HTTPException:
            metadata = {}
            policy_version = None
            policy_current = None
        return {
            **summary, "last_refreshed": last_refreshed,
            "model_version": metadata.get("model_version"),
            "model_stale": metadata.get("data_hash") != summary["data_hash"],
            "pending_raw_files": pending,
            "policy_version": policy_version,
            "policy_study_current": policy_current,
            "load_version": manual_load_version(audit_path),
            "demo_mode": Path(audit_path).resolve() != Path(AUDIT_PATH).resolve(),
            "simulation_scenario": simulation_scenario,
        }

    @api.post("/refresh-data")
    def refresh_data(retrain: bool = False):
        """Import changed raw files and optionally train a model for the current archive."""
        with refresh_lock:
            try:
                marker = refresh_marker()
                if not fares_path.is_file() or "raw_inventory" not in marker or pending_raw_files(marker):
                    fares = run_pipeline(raw_dir, fares_path, quality_report_path, config_path)
                    summary = fares.attrs["refresh"]
                    clear_fare_cache()
                else:
                    summary = {**marker, **cached_data_info(fares_path.stat().st_mtime_ns), "new_rows": 0, "enriched_load_rows": 0}
            except OSError as error:
                raise HTTPException(503, "Could not refresh the fare archive. Close any open processed fare files and retry.") from error
            except ValueError as error:
                raise HTTPException(422, str(error)) from error

            trained = False
            training_error = None
            if retrain:
                try:
                    model_hash = read_model()["metadata"].get("data_hash")
                except HTTPException:
                    model_hash = None
                if model_hash != summary["data_hash"]:
                    try:
                        train_fare_model(fares_path, config_path=config_path, audit_path=audit_path, model_path=model_path,
                                         report_path=quality_report_path.with_name(REPORT_PATH.name))
                    except (OSError, ValueError) as error:
                        training_error = str(error)
                    else:
                        cached_model.cache_clear()
                        trained = True
            return {**summary, "model_retrained": trained, "training_error": training_error}

    @api.get("/health")
    def health(request: Request):
        return {"status": "ok", "model_version": _model(request)["metadata"]["model_version"]}

    @api.get("/routes")
    def routes():
        history = fares()
        result = []
        for (origin, destination), group in history.groupby(["origin", "destination"]):
            dates = group.loc[group["price_pkr"].gt(0), "departure_dt"].dt.date
            if dates.empty:
                continue
            result.append({
                "origin": origin, "destination": destination, "airlines": sorted(group["airline"].unique()),
                "start_date": dates.min(), "end_date": dates.max(),
                "last_scrape_time": group["scrape_ts"].max().isoformat(),
            })
        return {
            "client_airline": settings.client_airline, "routes": result,
            "bulk_change_threshold_pct": settings.workflow.bulk_change_threshold_pct,
        }

    @api.get("/market-prices")
    def market_prices(origin: Airport, destination: Airport, date: date):
        try:
            latest = latest_options(day_prices(fares(), origin, destination, date))
        except NoMarketData as error:
            raise HTTPException(404, str(error)) from error
        return latest[MARKET_FIELDS].to_dict(orient="records")

    @api.get("/competitors")
    def competitors(
        origin: Airport, destination: Airport, airline: str,
        start: Annotated[date, Query(alias="from")], end: Annotated[date, Query(alias="to")],
    ):
        if airline != settings.client_airline:
            raise HTTPException(403, f"Competitor benchmarks are available for {settings.client_airline}.")
        if start > end:
            raise HTTPException(422, "The from date must be at or before the to date.")
        try:
            return competitor_series(fares(), origin, destination, start, end, settings)
        except NoMarketData as error:
            raise HTTPException(404, str(error)) from error

    @api.get("/price-history")
    def price_history(origin: Airport, destination: Airport, date: date, flight_id: str, fare_class: str):
        try:
            day = day_prices(fares(), origin, destination, date)
        except NoMarketData as error:
            raise HTTPException(404, str(error)) from error
        own = day.loc[day["airline"].eq(settings.client_airline) & day["flight_id"].eq(flight_id)]
        if not own["fare_class"].eq(fare_class).any():
            raise HTTPException(404, "No observed price series for this client flight and fare class.")
        departure = own["departure_dt"].iloc[0]
        day = day.loc[day["fare_class"].eq(fare_class) & day["scrape_ts"].le(departure)]
        multiple_days = day["scrape_ts"].dt.normalize().nunique() > 1
        groups = day["scrape_ts"].dt.normalize() if multiple_days else day["scrape_ts"]
        points = []
        for timestamp, items in day.groupby(groups):
            latest = latest_options(items)
            own_price = latest.loc[
                latest["airline"].eq(settings.client_airline) & latest["flight_id"].eq(flight_id), "price_pkr"
            ]
            rival = latest.loc[latest["airline"].ne(settings.client_airline) & latest["is_domestic_direct"], "price_pkr"]
            points.append({
                "scrape_date": timestamp.date(), "days_to_departure": (departure - items["scrape_ts"].max()).total_seconds() / 86_400,
                "client_price": float(own_price.iloc[0]) if not own_price.empty else None,
                "rival_low": float(rival.min()) if not rival.empty else None,
                "rival_high": float(rival.max()) if not rival.empty else None,
            })
        return {"axis": "scrape_date" if multiple_days else "days_to_departure", "points": points}

    def client_flight(flight_id: str, origin: str | None, destination: str | None):
        frame = fares()
        match = frame["airline"].eq(settings.client_airline) & frame["flight_id"].eq(flight_id)
        if origin is not None and destination is not None:
            match &= frame["origin"].eq(origin) & frame["destination"].eq(destination)
        flight = frame.loc[match]
        if flight.empty:
            raise HTTPException(404, "No client flight matches that ID and route.")
        if len(flight[["origin", "destination"]].drop_duplicates()) != 1:
            raise HTTPException(422, "Flight ID matches several routes. Supply origin and destination.")
        return flight

    def configured_capacity(airline: str, flight_id: str, route: str) -> tuple[int, str]:
        capacity = sim.capacity_override(airline, flight_id, route)
        return (capacity, "configured") if capacity is not None else (sim.capacity, "assumed")

    def observed_load(payload, departure, timestamp=None):
        as_of = pakistan_datetime(timestamp) if timestamp else min(datetime.now(PAKISTAN_TIME).replace(tzinfo=None), departure)
        if as_of > departure:
            raise HTTPException(422, "Load observations must be at or before departure.")
        return LoadObservation(payload.seats_sold, payload.capacity, payload.seat_factor, "manual", as_of)

    def load_data(frame, route, flight_id):
        saved = saved_loads(audit_path, route, flight_id)
        imported = load_rows(frame)
        return imported, saved

    def preferred_quote(frame, model):
        options = representative_fares(frame)
        if options.empty:
            return None
        option = options.iloc[0]
        return prepare_quote(fares(), model, settings, origin=option.origin, destination=option.destination,
                             airline=option.airline, flight_code=option.flight_code, departure_dt=option.departure_dt,
                             fare_class=option.fare_class)

    def stored_opening(route, flight_id, capacity, scenario, estimate=None):
        profile = opening_version(settings.seat_factor.opening_demand, sim.seed, capacity)
        return scenario_opening(audit_path, route, flight_id, scenario, profile, estimate)

    def opening_load(quote, imported, saved, scenario, frame, model):
        capacity, capacity_source = configured_capacity(settings.client_airline, quote.identity, quote.route)
        actual = select_real([*(as_observation(row) for row in saved), *imported], capacity)
        if actual:
            return actual, "reported" if actual.capacity is not None else capacity_source
        existing = stored_opening(quote.route, quote.identity, capacity, scenario)
        if existing is None:
            reference = preferred_quote(frame, model) if frame is not None else None
            estimate = simulated_opening(reference or quote, capacity, settings, sim, scenario)
            existing = stored_opening(quote.route, quote.identity, capacity, scenario, estimate)
        return existing, capacity_source

    @api.get("/load")
    def load_history(flight_id: str, origin: Airport | None = None, destination: Airport | None = None,
                     simulation_scenario: SimulationScenario = DEFAULT_SCENARIO):
        if (origin is None) != (destination is None):
            raise HTTPException(422, "Provide both origin and destination to specify a route.")
        frame = client_flight(flight_id, origin, destination)
        flight = frame.iloc[0]
        route = f"{flight.origin}-{flight.destination}"
        departure = flight.departure_dt.to_pydatetime()
        capacity, capacity_source = configured_capacity(flight.airline, flight_id, route)
        imported, saved = load_data(frame, route, flight_id)
        entries = [(as_observation(row), row) for row in saved] + [(row, {}) for row in imported]
        actual = select_real((reading for reading, _ in entries), capacity)
        estimate = stored_opening(route, flight_id, capacity, simulation_scenario)
        if actual is None and estimate is None and frame["price_pkr"].gt(0).any():
            quote = preferred_quote(frame, read_model())
            if quote is not None:
                estimate = simulated_opening(quote, capacity, settings, sim, simulation_scenario)
                estimate = stored_opening(route, flight_id, capacity, simulation_scenario, estimate)
        if estimate is not None:
            entries.append((estimate, {}))
        history = []
        active = actual or estimate
        current = None
        for reading, record in sorted(entries, key=lambda x: (x[0].load_asof_ts, x[0].load_source == "manual"), reverse=True):
            days = (departure - reading.load_asof_ts).total_seconds() / 86_400
            source = "reported" if reading.capacity is not None and reading.load_source in REAL_SOURCES else capacity_source
            item = {**seat_factor_view(reading, capacity, days, settings, capacity_source=source), "days_to_departure": days,
                    "id": record.get("id"), "analyst": record.get("analyst"), "note": record.get("note")}
            history.append(item)
            if current is None and reading == active:
                current = item
        return {"flight_id": flight_id, "route": route, "current": current, "history": history,
                "expected_curve": settings.seat_factor.booking_curve}

    @api.post("/load", status_code=201)
    def add_load(payload: ManualLoadRequest):
        flight = client_flight(payload.flight_id, payload.origin, payload.destination).iloc[0]
        route = f"{flight.origin}-{flight.destination}"
        reading = observed_load(payload, flight.departure_dt.to_pydatetime(), payload.as_of_ts)
        record = save_load(audit_path, route, payload.flight_id, reading, payload.analyst, payload.note)
        return {**record, "is_simulated": False}

    @api.post("/recommend", response_model=RecommendationResponse)
    def recommend(payload: RecommendationRequest, request: Request):
        model = _model(request)
        scenario = payload.simulation_scenario
        _, study, fallback, table = policies(model, scenario)
        quote_fields = {"seats_sold", "capacity", "seat_factor", "simulation_scenario"}
        try:
            params = payload.model_dump(exclude=quote_fields)
            quote = prepare_quote(fares(), model, settings, **params)
            try:
                frame = client_flight(quote.identity, payload.origin, payload.destination)
            except HTTPException as error:
                if error.status_code != 404 or payload.current_price is None:
                    raise
                frame = None
                imported, saved = [], saved_loads(audit_path, quote.route, quote.identity)
            else:
                imported, saved = load_data(frame, quote.route, quote.identity)
            if payload.seats_sold is not None or payload.seat_factor is not None:
                reading = observed_load(payload, quote.departure)
                _, capacity_source = configured_capacity(payload.airline, quote.identity, quote.route)
                capacity_source = "reported" if reading.capacity is not None else capacity_source
            else:
                reading, capacity_source = opening_load(quote, imported, saved, scenario, frame, model)
            hints = [item for item in imported if item.scraper_seats_left is not None]
            if hints:
                reading = replace(reading, scraper_seats_left=max(hints, key=lambda item: item.load_asof_ts).scraper_seats_left)
            valid_real_factor = reading.seat_factor is not None or capacity_source in {"reported", "configured"}
            if (settings.use_load_in_fare_model and reading.load_source in REAL_SOURCES and valid_real_factor
                    and "real_seat_factor" in model["metadata"].get("features", [])):
                capacity, _ = configured_capacity(payload.airline, quote.identity, quote.route)
                quote = prepare_quote(fares(), model, settings, real_seat_factor=complete_load(reading, capacity).seat_factor, **params)
            advice = recommend_flight(
                fares(), model, settings, policy=fallback, q_table=table,
                fixed_multiplier=study["fixed_multiplier"] if study else 1.0, quote=quote, load=reading, capacity_source=capacity_source,
                scenario=scenario,
            )
        except NoMarketData as error:
            raise HTTPException(404, str(error)) from error
        except PermissionError as error:
            raise HTTPException(403, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        # Extra comparison metrics must not change the ID or review state of an identical quote.
        audited = {key: value for key, value in advice.items() if key != "simulated_bookings"}
        identity = record_recommendation(audit_path, payload.model_dump(mode="json", exclude=quote_fields), audited)
        return {**advice, "recommendation_id": identity}

    @api.post("/decisions", status_code=201)
    def decide(payload: DecisionRequest):
        try:
            return record_decision(audit_path, settings.client_airline, **payload.model_dump())
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @api.get("/decisions")
    def decisions():
        return list_decisions(audit_path, settings.client_airline)

    @api.post("/decisions/bulk", status_code=201)
    def bulk_decisions(payload: BulkDecisionRequest):
        try:
            return bulk_accept(
                audit_path, settings.client_airline, list(dict.fromkeys(payload.recommendation_ids)),
                payload.analyst,
                settings.workflow.bulk_change_threshold_pct if payload.scope == "eligible" else None,
            )
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @api.get("/model-info")
    def model_info(request: Request, simulation_scenario: SimulationScenario = DEFAULT_SCENARIO):
        model = _model(request)
        rules, study, fallback, table = policies(model, simulation_scenario)
        status = "needs_evaluation"
        if study:
            status = "baseline_retained" if not study["eligible"] else "table_unavailable" if table is None else "served"
        return {
            **model["metadata"],
            "simulation_scenario": simulation_scenario, "simulation_scenario_label": SCENARIO_LABELS[simulation_scenario],
            "current_policy": "rl:q_learning" if table is not None else f"baseline:{fallback}",
            "simulator": {
                "status": "evaluated" if rules else "needs_evaluation", "is_simulated": True,
                "assumptions": sim.model_dump(), "evaluation": rules,
            },
            "rl": {"status": status, "is_simulated": True, "evaluation": study},
        }

    @lru_cache(maxsize=1)
    def cached_behaviour(fare_revision: int, model_revision: tuple[int, int]):
        return behaviour_grid(cached_fares(fare_revision), cached_model(*model_revision), settings)

    @api.get("/recommendation-behaviour")
    def recommendation_behaviour():
        try:
            model_stat = model_path.stat()
            return cached_behaviour(fares_path.stat().st_mtime_ns, (model_stat.st_mtime_ns, model_stat.st_size))
        except (OSError, ValueError) as error:
            raise HTTPException(503, f"The behaviour grid is unavailable. {error}") from error

    if (dashboard_path / "index.html").is_file():
        api.mount("/", StaticFiles(directory=dashboard_path, html=True), name="dashboard")
    return api


# AIRLINIFY_AUDIT_PATH points the API at a separate audit database (used by demo mode).
app = create_app(audit_path=Path(os.environ.get("AIRLINIFY_AUDIT_PATH", AUDIT_PATH)))
