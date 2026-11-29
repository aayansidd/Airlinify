"""Airlinify's local Streamlit fare estimator."""

from datetime import datetime, time, timedelta
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from sklearn.pipeline import Pipeline

from src.history import HISTORY_PATH, read_listed_history, summarize_history
from src.predict import (
    MODEL_PATH,
    PAKISTAN_TIME,
    PredictionInputError,
    PredictionRequest,
    PredictionResponse,
    load_fare_model,
    predict_fare,
)
from src.recommend import (
    MAX_ELASTICITY,
    MAX_LEAD_TIME_DECAY,
    MAX_SIMULATED_SEATS,
    SimulatedDemandAssumptions,
    recommend_price,
)

@st.cache_resource(show_spinner=False)
def _cached_model(path: Path, modified_ns: int) -> Pipeline:
    return load_fare_model(path)


@st.cache_data(show_spinner=False)
def _cached_history(path: Path, modified_ns: int) -> pd.DataFrame:
    return read_listed_history(path)


def _baggage_label(tier: str) -> str:
    return "No checked baggage" if tier == "0kg" else tier.replace("kg", " kg")


def _fare_chart(summary: pd.DataFrame) -> alt.LayerChart:
    base = alt.Chart(summary).encode(
        x=alt.X(
            "days_to_departure:Q",
            title="Days to departure",
            scale=alt.Scale(reverse=True, zero=False),
            axis=alt.Axis(tickMinStep=1),
        ),
        tooltip=[
            alt.Tooltip("days_to_departure:Q", title="Days to departure"),
            alt.Tooltip("median_pkr:Q", title="Median (PKR)", format=",.0f"),
            alt.Tooltip("q1_pkr:Q", title="25th percentile (PKR)", format=",.0f"),
            alt.Tooltip("q3_pkr:Q", title="75th percentile (PKR)", format=",.0f"),
            alt.Tooltip("observations:Q", title="Listed fares", format=",d"),
        ],
    )
    band = base.mark_area(color="#16877e", opacity=0.2).encode(
        y=alt.Y("q1_pkr:Q", title="Listed fare (PKR)", scale=alt.Scale(zero=False)),
        y2="q3_pkr:Q",
    )
    median = base.mark_line(
        color="#16877e", strokeWidth=2.5, point=alt.OverlayMarkDef(color="#16877e", filled=True),
    ).encode(
        y=alt.Y("median_pkr:Q", title="Listed fare (PKR)", scale=alt.Scale(zero=False)),
    )
    return (band + median).properties(height=260)


def _show_history(history: pd.DataFrame | None, airline: str, baggage_tier: str) -> None:
    st.subheader("Observed fares")
    if history is None:
        st.warning("Fare history is unavailable. Run `python -m src.clean` to rebuild it.")
        return

    summary = summarize_history(history, airline, baggage_tier)
    if summary.empty:
        st.info("No listed fares are available for this airline and baggage tier.")
        return

    st.caption(
        f"{airline} · {_baggage_label(baggage_tier)} · {summary['observations'].sum():,} listed fares across all snapshots. "
        "The line shows the median and the shaded band shows the middle 50%."
    )
    st.altair_chart(
        _fare_chart(summary),
        width="stretch",
        alt="Observed median fare and middle 50 percent by days to departure",
    )


def _show_recommendation(estimate: PredictionResponse, departure: datetime) -> None:
    st.subheader("Simulated price recommendation")
    st.caption("These adjustable assumptions determine simulated bookings and revenue.")
    defaults = SimulatedDemandAssumptions()
    base, elasticity, capacity, lead_time = st.columns(4)
    assumptions = SimulatedDemandAssumptions(
        base_demand=base.slider(
            "Base simulated demand", 0.0, float(MAX_SIMULATED_SEATS), defaults.base_demand, step=1.0,
            help="Expected bookings at the market reference price with zero days remaining, before capacity.",
        ),
        elasticity=elasticity.slider(
            "Price elasticity", 0.0, MAX_ELASTICITY, defaults.elasticity, step=0.1,
            help="Higher values make simulated demand more sensitive to price.",
        ),
        capacity=capacity.slider(
            "Simulated capacity", 0, MAX_SIMULATED_SEATS, defaults.capacity,
            help="Maximum bookings in the simulation.",
        ),
        lead_time_decay=lead_time.slider(
            "Lead-time decay per day", -MAX_LEAD_TIME_DECAY, MAX_LEAD_TIME_DECAY, defaults.lead_time_decay,
            step=0.01, format="%.2f",
            help="Positive values reduce simulated demand as lead time increases. Negative values increase it.",
        ),
    )
    try:
        result = recommend_price(estimate, departure, assumptions)
    except PredictionInputError as error:
        st.warning(str(error))
        return

    price, bookings, revenue = st.columns(3)
    price.metric("Recommended price under simulation", f"PKR {result.recommended_price_pkr:,}")
    bookings.metric("Simulated expected bookings", f"{result.simulated_expected_bookings:,.2f}")
    revenue.metric("Simulated expected revenue", f"PKR {result.simulated_expected_revenue_pkr:,.2f}")
    st.caption(
        f"At the market reference of PKR {result.market_reference_pkr:,}, simulated revenue is "
        f"PKR {result.simulated_reference_revenue_pkr:,.2f}. "
        f"Prices searched ranged from PKR {result.min_price_pkr:,} to PKR {result.max_price_pkr:,}."
    )


def main() -> None:
    """Render flight inputs, a fare estimate, and historical fare context."""
    st.set_page_config(page_title="Airlinify Fare Estimator", layout="wide")
    st.title("Airlinify")
    st.caption("Islamabad (ISB) → Karachi (KHI) · One-way domestic fares")

    try:
        model = _cached_model(MODEL_PATH, MODEL_PATH.stat().st_mtime_ns)
    except (OSError, ValueError):
        st.error("Fare model unavailable. Run `python -m src.train` to train it.")
        st.stop()

    try:
        history = _cached_history(HISTORY_PATH, HISTORY_PATH.stat().st_mtime_ns)
    except (OSError, ValueError):
        history = None

    coverage = ""
    if history is not None and not history.empty:
        scrape_days = history["snapshot_datetime"].dt.normalize().nunique()
        coverage = f"The workbook data covers {scrape_days} scrape dates with uneven coverage. "
    st.info(
        "**Data limits**\n\n"
        f"{coverage}Lead-time patterns also reflect departure and scrape dates. "
        "The estimate is for listed fares. Demand, sales, seats remaining, and itinerary stops are unknown."
    )

    now = datetime.now(PAKISTAN_TIME)
    inputs, results = st.columns([1, 2], gap="large")
    with inputs, st.container(border=True):
        st.subheader("Flight details")
        fare_options = model.baggage_tiers_by_airline_
        airline = st.selectbox("Airline", sorted(fare_options))
        baggage_tier = st.selectbox(
            "Checked baggage",
            fare_options[airline],
            format_func=_baggage_label,
            key=f"baggage_{airline}",
        )
        departure_date = st.date_input("Departure date", now.date() + timedelta(days=7), format="YYYY-MM-DD")
        departure_time = st.time_input("Departure time (PKT)", time(19, 30), step=60)
        snapshot = now
        if not st.checkbox("Use current Pakistan time", value=True):
            snapshot_date = st.date_input("Snapshot date", now.date(), format="YYYY-MM-DD")
            snapshot_time = st.time_input("Snapshot time (PKT)", now.time().replace(second=0, microsecond=0), step=60)
            snapshot = (
                datetime.combine(snapshot_date, snapshot_time, PAKISTAN_TIME)
                if snapshot_date is not None and snapshot_time is not None
                else None
            )

    estimate = None
    with results:
        with st.container(border=True):
            if departure_date is None or departure_time is None or snapshot is None:
                st.warning("Enter a date and time for both departure and snapshot.")
            else:
                parameters = PredictionRequest(
                    airline=airline,
                    baggage_tier=baggage_tier,
                    departure_date=departure_date,
                    departure_time=departure_time,
                    snapshot=snapshot,
                )
                try:
                    estimate = predict_fare(model, parameters)
                except PredictionInputError as error:
                    st.warning(str(error))
                else:
                    st.metric("Estimated fare", f"PKR {estimate.predicted_fare_pkr:,}")
                    st.write(f"Estimated range **PKR {estimate.lower_pkr:,}–{estimate.upper_pkr:,}**")
                    st.caption(f"Snapshot {estimate.snapshot_datetime:%d %b %Y, %H:%M} PKT · Range based on held-out errors")
        with st.container(border=True):
            _show_history(history, airline, baggage_tier)
    if estimate is not None:
        with st.container(border=True):
            _show_recommendation(estimate, parameters.departure_datetime)


if __name__ == "__main__":
    main()
