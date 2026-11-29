"""Serve Airlinify fare estimates over HTTP."""

import logging
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from sklearn.pipeline import Pipeline

from src.history import HISTORY_PATH, read_listed_history, summarize_history
from src.predict import (
    MODEL_PATH,
    PredictionInputError,
    PredictionRequest,
    PredictionResponse,
    load_fare_model,
    predict_fare,
)
from src.recommend import SimulatedDemandAssumptions, SimulatedRecommendation, recommend_price

MODEL_UNAVAILABLE = "Fare model unavailable. Run python -m src.train and restart the API."
logger = logging.getLogger(__name__)


class RecommendationRequest(PredictionRequest):
    """Flight inputs and adjustable assumptions for a simulated recommendation."""

    simulated_demand: SimulatedDemandAssumptions = Field(default_factory=SimulatedDemandAssumptions)


def _get_model(request: Request) -> Pipeline:
    model = getattr(request.app.state, "fare_model", None)
    if model is None:
        raise HTTPException(status_code=503, detail=MODEL_UNAVAILABLE)
    return model


def create_app(
    model_path: Path = MODEL_PATH,
    history_path: Path = HISTORY_PATH,
    frontend_path: Path = Path("frontend/build"),
) -> FastAPI:
    """Create an API that loads the trusted, locally trained model on startup."""

    @asynccontextmanager
    async def lifespan(api: FastAPI):
        api.state.fare_model = None
        try:
            api.state.fare_model = load_fare_model(model_path)
        except ValueError as error:
            logger.warning("%s", error)
        yield

    api = FastAPI(title="Airlinify Fare API", lifespan=lifespan)

    @lru_cache(maxsize=1)
    def current_history(modified_ns: int):
        return read_listed_history(history_path)

    @api.get("/health")
    def health(request: Request) -> dict[str, str]:
        _get_model(request)
        return {"status": "ok"}

    @api.get("/fare-options")
    def fare_options(request: Request) -> dict[str, list[str]]:
        return _get_model(request).baggage_tiers_by_airline_

    @api.get("/fare-history")
    def fare_history(airline: str, baggage_tier: str) -> dict:
        try:
            history = current_history(history_path.stat().st_mtime_ns)
        except (OSError, ValueError) as error:
            raise HTTPException(status_code=503, detail="Fare history unavailable. Run python -m src.clean.") from error
        summary = summarize_history(history, airline, baggage_tier)
        return {
            "scrape_days": int(history["snapshot_datetime"].dt.normalize().nunique()),
            "observations": int(summary["observations"].sum()),
            "by_day": summary.to_dict(orient="records"),
        }

    @api.post("/predict")
    def predict(parameters: PredictionRequest, request: Request) -> PredictionResponse:
        model = _get_model(request)
        try:
            return predict_fare(model, parameters)
        except PredictionInputError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    @api.post("/recommend", summary="Recommend a price under simulated demand")
    def recommend(parameters: RecommendationRequest, request: Request) -> SimulatedRecommendation:
        model = _get_model(request)
        try:
            estimate = predict_fare(model, parameters)
            return recommend_price(estimate, parameters.departure_datetime, parameters.simulated_demand)
        except PredictionInputError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    if (frontend_path / "index.html").is_file():
        api.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")

    return api


app = create_app()
