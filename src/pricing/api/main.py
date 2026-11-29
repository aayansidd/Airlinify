"""Serve the v2 analyst dashboard and public-fare advice on localhost."""

import json
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated

import joblib
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.pricing.api.schemas import BulkDecisionRequest, DecisionRequest, RecommendationRequest, RecommendationResponse
from src.pricing.audit.log import AUDIT_PATH, bulk_accept, initialize, list_decisions, record_decision, record_recommendation
from src.pricing.config import CONFIG_PATH, load_config
from src.pricing.data.clean import LONG_PATH, data_summary, read_fares
from src.pricing.models.fare_model import MODEL_PATH
from src.pricing.recommend.service import (
    DEFAULT_POLICY, MARKET_FIELDS, NoMarketData, competitor_series, day_prices, latest_options, recommend_flight,
)
from src.pricing.rl.policy import Q_TABLE_PATH, STUDY_PATH, active_study, promoted_table
from src.pricing.sim.evaluate import POLICY_PATH, active_evaluation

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
) -> FastAPI:
    """Create a single-client app using local data, model, and audit paths."""
    settings = load_config(config_path)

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

    def policies(model: dict):
        """Resolve the current experiment, fallback rule and verified learned table once per request."""
        try:
            data_hash = cached_data_info(fares_path.stat().st_mtime_ns)["data_hash"]
        except (OSError, ValueError):
            return None, None, DEFAULT_POLICY, None
        rules = active_evaluation(POLICY_PATH, settings, model, data_hash)
        study = active_study(rl_study_path, settings, model, data_hash)
        fallback = study["best_serving_baseline"] if study else rules["winner"] if rules else DEFAULT_POLICY
        return rules, study, fallback, promoted_table(q_table_path, study)

    @api.get("/data-info")
    def data_info(reload: bool = False):
        if reload:
            cached_fares.cache_clear()
            cached_data_info.cache_clear()
        try:
            stat = fares_path.stat()
            summary = cached_data_info(stat.st_mtime_ns)
            marker_path = fares_path.with_suffix(".refresh.json")
            last_refreshed = datetime.fromtimestamp(stat.st_mtime, UTC).isoformat()
            if marker_path.is_file():
                marker = json.loads(marker_path.read_text(encoding="utf-8"))
                if marker.get("data_hash") == summary["data_hash"]:
                    last_refreshed = marker["last_refreshed"]
        except (OSError, KeyError, ValueError) as error:
            raise HTTPException(503, "Fare data unavailable. Run python scripts/refresh_data.py.") from error
        try:
            model = read_model()
            metadata = model["metadata"]
            _, study, fallback, table = policies(model)
            policy_version = f"rl:{study['q_table_sha256']}" if table is not None else f"baseline:{fallback}"
            if fallback == "fixed_multiplier" and table is None:
                policy_version += f":{study['fixed_multiplier']}"
        except HTTPException:
            metadata = {}
            policy_version = None
        return {
            **summary, "last_refreshed": last_refreshed,
            "model_version": metadata.get("model_version"),
            "model_stale": metadata.get("data_hash") != summary["data_hash"],
            "policy_version": policy_version,
        }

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

    @api.post("/recommend", response_model=RecommendationResponse)
    def recommend(payload: RecommendationRequest, request: Request):
        model = _model(request)
        _, study, fallback, table = policies(model)
        try:
            advice = recommend_flight(
                fares(), model, settings, policy=fallback, q_table=table,
                fixed_multiplier=study["fixed_multiplier"] if study else 1.0, **payload.model_dump(),
            )
        except NoMarketData as error:
            raise HTTPException(404, str(error)) from error
        except PermissionError as error:
            raise HTTPException(403, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        # Extra comparison metrics must not change the ID or review state of an identical quote.
        audited = {key: value for key, value in advice.items() if key != "simulated_bookings"}
        identity = record_recommendation(audit_path, payload.model_dump(mode="json"), audited)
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
                payload.analyst, settings.workflow.bulk_change_threshold_pct,
            )
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @api.get("/model-info")
    def model_info(request: Request):
        model = _model(request)
        rules, study, fallback, table = policies(model)
        status = "needs_evaluation"
        if study:
            status = "baseline_retained" if not study["eligible"] else "table_unavailable" if table is None else "served"
        return {
            **model["metadata"],
            "current_policy": "rl:q_learning" if table is not None else f"baseline:{fallback}",
            "simulator": {
                "status": "evaluated" if rules else "needs_evaluation", "is_simulated": True,
                "assumptions": settings.simulator, "evaluation": rules,
            },
            "rl": {"status": status, "is_simulated": True, "evaluation": study},
        }

    if (dashboard_path / "index.html").is_file():
        api.mount("/", StaticFiles(directory=dashboard_path, html=True), name="dashboard")
    return api


app = create_app()
