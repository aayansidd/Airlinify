"""Run the local PIA pricing review workspace against the v2 API."""

import os
from datetime import date
from pathlib import Path
import sys

import httpx
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.audit.log import REJECT_REASONS

API = os.environ.get("AIRLINIFY_API_URL", "http://127.0.0.1:8010")
TABS = ["Overview", "Market Fares", "Recommendations", "Simulation", "Model & Data"]
STATUSES = {"pending": "Pending", "accepted": "Accepted", "edited": "Edited", "rejected": "Rejected"}
POLICIES = {
    "keep_current": "Keep current", "match_lowest": "Match lowest",
    "market_index": "Index to median", "time_based": "Time-based",
}
FLAGS = {"over": "Over market", "under": "Under market", "in_line": "In line", "unbenchmarked": "No rival benchmark"}


class ApiError(Exception):
    """A request failed and can be retried from the dashboard."""


@st.cache_resource
def _client() -> httpx.Client:
    return httpx.Client(base_url=API, timeout=12, trust_env=False)


def api(path: str, params: dict | None = None, body: dict | None = None):
    """Send a local API request and surface readable backend messages."""
    try:
        response = _client().request("POST" if body is not None else "GET", path, params=params, json=body)
        result = response.json()
    except (ValueError, httpx.RequestError) as error:
        raise ApiError("The local pricing API is unavailable. Start scripts\\start_all.bat and retry.") from error
    if response.is_error:
        detail = result.get("detail", "Pricing request failed")
        if isinstance(detail, list):
            detail = " ".join(item["msg"] for item in detail)
        raise ApiError(detail)
    return result


@st.cache_data(ttl=60, show_spinner=False)
def read_cached(path: str, params: dict, revision: str):
    """Cache read-only views until the underlying data or session refresh changes."""
    return api(path, params=params)


@st.cache_data(ttl=60, show_spinner=False)
def advice_for_day(route: dict, day: str, rows: list[dict], revision: str):
    """Prepare the selected day's client recommendations once per data revision."""
    advice, errors = [], []
    for row in rows:
        body = {**route, **{key: row[key] for key in ("airline", "flight_code", "departure_dt", "fare_class")}}
        try:
            advice.append({**row, **api("/recommend", body=body)})
        except ApiError as error:
            errors.append(f"{row['flight_code']} · {row['fare_class']} · {error}")
    return advice, errors


def money(value) -> str:
    """Format a PKR amount while representing missing amounts explicitly."""
    return f"PKR {value:,.0f}" if value is not None else "—"


def fare_label(value: str) -> str:
    """Convert internal baggage classes to reader-facing labels."""
    return "No checked baggage" if value == "nil" else value.replace("kg", " kg")


def row_key(row: dict) -> tuple[str, str]:
    """Identify a fare option within the active route by its stable flight ID and class."""
    return row["flight_id"], row["fare_class"]


def jump(tab: str, anchor: str) -> None:
    """Activate a tab and scroll to its detail area on the next render."""
    st.session_state.pricing_tab = tab
    st.session_state.jump_anchor = anchor


def scroll_to_anchor() -> None:
    """Scroll only to one of the workspace's known section containers."""
    anchor = st.session_state.pop("jump_anchor", None)
    if anchor in {"recommendation_detail", "simulation_assumptions"}:
        st.html(
            f"<script>setTimeout(() => document.querySelector('.st-key-{anchor}')?."
            "scrollIntoView({behavior:'smooth',block:'start'}), 150)</script>",
            unsafe_allow_javascript=True,
        )


def render_table(rows: list[dict], labels: pd.DataFrame, name: str, client: str) -> None:
    """Link native Streamlit row selection across both pricing tables."""
    if not rows:
        st.info("No matching fare options.")
        return
    selected = st.session_state.selected_flight
    keys = [row_key(row) for row in rows]
    version = hash((tuple(keys), selected))
    key = f"{name}_{version}"
    selected_rows = [keys.index(selected)] if selected in keys else []
    formats = {column: "{:,.0f}" for column in labels if column.endswith("PKR")}
    if "Change %" in labels:
        formats["Change %"] = "{:+.1f}%"
    styler = labels.style.format(formats).apply(
        lambda row: ["background-color: #214237"] * len(row) if rows[row.name]["airline"] == client else [""] * len(row),
        axis=1,
    )

    def select() -> None:
        selected_indexes = st.session_state[key]["selection"]["rows"]
        if not selected_indexes:
            return
        row = rows[selected_indexes[0]]
        st.session_state.selected_flight = row_key(row)
        st.session_state.decision_mode = None
        if name == "market" and row["airline"] == client:
            jump("Recommendations", "recommendation_detail")

    st.dataframe(
        styler, key=key, hide_index=True, selection_mode="single-row", on_select=select,
        selection_default={"selection": {"rows": selected_rows}},
        height=min(395, 44 + 36 * len(rows)),
    )


def csv_bytes(frame: pd.DataFrame) -> bytes:
    """Export text safely for spreadsheet programs."""
    safe = frame.copy()
    for column in safe.select_dtypes(include=["object", "string"]):
        safe[column] = safe[column].map(
            lambda value: f"'{value}" if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
        )
    return safe.to_csv(index=False).encode("utf-8-sig")


def market_panel(rows: list[dict], client: str) -> None:
    """Filter and select public market fares."""
    st.subheader("Market fares", help="Latest priced public listing for each flight and baggage class. Client rows are shaded.")
    with st.expander("Filter and review market fares", expanded=True):
        a, b, c = st.columns(3)
        carriers = sorted({row["airline"] for row in rows})
        tiers = sorted({row["fare_class"] for row in rows})
        airline = a.selectbox("Airline", ["All airlines", *carriers])
        tier = b.selectbox("Baggage", ["All classes", *tiers], format_func=fare_label)
        band = c.selectbox("Departure time band", ["All times", "Night", "Morning", "Afternoon", "Evening"])
        client_only = st.toggle("Client flights only")
        hour_bands = ("Night", "Morning", "Afternoon", "Evening")
        shown = [
            row for row in rows
            if (airline == "All airlines" or row["airline"] == airline)
            and (tier == "All classes" or row["fare_class"] == tier)
            and (band == "All times" or hour_bands[int(row["departure_dt"][11:13]) // 6] == band)
            and (not client_only or row["airline"] == client)
        ]
        selection = st.session_state.selected_flight
        if selection:
            shown.sort(key=lambda row: row_key(row) != selection)
        frame = pd.DataFrame([{
            "Airline": row["airline"], "Flight": row["flight_code"], "Baggage": fare_label(row["fare_class"]),
            "Departure PKT": row["departure_dt"][11:16], "Listed fare PKR": row["price_pkr"],
            "Observed PKT": row["scrape_ts"][:16].replace("T", " "),
        } for row in shown])
        render_table(shown, frame, "market", client)
        selected = next((row for row in rows if row_key(row) == st.session_state.selected_flight), None)
        if selected and selected["airline"] != client:
            st.info(f"{selected['flight_code']} is a rival flight. Recommendations serve {client} flights.")
        elif selected:
            st.caption(f"Selected {selected['flight_code']} · {fare_label(selected['fare_class'])}.")


def signed_comparison(price: int, reference: float | None) -> str:
    """Show signed PKR and percent changes against a positive comparison fare."""
    if not reference:
        return "Unavailable"
    return f"PKR {price - reference:+,.0f} ({(price / reference - 1):+.1%})"


def save_decision(row: dict, analyst: str, decision: str, **fields) -> None:
    """Save or supersede an analyst decision and update the review status."""
    try:
        api("/decisions", body={
            "recommendation_id": row["recommendation_id"], "analyst": analyst,
            "decision": decision, **fields,
        })
    except ApiError as error:
        st.error(str(error))
        return
    st.session_state.decision_mode = None
    st.session_state.feedback = f"Saved {STATUSES[decision].lower()} for {row['flight_code']}."
    st.rerun()


def decision_detail(row: dict, status: str, analyst: str) -> None:
    """Present the pricing effect, then record apply, override, decline, or undo."""
    with st.container(border=True, key="recommendation_detail"):
        st.subheader(f"{row['flight_code']} · {fare_label(row['fare_class'])}", help="The selected client fare option and its review controls.")
        if st.session_state.get("jump_anchor") == "recommendation_detail":
            scroll_to_anchor()
        st.write(f"**{status}** · {money(row['current_price'])} → **{money(row['recommended_price'])}** "
                 f"({row['change_pct']:+.1f}%) · {FLAGS[row['flag']]}")
        low, high = row["guardrails"]["floor"], row["guardrails"]["ceiling"]
        st.caption(f"Guardrails {money(low)} to {money(high)}")
        with st.expander("Recommendation rationale"):
            for reason in row["explanation"]:
                st.write(reason)
        apply, override, decline, undo = st.columns(4)
        if apply.button("Apply recommendation", type="primary", disabled=not analyst, key="apply_decision"):
            save_decision(row, analyst, "accepted")
        if override.button("Override price", disabled=not analyst):
            st.session_state.decision_mode = "edited"
        if decline.button("Decline", disabled=not analyst):
            st.session_state.decision_mode = "rejected"
        if undo.button("Undo decision", disabled=not analyst or status == "Pending"):
            save_decision(row, analyst, "pending")
        if not analyst:
            st.caption("Enter your analyst name in the sidebar to record decisions.")
        mode = st.session_state.get("decision_mode")
        if mode == "edited":
            price = st.number_input("Final price (PKR)", min_value=1, value=row["recommended_price"], key=f"override_{row['recommendation_id']}")
            in_bounds = low <= price <= high
            st.write(f"Versus recommendation **{signed_comparison(price, row['recommended_price'])}**")
            st.write(f"Versus market median **{signed_comparison(price, row['competitor_snapshot']['median'])}**")
            if not in_bounds:
                st.error(f"Enter a price from {money(low)} to {money(high)}.")
            if st.button("Save override", disabled=not analyst or not in_bounds):
                save_decision(row, analyst, "edited", final_price=price)
        elif mode == "rejected":
            reason = st.selectbox("Decline reason", REJECT_REASONS, index=None, placeholder="Choose a reason")
            note = st.text_area("Optional note", max_chars=500)
            if st.button("Confirm decline", disabled=not analyst or not reason):
                save_decision(row, analyst, "rejected", reason=reason, note=note.strip() or None)


def decision_history(entries: list[dict]) -> None:
    """Show and export the append-only analyst log."""
    st.subheader("Decision history", help="Every recorded decision is kept. An undo or revision points to the record it supersedes.")
    with st.expander("View decision history", key="decision_history_expander", on_change="rerun"):
        status = st.selectbox("History status", ["All statuses", *STATUSES.values()])
        values = [{
            "Record": entry["id"], "When UTC": entry["decided_at"], "Analyst": entry["analyst"],
            "Route": f"{entry['flight']['origin']}-{entry['flight']['destination']}",
            "Flight": entry["flight"]["flight_code"], "Baggage": fare_label(entry["flight"]["fare_class"]),
            "Status": STATUSES[entry["decision"]], "Recommended PKR": entry["advice"]["recommended_price"],
            "Final PKR": entry["final_price"], "Reason": entry.get("reason"), "Note": entry.get("note"),
            "Supersedes": entry.get("supersedes_id"),
        } for entry in entries if status == "All statuses" or STATUSES[entry["decision"]] == status]
        if not values:
            st.info("No decisions match this view.")
            return
        frame = pd.DataFrame(values)
        st.dataframe(frame, hide_index=True, height="auto")
        st.download_button("Export decision history CSV", csv_bytes(frame), "airlinify-decisions.csv", "text/csv")


def recommendations_panel(
    advice: list[dict], market: list[dict], client: str, entries: list[dict], threshold: float, analyst: str
) -> None:
    """Review pending and decided client fare options."""
    latest = {entry["recommendation_id"]: entry["decision"] for entry in reversed(entries)}
    statuses = {row["recommendation_id"]: STATUSES[latest.get(row["recommendation_id"], "pending")] for row in advice}
    st.subheader("Advisory recommendations", help="Compare the current public client fare with the guardrailed advisory quote.")
    st.metric("Review progress", f"{sum(status != 'Pending' for status in statuses.values())} of {len(advice)} reviewed",
              help="Accepted, edited, and rejected options count as reviewed. Undo returns an option to pending.", border=True)
    if not advice:
        st.info("No client recommendations for this date.")
        decision_history(entries)
        return
    frame = pd.DataFrame([{
        "Flight": row["flight_code"], "Baggage": fare_label(row["fare_class"]),
        "Current PKR": row["current_price"], "Recommended PKR": row["recommended_price"],
        "Change %": row["change_pct"], "Action": row["action"], "Position": FLAGS[row["flag"]],
        "Status": statuses[row["recommendation_id"]],
    } for row in advice])
    selected = st.session_state.selected_flight
    row = next((item for item in advice if row_key(item) == selected), None)
    rival = next((item for item in market if row_key(item) == selected and item["airline"] != client), None)
    if row:
        decision_detail(row, statuses[row["recommendation_id"]], analyst)
    elif rival:
        st.info(f"{rival['flight_code']} is a rival flight. Select a {client} fare to review a recommendation.")
    else:
        st.info("Select a recommendation row to review the price and guardrails.")
    render_table(advice, frame, "advice", client)
    st.download_button("Export recommendations CSV", csv_bytes(frame), "airlinify-recommendations.csv", "text/csv")
    with st.expander("Review all in-guardrail recommendations", key="bulk_review_expander", on_change="rerun"):
        eligible = [
            row["recommendation_id"] for row in advice if statuses[row["recommendation_id"]] == "Pending"
            and row["guardrails"]["floor"] <= row["recommended_price"] <= row["guardrails"]["ceiling"]
            and (row["action"] == "hold" or
                 100 * abs(row["recommended_price"] - row["current_price"]) <= threshold * row["current_price"])
        ]
        st.write(f"{len(eligible)} pending holds or changes within {threshold:g}% qualify.")
        confirmed = st.checkbox(f"Confirm applying all {len(eligible)} eligible prices", disabled=not eligible,
                                key=f"confirm_{hash(tuple(eligible))}")
        if st.button("Apply eligible recommendations", disabled=not (eligible and analyst and confirmed)):
            try:
                applied = api("/decisions/bulk", body={"recommendation_ids": eligible, "analyst": analyst, "confirmed": True})
            except ApiError as error:
                st.error(str(error))
            else:
                st.session_state.feedback = f"Applied {len(applied)} recommendations."
                st.rerun()
    decision_history(entries)


def select_client_option(rows: list[dict], label: str, key: str) -> dict | None:
    """Choose one client fare option while retaining the shared flight selection."""
    if not rows:
        return None
    choices = {row_key(row): row for row in rows}
    selected = st.session_state.selected_flight
    keys = list(choices)
    current = selected if selected in choices else keys[0]
    selected_widget = f"{key}_{hash((tuple(keys), current))}"

    def update():
        st.session_state.selected_flight = st.session_state[selected_widget]
        st.session_state.decision_mode = None

    option = st.selectbox(
        label, keys, index=keys.index(current),
        format_func=lambda value: f"{choices[value]['flight_code']} · {fare_label(value[1])}", key=selected_widget,
        on_change=update,
    )
    return choices[option]


def overview_panel(market: list[dict], client: str, route: dict, day: str, revision: str) -> None:
    """Show market position KPIs and an observed rival band."""
    st.subheader("Market position", help="Summarizes the selected departure date using priced public listings.")
    series = read_cached("/competitors", {**route, "airline": client, "from": day, "to": day}, revision)
    info = series[0]
    index = info["index_vs_median"]
    metrics = (
        ("Market lowest", money(info["market_lowest_pkr"]), "Lowest observed public fare on the selected route and departure date."),
        ("Client average", money(info["client_average_pkr"]), "Mean of the client's latest priced fare options."),
        ("Price index", f"{index:.1%}" if index is not None else "—", "Average client fare divided by the comparable public rival median for each matching baggage class. 100% means parity."),
        ("Client flights", info["client_flights"], "Distinct client flight IDs with a priced listing."),
        ("Flights flagged", info["flagged_flights"], "Distinct client flights with a fare outside the configured rival-median price-index thresholds."),
    )
    for column, (label, value, help_text) in zip(st.columns(5), metrics, strict=True):
        column.metric(label, value, help=help_text, border=True)
    st.subheader("Observed price history", help="Shows the selected client fare against the range of comparable public rivals. These are listed fares.")
    row = select_client_option([item for item in market if item["airline"] == client], "Client flight and baggage", "chart_option")
    if not row:
        st.info("No priced client flights are available for this date.")
        return
    history = read_cached("/price-history", {**route, "date": day, "flight_id": row["flight_id"], "fare_class": row["fare_class"]}, revision)
    frame = pd.DataFrame(history["points"])
    axis = history["axis"]
    x = {"field": axis, "type": "temporal" if axis == "scrape_date" else "quantitative",
         "title": "Scrape date" if axis == "scrape_date" else "Days to departure"}
    if axis == "scrape_date":
        x["axis"] = {"format": "%b %d", "tickCount": "day"}
    st.vega_lite_chart(frame, {
        "height": 270, "layer": [
            {"mark": {"type": "area", "opacity": 0.25, "color": "#7fa0bf"}, "encoding": {
                "x": x, "y": {"field": "rival_low", "type": "quantitative", "title": "Listed fare PKR", "scale": {"zero": False}},
                "y2": {"field": "rival_high"},
            }},
            {"mark": {"type": "line", "point": True, "color": "#79e5b8"}, "encoding": {
                "x": x, "y": {"field": "client_price", "type": "quantitative", "title": "Listed fare PKR", "scale": {"zero": False}},
                "tooltip": [{"field": field} for field in (axis, "client_price", "rival_low", "rival_high")],
            }},
        ],
    })
    st.caption("Client fare in green. Shading shows the public rival range.")


def simulation_panel(advice: list[dict], metadata: dict) -> None:
    """Show hypothetical current-versus-advisory outcomes and rule rankings."""
    st.subheader("Simulated revenue comparison", help="Mean hypothetical bookings times the quoted price. The simulator holds each price to departure and caps bookings at simulated capacity.")
    row = select_client_option(advice, "Simulated flight and baggage", "sim_option")
    if row:
        result = row["expected_revenue"]
        if result.get("is_simulated") is True and result["current"] is not None and result["recommended"] is not None:
            a, b, c = st.columns(3)
            a.metric("Simulated current revenue", money(result["current"]), help="Mean of seeded simulated episodes at the current listed price.", border=True)
            b.metric("Simulated recommended revenue", money(result["recommended"]), help="Mean of the same simulated episodes at the advisory price.", border=True)
            c.metric("Simulated revenue change", money(result["recommended"] - result["current"]), help="Simulated recommended revenue minus simulated current revenue.", border=True)
    else:
        st.info("No client recommendation is available for a simulated comparison.")
    st.subheader("Simulated policy evaluation", help="The rule with the highest mean Simulated revenue is served while data, model and settings match.")
    evaluation = metadata.get("simulator", {}).get("evaluation")
    if not evaluation:
        st.warning("Simulated policy ranking needs evaluation. Run scripts/evaluate_simulator.py.")
        return
    variants = evaluation["variants"]
    st.caption(f"{evaluation['scenarios']:,} Simulated episodes · {evaluation['flight_count']} observed flight scenarios")
    frame = pd.DataFrame([{
        "Policy": POLICIES[row["policy"]], "Mean Simulated revenue PKR": row["mean_revenue"],
        "Simulated revenue SD PKR": row["std_revenue"], "Mean Simulated load %": 100 * row["mean_load_factor"],
    } for row in variants[0]["policies"]])
    st.dataframe(frame, hide_index=True)
    with st.expander("Simulated sensitivity results"):
        for variant in variants:
            st.write(f"**Simulated {variant['label']}** · {POLICIES[variant['winner']]}")


def model_panel(info: dict, metadata: dict) -> None:
    """Explain model freshness, holdout accuracy and simulated assumptions."""
    st.subheader("Fare model and data", help="Shows the archive fingerprint and the approved training model. A different fingerprint means the model is stale.")
    st.write(f"**Model version** {info['model_version'] or 'Unavailable'}")
    st.write(f"**Served rule** {POLICIES.get(metadata.get('current_policy', '').removeprefix('baseline:'), 'Unavailable')}")
    st.caption("Observed fares are public listings. Lead time, calendar date, and scrape coverage remain intertwined.")
    with st.expander("Fare-model holdout metrics"):
        metrics = metadata.get("metrics", [])
        if metrics:
            st.dataframe(pd.DataFrame(metrics).rename(columns={"mae_pkr": "MAE PKR", "rmse_pkr": "RMSE PKR"}), hide_index=True)
        else:
            st.info("Model metrics are unavailable.")
    with st.container(border=True, key="simulation_assumptions"):
        st.subheader("Simulated demand assumptions", help="All parameters are hypothetical. No real DCS loads calibrated them.")
        st.write("Simulated rivals follow the fare model plus seeded noise. The horizon starts at the latest eligible observed snapshot.")
        assumptions = metadata.get("simulator", {}).get("assumptions", {})
        for key, value in assumptions.items():
            display = str(value) if not isinstance(value, dict) else ", ".join(f"{name}: {amount}" for name, amount in value.items()) or "None"
            st.write(f"**Simulated {key.replace('_', ' ')}** · {display}")


def main() -> None:
    """Render the selected tab and share one flight selection across views."""
    st.set_page_config(page_title="Airlinify · Revenue pricing", layout="wide")
    if "selected_flight" not in st.session_state:
        st.session_state.selected_flight = None
    st.sidebar.title("Pricing desk")
    analyst = st.sidebar.text_input("Analyst name", max_chars=100, help="Stored with your local decision entries.").strip()
    st.sidebar.subheader("Data status", help="Processed snapshot counts and model freshness for the current archive.")
    reload = st.sidebar.button("Reload data", help="Re-read the processed fare table and refresh the views.")
    try:
        info = api("/data-info", {"reload": "true"} if reload else None)
        if reload:
            read_cached.clear()
            advice_for_day.clear()
        revision = f"{info['data_hash']}:{info['model_version']}"
        catalog = read_cached("/routes", {}, revision)
        metadata = api("/model-info") if info["model_version"] else {}
    except ApiError as error:
        st.error(str(error))
        st.stop()
    st.sidebar.caption(f"Data last refreshed · {info['last_refreshed'][:16].replace('T', ' ')} UTC")
    st.sidebar.metric("Scrape days", info["scrape_days"], help="Number of distinct dates with observed scrape timestamps.")
    st.sidebar.metric("Rows", f"{info['rows']:,}", help="Processed observations, including missing listed prices.")
    if info["model_stale"]:
        st.sidebar.warning("The fare model is out of date.")
    st.sidebar.caption("To ingest raw files and retrain, run")
    st.sidebar.code(r".venv\Scripts\python.exe scripts\refresh_data.py --retrain", language=None)

    title, badge = st.columns([4, 1])
    title.title("Airlinify · Pricing workspace", help="Advisory fare review and public market comparison for one client airline.")
    badge.button("Demand is simulated", on_click=jump, args=("Model & Data", "simulation_assumptions"),
                 help="Open the list of hypothetical demand assumptions.")
    with st.expander("How to use this dashboard"):
        st.markdown(
            "1. Choose a route and departure date.\n"
            "2. Filter Market Fares and select a client row to open its recommendation.\n"
            "3. Enter your analyst name, then apply, override, or decline the price.\n"
            "4. Use the decision log to review revisions or export them.\n"
            "5. Inspect Simulated outcomes and data freshness in their tabs."
        )
    routes = {f"{row['origin']} → {row['destination']}": row for row in catalog["routes"]}
    if not routes:
        st.info("No routes have listed fares.")
        st.stop()
    a, b, c = st.columns([1, 1, 1])

    def reset_selection():
        st.session_state.selected_flight = None
        st.session_state.decision_mode = None

    label = a.selectbox("Route", list(routes), on_change=reset_selection)
    config = routes[label]
    earliest, latest = date.fromisoformat(config["start_date"]), date.fromisoformat(config["end_date"])
    demo_day = date(2026, 12, 5)
    selected_day = b.date_input("Departure date", value=demo_day if earliest <= demo_day <= latest else latest,
                                min_value=earliest, max_value=latest, key=f"day_{label}", on_change=reset_selection)
    client = catalog["client_airline"]
    c.caption(f"Client airline **{client}** · Last observed {config['last_scrape_time'][:16].replace('T', ' ')} PKT")
    if message := st.session_state.pop("feedback", None):
        st.success(message)
    route = {key: config[key] for key in ("origin", "destination")}
    if selected_day is None:
        st.info("Choose a departure date.")
        st.stop()
    day = selected_day.isoformat()
    tabs = st.tabs(TABS, key="pricing_tab", on_change="rerun")
    for tab, name in zip(tabs, TABS, strict=True):
        if not tab.open:
            continue
        with tab:
            try:
                if name == "Model & Data":
                    model_panel(info, metadata)
                    continue
                with st.spinner("Loading market fares…"):
                    market = read_cached("/market-prices", {**route, "date": day}, revision)
                if name == "Overview":
                    overview_panel(market, client, route, day, revision)
                elif name == "Market Fares":
                    market_panel(market, client)
                else:
                    with st.spinner("Preparing client recommendations…"):
                        own = [row for row in market if row["airline"] == client]
                        advice, errors = advice_for_day(route, day, own, revision)
                    if errors:
                        st.warning("\n\n".join(errors))
                    if name == "Recommendations":
                        entries = api("/decisions")
                        recommendations_panel(advice, market, client, entries, catalog["bulk_change_threshold_pct"], analyst)
                    else:
                        simulation_panel(advice, metadata)
            except ApiError as error:
                st.warning(str(error))
                if name == "Recommendations":
                    try:
                        decision_history(api("/decisions"))
                    except ApiError as history_error:
                        st.error(str(history_error))
    scroll_to_anchor()


if __name__ == "__main__":
    main()
