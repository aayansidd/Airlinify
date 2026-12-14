"""Run the local PIA pricing review workspace against the v2 API."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
import sys

import httpx
import pandas as pd
import streamlit as st
from streamlit.errors import StreamlitAPIException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.audit.export import (
    HISTORY_TOOLTIP, NOT_APPLICABLE, csv_bytes, decision_frame, display_frame, excel_bytes, fare_label,
)
from src.pricing.audit.log import REJECT_REASONS
from src.pricing.data.loads import SOURCE_LABELS
from src.pricing.recommend.behaviour import DAYS, POSITIONS, compact_grid
from src.pricing.rl.policy import POLICY_LABELS
from src.pricing.sim.scenarios import DEFAULT_SCENARIO, SCENARIO_LABELS, SimulationScenario
from src.predict import PAKISTAN_TIME

API = os.environ.get("AIRLINIFY_API_URL", "http://127.0.0.1:8010")
TABS = ["Overview", "Market Fares", "Recommendations", "Simulation", "Model & Data"]
DECISION_FILTERS = ["All decisions", "Accepted", "Edited", "Declined", "Undone"]
STATUSES = {"pending": "Pending", "accepted": "Accepted", "edited": "Edited", "rejected": "Declined"}
STATUS_COLORS = {"Pending": "orange", "Accepted": "green", "Edited": "blue", "Declined": "red"}
FLAGS = {"over": "Over market", "under": "Under market", "in_line": "In line", "unbenchmarked": "No rival benchmark"}
LOAD_LABELS = SOURCE_LABELS
PACE_LABELS = {"ahead": "Ahead", "on_pace": "On pace", "behind": "Behind"}
LOAD_HELP = "Seat factor, also called load factor, is seats sold divided by capacity. DCS and Manual readings override Simulated estimates."
PACE_HELP = "Pace compares the current seat factor with the assumed booking curve at this time. Ahead and Behind mean the gap exceeds the configured threshold."
SCENARIO_HELP = "Explore repeatable assumptions about flight demand and booking shocks. DCS and Manual readings take priority."
ASSUMPTION_GUIDE = {
    "capacity": ("Default seats", "Seats available at the start of a Simulated booking window."),
    "capacity_by_airline": ("Seats by airline", "Replaces the default capacity for a carrier."),
    "capacity_by_flight": ("Seats by flight", "Replaces the airline or default capacity for a particular flight."),
    "daily_arrival_rate": ("Starting arrivals per day", "Average number of Simulated shoppers at the start of the window."),
    "urgency": ("Urgency per day", "As days pass, increases both the average shopper count and the chance each shopper buys."),
    "weekend_arrival_multiplier": ("Weekend arrivals multiplier", "Applies to shopper counts on Saturdays and Sundays."),
    "price_sensitivity": ("Price sensitivity", "Stronger sensitivity means fewer purchases above the rival median and more below it."),
    "leisure_sensitivity_multiplier": ("Weekend departure sensitivity multiplier", "Increases the price response for flights departing on weekends."),
    "competitor_behavior": ("Rival price assumption", "Each Simulated rival fare starts from the fare model's estimate and adds random noise."),
    "competitor_noise_std": ("Rival price noise", "Typical size of the random price movement as a share of the estimated fare."),
    "seed": ("Random seed", "Repeating the experiment with this seed reproduces the same Simulated draws."),
    "purchase_intercept": ("Starting purchase log-odds", "The Phase 6.5 value of −0.60 gives about a 35% chance of purchase at the rival median before urgency."),
    "evaluation_scenarios": ("Phase 5 episodes", "Number of Simulated flights for each fixed-quote rule."),
    "comparison_scenarios": ("Per-flight runs", "Number of matched Simulated booking paths for the current and advisory fares."),
    "sensitivity_change": ("Sensitivity test change", "The study decreases and increases price sensitivity by this percentage."),
    "fallback_rival_count": ("Minimum rival count", "Smallest number of Simulated rivals used when drawing the market reference."),
}


class ApiError(Exception):
    """A request failed and can be retried from the dashboard."""


@st.cache_resource
def _client() -> httpx.Client:
    return httpx.Client(base_url=API, trust_env=False)


def api(path: str, params: dict | None = None, body: dict | None = None, *, timeout: float = 12,
        client: httpx.Client | None = None):
    """Send a local API request and surface readable backend messages."""
    try:
        response = (client or _client()).request("POST" if body is not None else "GET", path, params=params, json=body,
                                     timeout=httpx.Timeout(timeout, connect=5))
        result = response.json()
    except httpx.TimeoutException as error:
        raise ApiError("The local pricing API took too long to respond.") from error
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
def advice_for_day(route: dict, day: str, rows: list[dict], revision: str, scenario: SimulationScenario):
    """Prepare the selected day's client recommendations once per data revision.

    Requests run a few at a time so the first visit to a date does not wait on each flight in turn.
    """
    http = _client()

    def quote(row: dict):
        body = {**route, **{key: row[key] for key in ("airline", "flight_code", "departure_dt", "fare_class")}, "simulation_scenario": scenario}
        try:
            return {**row, **api("/recommend", body=body, client=http)}, None
        except ApiError as error:
            return None, f"{row['flight_code']} · {row['fare_class']} · {error}"

    advice, errors = [], []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result, error in pool.map(quote, rows):
            if error:
                errors.append(error)
            else:
                advice.append(result)
    return advice, errors


def money(value) -> str:
    """Format a PKR amount while representing missing amounts explicitly."""
    return f"PKR {value:,.0f}" if value is not None else "—"


def policy_label(value: str) -> str:
    """Translate policy codes returned by the API into analyst-facing names."""
    return POLICY_LABELS.get(value.split(":")[-1], "Unavailable")


def load_label(load: dict) -> str:
    """Present the source and, for estimates, the associated scenario."""
    source = LOAD_LABELS[load["source"]]
    return f"{source} · {load['simulation_scenario_label']}" if load["is_simulated"] else source


def scenario_picker(container, key: str, peer: str) -> None:
    """Synchronize both selectors with the workspace's active scenario."""
    st.session_state.setdefault(key, st.session_state.active_scenario)

    def sync():
        scenario = st.session_state[key]
        st.session_state.active_scenario = scenario
        st.session_state[peer] = scenario
        st.session_state.decision_mode = None

    container.selectbox("Simulation scenario", list(SCENARIO_LABELS), format_func=SCENARIO_LABELS.__getitem__,
                        key=key, help=SCENARIO_HELP, on_change=sync, persist_state="page")



def row_key(row: dict) -> tuple[str, str]:
    """Identify a fare option within the active route by its stable flight ID and class."""
    return row["flight_id"], row["fare_class"]


def jump(tab: str, anchor: str | None = None) -> None:
    """Open a workspace view and optionally scroll to the requested section."""
    st.session_state.pricing_tab = tab
    st.session_state.jump_anchor = anchor


def jump_out(tab: str, anchor: str | None = None) -> None:
    """Leave the review fragment for another tab, which needs a full workspace rerun."""
    jump(tab, anchor)
    st.session_state.full_rerun = True


def scroll_to_anchor() -> None:
    """Scroll only to one of the workspace's known section containers."""
    anchor = st.session_state.pop("jump_anchor", None)
    if anchor in {"recommendation_detail", "review_controls", "simulation_assumptions", "market_table", "override_form", "decision_history"}:
        # Scroll only when the section is out of view, so clicking a row beside the detail panel
        # does not jolt the page.
        st.html(
            f"<script>setTimeout(() => {{const el = document.querySelector('.st-key-{anchor}'); "
            "if (!el) return; const r = el.getBoundingClientRect(); "
            "if (r.top < 0 || r.top > window.innerHeight * 0.6) el.scrollIntoView({behavior:'smooth',block:'start'});}, 150)</script>",
            unsafe_allow_javascript=True,
        )


def request_data_reload() -> None:
    """Request a raw-data import on the next render."""
    st.session_state.reload_data = True


def model_freshness(info: dict) -> str:
    """Describe whether the raw inputs and the trained model are up to date."""
    if info["pending_raw_files"] or (info["model_version"] and info["model_stale"]):
        return "Needs retraining"
    return "Fresh" if info["model_version"] else "Unavailable"


@st.fragment(run_every="5s")
def watch_data_freshness(info: dict, scenario_params: dict) -> None:
    """Refresh the workspace if local files or the served model change."""
    try:
        current = api("/data-info", scenario_params, timeout=5)
    except ApiError:
        return
    fields = ("pending_raw_files", "data_hash", "model_version", "model_stale", "last_refreshed", "policy_version", "policy_study_current")
    if any(current[field] != info[field] for field in fields):
        st.rerun()


def render_table(rows: list[dict], labels: pd.DataFrame, name: str, client: str) -> None:
    """Link native Streamlit row selection across both pricing tables."""
    if not rows:
        st.info("No matching fare options.")
        return
    selected = st.session_state.selected_flight
    keys = [row_key(row) for row in rows]
    # Keep the table mounted while the analyst clicks rows in it. Only remount when the shared
    # selection changed somewhere else, so the highlighted row stays in sync without flicker.
    synced = st.session_state.setdefault("table_sync", {})
    shown, generation = synced.get(name, (None, 0))
    if shown != selected:
        generation += 1
        synced[name] = (selected, generation)
    key = f"{name}_{hash(tuple(keys))}_{generation}"
    selected_rows = [keys.index(selected)] if selected in keys else []
    formats = {column: "{:,.0f}" for column in labels if column.endswith("(PKR)")}
    formats.update({column: "{:+.1f}%" for column in labels if column.endswith("(%)")})
    # Streamlit shows a missing number as "None" whatever na_rep says, so columns with gaps become text.
    labels = labels.copy()
    for column in [name for name in formats if labels[name].isna().any()]:
        template = formats.pop(column)
        labels[column] = labels[column].map(lambda value, template=template: NOT_APPLICABLE if pd.isna(value) else template.format(value))
    styler = labels.style.format(formats, na_rep=NOT_APPLICABLE).apply(
        lambda row: ["background-color: #214237"] * len(row) if rows[row.name]["airline"] == client else [""] * len(row),
        axis=1,
    )
    columns = {}
    if name == "advice":
        backgrounds = {"DCS": "#15506a", "Manual": "#343c72", "Simulated": "#5c4325", "Ahead": "#1d5846", "On pace": "#34465a", "Behind": "#684333"}
        styler = styler.map(lambda value: f"background-color: {backgrounds.get(value.split(' · ')[0], '#34465a')}; color: #f4f7fa", subset=["Load source", "Pace"])
        columns = {
            "Seat factor": st.column_config.NumberColumn(format="percent", help=LOAD_HELP),
            "Load source": st.column_config.TextColumn(help="DCS is imported actual load. Manual comes from the analyst. Simulated is an estimate."),
            "Expected seat factor": st.column_config.NumberColumn(format="percent", help="Assumed share of seats normally booked at this lead time."),
            "Pace": st.column_config.TextColumn(help=PACE_HELP),
        }

    def select() -> None:
        selected_indexes = st.session_state[key]["selection"]["rows"]
        if not selected_indexes:
            return
        row = rows[selected_indexes[0]]
        st.session_state.selected_flight = row_key(row)
        st.session_state.table_sync[name] = (row_key(row), generation)
        st.session_state.decision_mode = None
        if row["airline"] == client:
            jump("Recommendations", "recommendation_detail")

    st.dataframe(
        styler, key=key, hide_index=True, selection_mode="single-row", on_select=select,
        selection_default={"selection": {"rows": selected_rows}},
        column_config=columns,
        height=min(395, 44 + 36 * len(rows)),
    )


def market_panel(rows: list[dict], client: str) -> None:
    """Filter and select public market fares."""
    st.subheader("Market fares", help="Latest priced public listing for each flight and baggage class. Client rows are shaded.")
    with st.expander("Market fare filters and listings", expanded=True, key="market_table", on_change="rerun"):
        a, b, c = st.columns(3)
        carriers = sorted({row["airline"] for row in rows})
        tiers = sorted({row["fare_class"] for row in rows})
        airline = a.selectbox("Airline", ["All airlines", *carriers])
        tier = b.selectbox("Baggage", ["All classes", *tiers], format_func=fare_label)
        band = c.selectbox("Departure time band", ["All times", "Night", "Morning", "Afternoon", "Evening"])
        client_only = st.toggle("Client flights only")
        st.caption(f"Select a shaded {client} row to open its recommendation. Click a column heading to sort.")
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
            "Departure (PKT)": row["departure_dt"][11:16], "Listed fare (PKR)": row["price_pkr"],
            "Observed (PKT)": row["scrape_ts"][:16].replace("T", " "),
        } for row in shown])
        st.caption(f"{len(shown):,} of {len(rows):,} listed fare options")
        render_table(shown, frame, "market", client)
        selected = next((row for row in rows if row_key(row) == st.session_state.selected_flight), None)
        if selected and selected["airline"] != client:
            st.info(f"{selected['flight_code']} is a rival flight. Recommendations serve {client} flights.")
        elif selected and selection not in {row_key(row) for row in shown}:
            st.info(f"The selected fare for {selected['flight_code']} is outside the current filters.")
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
    st.session_state.review_feedback = f"Saved {STATUSES[decision].lower()} for {row['flight_code']}."
    rerun_review()


def rerun_review() -> None:
    """Redraw only the review workspace after a decision, falling back to a full rerun."""
    try:
        st.rerun(scope="fragment")
    except StreamlitAPIException:
        st.rerun()


def booking_curve(row: dict, route: dict, revision: str) -> None:
    """Plot dated seat-factor readings against the assumed booking curve."""
    try:
        scenario = row["simulated_bookings"]["simulation_scenario"]
        series = read_cached("/load", {**route, "flight_id": row["flight_id"], "simulation_scenario": scenario}, revision)
    except ApiError as error:
        st.warning(str(error))
        return
    points = [{"Days out": int(days), "Seat factor": value, "Source": "Expected (assumption)", "Observed PKT": None}
              for days, value in series["expected_curve"].items()]
    points.extend({"Days out": item["days_to_departure"], "Seat factor": item["value"], "Source": load_label(item),
                   "Observed PKT": item["as_of_ts"][:16].replace("T", " ")} for item in series["history"]
                  if item["value"] is not None and (not item["is_simulated"] or item["simulation_scenario"] == scenario))
    st.vega_lite_chart(pd.DataFrame(points), {
        "height": 180, "background": "transparent", "encoding": {
            "x": {"field": "Days out", "type": "quantitative", "scale": {"reverse": True}},
            "y": {"field": "Seat factor", "type": "quantitative", "axis": {"format": ".0%"}, "scale": {"domain": [0, 1]}},
            "color": {"field": "Source", "type": "nominal", "scale": {"domain": ["Expected (assumption)", "DCS", "Manual", f"Simulated · {SCENARIO_LABELS[scenario]}"],
                      "range": ["#8aa8c2", "#79e5b8", "#afadff", "#f3b975"]}, "legend": {"orient": "bottom", "title": None}},
            "tooltip": [{"field": "Source"}, {"field": "Days out", "type": "quantitative", "format": ".1f"},
                        {"field": "Seat factor", "type": "quantitative", "format": ".1%"}, {"field": "Observed PKT"}],
        }, "layer": [{"transform": [{"filter": "datum.Source === 'Expected (assumption)'"}], "mark": {"type": "line", "strokeDash": [6, 3]}},
                     {"transform": [{"filter": "datum.Source !== 'Expected (assumption)'"}], "mark": {"type": "point", "filled": True, "size": 90}}],
    })


def update_load(row: dict, route: dict, analyst: str) -> None:
    """Capture a real reading, save it, and refresh all fare options on the flight."""
    with st.expander("Update actual load", key="actual_load_expander", on_change="rerun"):
        method = st.radio("Reading format", ["Seats sold", "Seat factor (%)"], horizontal=True, key=f"load_format_{row['flight_id']}")
        with st.form(f"load_{row['flight_id']}"):
            if method == "Seats sold":
                sold = st.number_input("Actual seats sold", min_value=0, value=None, step=1)
                capacity = st.number_input("Aircraft capacity", min_value=1, value=None, step=1)
                fields = {"seats_sold": sold, "capacity": capacity}
                ready = sold is not None and capacity is not None
            else:
                fraction = st.number_input("Actual seat factor (%)", min_value=0.0, max_value=100.0, value=None, step=.1)
                capacity = st.number_input("Aircraft capacity (optional)", min_value=1, value=None, step=1)
                fields = {"seat_factor": fraction / 100 if fraction is not None else None, "capacity": capacity}
                ready = fraction is not None
            note = st.text_input("Load note (optional)", max_chars=500)
            if st.form_submit_button("Save actual load", disabled=not analyst):
                if not ready:
                    st.error("Enter a complete load reading.")
                    return
                try:
                    api("/load", body={**route, "flight_id": row["flight_id"], "analyst": analyst, "note": note or None, **fields})
                except ApiError as error:
                    st.error(str(error))
                else:
                    st.session_state.feedback = f"Saved Manual load for {row['flight_code']}. The quote was recalculated."
                    advice_for_day.clear()
                    read_cached.clear()
                    st.rerun()
        if not analyst:
            st.caption("Enter your analyst name above to record an actual load.")


def final_price(row: dict, entry: dict | None) -> int | None:
    """Return the fare the analyst settled on, or None while the option is pending."""
    if entry is None or entry["decision"] == "pending":
        return None
    return row["current_price"] if entry["decision"] == "rejected" else entry["final_price"]


def decision_detail(row: dict, status: str, analyst: str, route: dict, revision: str, entry: dict | None = None) -> None:
    """Present the pricing effect, then record apply, override, decline, or undo."""
    with st.container(border=True, key="recommendation_detail"):
        st.subheader(f"{row['flight_code']} · {fare_label(row['fare_class'])}", help="The selected client fare option and its review controls.")
        if st.session_state.get("jump_anchor") == "recommendation_detail":
            scroll_to_anchor()
        st.badge(status, color=STATUS_COLORS[status])
        st.caption(f"Departs {row['departure_dt'][11:16]} PKT · {FLAGS[row['flag']]}")
        st.markdown(f"{money(row['current_price'])} → **{money(row['recommended_price'])}** ({row['change_pct']:+.1f}%)")
        decided = final_price(row, entry)
        if decided is not None:
            when = entry["decided_at"][:16].replace("T", " ")
            lines = [f"**Final price · {money(decided)}** ({signed_comparison(decided, row['current_price'])} vs current)"]
            if entry["decision"] == "edited":
                lines.append(f"Overrides the recommendation by {signed_comparison(decided, row['recommended_price'])}")
            elif entry["decision"] == "rejected":
                lines.append(f"Declined · current fare kept · {entry.get('reason') or 'No reason'}")
            lines.append(f"{STATUSES[entry['decision']]} by {entry['analyst']} · {when} UTC")
            if entry.get("note"):
                lines.append(f"Note · {entry['note']}")
            st.success("  \n".join(lines))
        low, high = row["guardrails"]["floor"], row["guardrails"]["ceiling"]
        st.caption(f"Allowed price range · {money(low)} to {money(high)} · {policy_label(row['policy_used'])}")
        load = row["seat_factor"]
        source = load_label(load)
        st.badge(f"{source} · {load['value']:.0%} seat factor · {PACE_LABELS[load['pace']]}",
                 color="orange" if load["is_simulated"] else "blue", help=LOAD_HELP)
        inferred = "estimated " if load["seats_sold_is_estimated"] else ""
        prefix = f"{source} · " if load["is_simulated"] else ""
        st.caption(f"{prefix}{load['seats_sold']} {inferred}seats sold · {load['seats_remaining']} remaining · {load['capacity']} capacity ({load['capacity_source'].replace('_', ' ')})")
        st.caption(f"Load as of {load['as_of_ts'][:16].replace('T', ' ')} PKT")
        if load["scraper_seats_left"] is not None:
            st.caption(f"Scraper hint · {load['scraper_seats_left']} shown on the booking site. Booking sites can cap this display.")
        st.write(row["seat_factor_explanation"])
        if row["policy_used"] != "baseline:seat_factor":
            st.caption(f"Seat-factor rule comparison · {money(row['seat_factor_alternative']['price'])}")
        if row["explanation"]:
            st.write(row["explanation"][0])
        if len(row["explanation"]) > 1:
            with st.expander("More about this price"):
                for reason in row["explanation"][1:]:
                    st.write(reason)
        if not analyst:
            st.button("Enter analyst name to record a decision", type="tertiary", on_click=jump,
                      args=("Recommendations", "review_controls"))
        if st.button("Apply recommendation", type="primary", disabled=not analyst, key="apply_decision", width="stretch"):
            save_decision(row, analyst, "accepted")
        override, decline = st.columns(2)
        if override.button("Override price", disabled=not analyst, width="stretch"):
            st.session_state.decision_mode = "edited"
            st.session_state.jump_anchor = "override_form"
        if decline.button("Decline", disabled=not analyst, width="stretch"):
            st.session_state.decision_mode = "rejected"
        if status != "Pending" and st.button("Undo decision", disabled=not analyst, type="tertiary"):
            save_decision(row, analyst, "pending")
        mode = st.session_state.get("decision_mode")
        if mode == "edited":
            with st.container(border=True, key="override_form"):
                st.markdown("**Set your own final price**")
                start = decided if entry and entry["decision"] == "edited" else row["recommended_price"]
                price = int(st.number_input("Final price (PKR)", min_value=1, value=start, step=100,
                                            key=f"override_{row['recommendation_id']}",
                                            help="Press Enter or click outside the box to update the preview."))
                in_bounds = low <= price <= high
                st.markdown(f"{money(row['current_price'])} → **{money(price)}** · "
                            f"{signed_comparison(price, row['current_price'])} vs current")
                st.write(f"Versus recommendation **{signed_comparison(price, row['recommended_price'])}**")
                st.write(f"Versus market median **{signed_comparison(price, row['competitor_snapshot']['median'])}**")
                st.write(f"Versus lowest rival **{signed_comparison(price, row['competitor_snapshot']['lowest'])}**")
                if not in_bounds:
                    st.error(f"Enter a price from {money(low)} to {money(high)}.")
                note = st.text_input("Why this price? (optional)", max_chars=500, key=f"override_note_{row['recommendation_id']}",
                                     placeholder="For example, competitor promo or route event")
                save, cancel = st.columns(2)
                if save.button("Save override", type="primary", disabled=not analyst or not in_bounds, width="stretch"):
                    save_decision(row, analyst, "edited", final_price=price, note=note.strip() or None)
                if cancel.button("Cancel", width="stretch", key="cancel_override"):
                    st.session_state.decision_mode = None
                    rerun_review()
            if st.session_state.get("jump_anchor") == "override_form":
                scroll_to_anchor()
        elif mode == "rejected":
            reason = st.selectbox("Decline reason", REJECT_REASONS, index=None, placeholder="Choose a reason")
            note = st.text_area("Optional note", max_chars=500)
            if st.button("Confirm decline", disabled=not analyst or not reason):
                save_decision(row, analyst, "rejected", reason=reason, note=note.strip() or None)
        st.button("Find in Market Fares", type="tertiary", on_click=jump_out, args=("Market Fares", "market_table"))
        update_load(row, route, analyst)
        st.subheader("Booking curve", help=f"{LOAD_HELP} {PACE_HELP}")
        booking_curve(row, route, revision)


def decision_history(entries: list[dict], client: str) -> None:
    """Show and export the append-only analyst log, newest record first."""
    with st.container(key="decision_history"):
        st.subheader("Decision history", help=HISTORY_TOOLTIP)
        st.caption("Every accept, override, decline and undo is saved as its own record. "
                   "Filter the table, then export it as CSV or Excel.")
        everything = decision_frame(entries)
        filter_column, csv_column, excel_column = st.columns([2, 1, 1], vertical_alignment="bottom")
        choice = filter_column.selectbox("Show decisions", DECISION_FILTERS)
        frame = everything if choice == "All decisions" else everything[everything["Decision"] == choice]
        stem = f"airlinify-decision-history-{client.lower().replace(' ', '-')}-{datetime.now(PAKISTAN_TIME):%Y-%m-%d}"
        csv_column.download_button("Export decision history CSV", csv_bytes(frame), f"{stem}.csv", "text/csv",
                                   disabled=frame.empty, on_click="ignore", width="stretch")
        excel_column.download_button("Export as Excel (.xlsx)", excel_bytes(frame), f"{stem}.xlsx",
                                     "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                     disabled=frame.empty, on_click="ignore", width="stretch")
        if everything.empty:
            st.info("No decisions recorded yet. Accept, override or decline a fare in the review queue above "
                    "and the record will appear here.")
            return
        if frame.empty:
            st.info(f"No {choice.lower()} decisions yet. Choose All decisions to see every record.")
            return
        st.caption(f"{len(frame):,} of {len(everything):,} records across all departure dates. "
                   f"{int((everything['Status'] == 'Current').sum()):,} current. Replaced records are greyed out.")
        styler = display_frame(frame).style.apply(
            lambda row: ["color: #8b97a4"] * len(row) if row["Status"] == "Replaced" else [""] * len(row), axis=1)
        st.dataframe(styler, hide_index=True, height=min(440, 44 + 36 * len(frame)),
                     column_config={"Replaces decision ID": st.column_config.Column(help=HISTORY_TOOLTIP)})

@st.dialog("Accept all pending recommendations", width="large")
def accept_all_dialog(pending: list[dict], analyst: str) -> None:
    """Summarize every pending advisory price and apply them in one confirmed batch."""
    moves = {action: sum(row["action"] == action for row in pending) for action in ("increase", "decrease", "hold")}
    current = sum(row["current_price"] for row in pending)
    recommended = sum(row["recommended_price"] for row in pending)
    st.write(f"This applies the guardrailed advisory price to **{len(pending)} pending fare options**. "
             "Already reviewed options are left as they are. Each decision is logged and can be undone individually.")
    a, b, c, d = st.columns(4)
    a.metric("Increases", moves["increase"], border=True)
    b.metric("Decreases", moves["decrease"], border=True)
    c.metric("Holds", moves["hold"], border=True)
    d.metric("Fare total change", f"{(recommended / current - 1):+.1%}" if current else "—", border=True,
             help="Sum of advisory prices against the sum of current prices across these options. Not a revenue estimate.")
    st.dataframe(pd.DataFrame([{
        "Flight": row["flight_code"], "Departure PKT": row["departure_dt"][11:16], "Baggage": fare_label(row["fare_class"]),
        "Current PKR": row["current_price"], "Recommended PKR": row["recommended_price"], "Change %": row["change_pct"],
    } for row in sorted(pending, key=lambda item: abs(item["change_pct"]), reverse=True)]), hide_index=True,
        height=min(300, 44 + 36 * len(pending)),
        column_config={"Change %": st.column_config.NumberColumn(format="%+.1f%%"),
                       "Current PKR": st.column_config.NumberColumn(format="localized"),
                       "Recommended PKR": st.column_config.NumberColumn(format="localized")})
    confirmed = st.checkbox(f"I have reviewed these and want to accept all {len(pending)} prices", key="accept_all_confirm")
    left, right = st.columns(2)
    if left.button("Cancel", width="stretch"):
        st.rerun()
    if right.button(f"Accept {len(pending)} recommendations", type="primary", width="stretch", disabled=not confirmed):
        try:
            with st.spinner("Recording decisions…"):
                applied = api("/decisions/bulk", body={"recommendation_ids": [row["recommendation_id"] for row in pending],
                                                       "analyst": analyst, "confirmed": True, "scope": "all_pending"})
        except ApiError as error:
            st.error(str(error))
            return
        st.session_state.decision_mode = None
        st.session_state.review_feedback = f"Accepted {len(applied)} recommendations."
        st.rerun()


@st.fragment
def recommendations_panel(
    advice: list[dict], market: list[dict], client: str, threshold: float, route: dict, revision: str
) -> None:
    """Review pending and decided client fare options.

    Runs as a fragment: selecting rows, typing a name, or recording a decision redraws only this
    panel instead of the whole workspace.
    """
    if st.session_state.pop("full_rerun", False):
        st.rerun()
    try:
        entries = api("/decisions")
    except ApiError as error:
        st.warning(str(error))
        return
    if message := st.session_state.pop("review_feedback", None):
        st.success(message)
    latest_entries = {entry["recommendation_id"]: entry for entry in reversed(entries)}
    latest = {key: entry["decision"] for key, entry in latest_entries.items()}
    statuses = {row["recommendation_id"]: STATUSES[latest.get(row["recommendation_id"], "pending")] for row in advice}
    finals = {row["recommendation_id"]: final_price(row, latest_entries.get(row["recommendation_id"])) for row in advice}
    st.subheader("Advisory recommendations", help="Compare the current public client fare with the guardrailed advisory quote. Decisions are recorded locally.")
    if not advice:
        st.info("No client recommendations for this date.")
        decision_history(entries, client)
        return
    reviewed = sum(status != "Pending" for status in statuses.values())
    with st.container(border=True, key="review_controls"):
        progress, identity = st.columns([1, 2], vertical_alignment="center")
        progress.metric("Review progress", f"{reviewed} of {len(advice)} reviewed",
                        help="Accepted, edited, and declined fare options count as reviewed. Undo returns an option to pending.")
        identity.progress(reviewed / len(advice))
        changing = sum(finals[key] is not None and finals[key] != item["current_price"]
                       for item in advice for key in [item["recommendation_id"]])
        keeping = sum(finals[key] == item["current_price"] for item in advice for key in [item["recommendation_id"]])
        progress.caption(f"Final prices · {changing} changing · {keeping} keep current · {len(advice) - reviewed} pending",
                         help="Final price is what the analyst decided: the recommendation if accepted, the analyst's price "
                              "if overridden, or the current fare if declined.")

        analyst = identity.text_input("Analyst name", max_chars=100, key="analyst_input", placeholder="Enter your name to record decisions",
                                      persist_state="page",
                                      help="Stored with each local decision. Browsing and exports are available without a name.").strip()
        pending = [item for item in advice if statuses[item["recommendation_id"]] == "Pending"]
        if st.button(f"Accept all pending · {len(pending)}", type="primary", disabled=not (pending and analyst),
                     key="accept_all_pending", icon=":material/done_all:",
                     help="Review a summary, then accept every pending guardrailed price in one step." if analyst
                     else "Enter your analyst name to accept recommendations."):
            accept_all_dialog(pending, analyst)
    frame = pd.DataFrame([{
        "Flight": row["flight_code"], "Departure (PKT)": row["departure_dt"][11:16],
        "Baggage": fare_label(row["fare_class"]), "Status": statuses[row["recommendation_id"]],
        "Seat factor": round(row["seat_factor"]["value"], 4), "Load source": load_label(row["seat_factor"]),
        "Expected seat factor": round(row["seat_factor"]["expected_at_this_point"], 4), "Pace": PACE_LABELS[row["seat_factor"]["pace"]],
        "Current price (PKR)": row["current_price"], "Recommended price (PKR)": row["recommended_price"],
        "Recommended change (%)": row["change_pct"], "Final price (PKR)": finals[row["recommendation_id"]],
        "Final change vs current (%)": round(100 * (finals[row["recommendation_id"]] / row["current_price"] - 1), 2)
                                        if finals[row["recommendation_id"]] is not None and row["current_price"] else None,
        "Position": FLAGS[row["flag"]], "Action": row["action"],
    } for row in advice])
    pkr_columns = [column for column in frame if column.endswith("(PKR)")]
    frame[pkr_columns] = frame[pkr_columns].round().astype("Int64")
    selected = st.session_state.selected_flight
    row = next((item for item in advice if row_key(item) == selected), None)
    rival = next((item for item in market if row_key(item) == selected and item["airline"] != client), None)
    eligible = [
        item["recommendation_id"] for item in advice if statuses[item["recommendation_id"]] == "Pending"
        and item["guardrails"]["floor"] <= item["recommended_price"] <= item["guardrails"]["ceiling"]
        and (item["action"] == "hold" or
             100 * abs(item["recommended_price"] - item["current_price"]) <= threshold * item["current_price"])
    ]
    with st.container(key="review_workspace"):
        queue, detail = st.columns([3, 2], gap="medium")
        with queue:
            st.caption("Select a row to see the suggested price, its rationale, and your review options.")
            render_table(advice, frame, "advice", client)
            st.download_button("Export recommendations CSV", csv_bytes(frame),
                               f"airlinify-recommendations-{route['origin']}-{route['destination']}-departing-{advice[0]['departure_dt'][:10]}.csv",
                               "text/csv", on_click="ignore")
            with st.expander(f"Bulk review · {len(eligible)} eligible", key="bulk_review_expander", on_change="rerun"):
                st.write(f"Eligible options are pending, within guardrails, and hold their price or change it by at most {threshold:g}%.")
                confirmed = st.checkbox(f"Confirm applying all {len(eligible)} eligible prices", disabled=not eligible,
                                        key=f"confirm_{hash(tuple(eligible))}")
                if st.button("Apply eligible recommendations", disabled=not (eligible and analyst and confirmed)):
                    try:
                        applied = api("/decisions/bulk", body={"recommendation_ids": eligible, "analyst": analyst, "confirmed": True})
                    except ApiError as error:
                        st.error(str(error))
                    else:
                        st.session_state.review_feedback = f"Applied {len(applied)} recommendations."
                        rerun_review()
        with detail:
            if row:
                decision_detail(row, statuses[row["recommendation_id"]], analyst, route, revision,
                                latest_entries.get(row["recommendation_id"]))
            else:
                with st.container(border=True):
                    st.subheader("Fare details", help="Price change, guardrails and review actions for the selected option.")
                    if rival:
                        st.info(f"{rival['flight_code']} is a rival flight. Select a {client} fare to review a recommendation.")
                    else:
                        st.write("Select a fare in the review queue to get started.")
    decision_history(entries, client)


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
        format_func=lambda value: f"{choices[value]['flight_code']} · {choices[value]['departure_dt'][11:16]} · {fare_label(value[1])}",
        key=selected_widget,
        on_change=update,
    )
    return choices[option]


def overview_panel(market: list[dict], client: str, route: dict, day: str, revision: str, scenario: SimulationScenario) -> None:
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
    with st.container(key="market_metrics"):
        for column, (label, value, help_text) in zip(st.columns(5), metrics, strict=True):
            column.metric(label, value, help=help_text, border=True)

    own = [item for item in market if item["airline"] == client]
    if own:
        advice, _ = advice_for_day(route, day, own, revision, scenario)
        load_metrics(advice)

    with st.container(border=True, key="price_chart"):
        header, picker = st.columns([3, 2], vertical_alignment="center")
        header.subheader("Observed price history", help="Shows the selected client fare against the range of comparable public rivals. These are listed fares.")
        header.caption(f"{client} fare and the range of comparable public rival fares")
        with picker:
            row = select_client_option(own, "Client flight and baggage", "chart_option")
        if row:
            price_history(row, route, day, revision)
        else:
            st.info("No priced client flights are available for this date.")


def load_metrics(advice: list[dict]) -> None:
    """Summarize one load per client flight and mark mixed-source metrics."""
    flights = {row["flight_id"]: row["seat_factor"] for row in advice}
    if not flights:
        return
    values = list(flights.values())
    simulated = sum(value["is_simulated"] for value in values)
    st.subheader("Seat factor and booking pace", help=f"{LOAD_HELP} {PACE_HELP}")
    if simulated:
        scenario_label = next(value["simulation_scenario_label"] for value in values if value["is_simulated"])
        st.caption(f"{simulated} Simulated · {scenario_label} · {len(values) - simulated} actual flight readings")
    a, b, c = st.columns(3)
    label = "Average Simulated seat factor" if simulated == len(values) else "Average seat factor"
    a.metric(label, f"{sum(item['value'] for item in values) / len(values):.0%}", help=LOAD_HELP, border=True)
    b.metric("Flights ahead of pace", sum(item["pace"] == "ahead" for item in values), help=PACE_HELP, border=True)
    c.metric("Flights behind pace", sum(item["pace"] == "behind" for item in values), help=PACE_HELP, border=True)
    if simulated:
        for column in (a, b, c):
            column.caption(f"{'Simulated' if simulated == len(values) else 'Includes Simulated'} · {scenario_label}")


def price_history(row: dict, route: dict, day: str, revision: str) -> None:
    """Plot source observations for the selected client fare option."""
    history = read_cached("/price-history", {**route, "date": day, "flight_id": row["flight_id"], "fare_class": row["fare_class"]}, revision)
    frame = pd.DataFrame(history["points"])
    axis = history["axis"]
    x = {"field": axis, "type": "temporal" if axis == "scrape_date" else "quantitative",
         "title": "Scrape date" if axis == "scrape_date" else "Days to departure"}
    if axis == "scrape_date":
        x["axis"] = {"format": "%b %d", "tickCount": "day"}
    st.vega_lite_chart(frame, {
        "height": 270, "background": "transparent", "layer": [
            {"mark": {"type": "area", "opacity": 0.24, "color": "#76a9df"}, "encoding": {
                "x": x, "y": {"field": "rival_low", "type": "quantitative", "title": "Listed fare PKR", "scale": {"zero": False}},
                "y2": {"field": "rival_high"},
            }},
            {"mark": {"type": "line", "point": True, "color": "#79e5b8", "strokeWidth": 2.5}, "encoding": {
                "x": x, "y": {"field": "client_price", "type": "quantitative", "title": "Listed fare PKR", "scale": {"zero": False}},
                "tooltip": [x, *[{"field": field, "title": label, "type": "quantitative", "format": ",.0f"}
                                 for field, label in (("client_price", "Client fare PKR"), ("rival_low", "Rival low PKR"),
                                                      ("rival_high", "Rival high PKR"))]],
            }},
        ],
    })
    st.caption("Green line = client fare · Blue band = public rival range")


def flight_simulation(advice: list[dict]) -> dict | None:
    """Explain the fixed-price comparison for the selected flight and return that flight."""
    with st.container(border=True, key="sim_comparison"):
        st.subheader("Simulated revenue comparison", help="Compare two fixed fares for one flight. Each mean uses the same seeded arrivals, rival prices and purchase draws.")
        st.caption("Each fare is held through departure. Revenue counts new ticket receipts from the current reading onward, before expenses.")
        row = select_client_option(advice, "Flight and baggage for simulation", "sim_option")
        result = row.get("expected_revenue", {}) if row else {}
        if result.get("is_simulated") is not True or result["current"] is None or result["recommended"] is None:
            st.info("No Simulated revenue comparison is available for this selection.")
            return row
        current, recommended = result["current"], result["recommended"]
        gain = recommended - current
        a, b, c = st.columns(3)
        a.metric("Simulated current revenue", money(current), help="Average ticket receipts at the current listed price.")
        b.metric("Simulated advisory revenue", money(recommended), help="Average ticket receipts on the same draws at the advisory price.")
        c.metric("Simulated revenue change", f"PKR {gain:+,.0f}", delta=f"{gain / current:+.1%}" if current else None,
                 help="Advisory minus current Simulated revenue. Percent change divides that difference by current Simulated revenue.")
        bookings = row.get("simulated_bookings", {})
        if bookings.get("is_simulated") is True:
            scenario = bookings["simulation_scenario_label"]
            comparison = pd.DataFrame([
                {"Measure": "Quoted fare", "Current price": money(row["current_price"]), "Advisory price": money(row["recommended_price"])},
                {"Measure": "Mean Simulated new bookings", "Current price": f"{bookings['current']:.1f}", "Advisory price": f"{bookings['recommended']:.1f}"},
                {"Measure": f"Mean Simulated departure seat factor · {scenario}", "Current price": f"{bookings['current_departure_seat_factor']:.1%}",
                 "Advisory price": f"{bookings['recommended_departure_seat_factor']:.1%}"},
            ])
            st.dataframe(comparison, hide_index=True, height="auto")
            load = row["seat_factor"]
            st.caption(f"{bookings['scenarios']:,} Simulated runs per quote · {bookings['booking_window_days']:.1f} days remaining · "
                       f"Opening seat factor {load['value']:.0%} ({load_label(load)}). Departure seat factor includes opening seats and new bookings.")
    return row


def policy_table(rows: list[dict]) -> None:
    """Show comparable simulated policy outcomes and readable metric definitions."""
    frame = pd.DataFrame([{
        "Policy": policy_label(row["policy"]), "Mean Simulated revenue PKR": round(row["mean_revenue"]),
        "Simulated revenue SD PKR": round(row["std_revenue"]), "Mean Simulated seat factor %": 100 * row["mean_load_factor"],
        **({"Mean Simulated seats sold": row["mean_seats"]} if "mean_seats" in row else {}),
    } for row in sorted(rows, key=lambda item: item["mean_revenue"], reverse=True)])
    st.dataframe(frame, hide_index=True, height="auto", column_config={
        "Mean Simulated revenue PKR": st.column_config.NumberColumn(format="localized", help="Average ticket receipts per run, before expenses."),
        "Simulated revenue SD PKR": st.column_config.NumberColumn(format="localized", help="How widely revenue varies across runs. A larger SD means more variation."),
        "Mean Simulated seat factor %": st.column_config.NumberColumn(format="%.1f%%", help="Mean share of capacity sold by departure. Seat factor is also called load factor."),
        "Mean Simulated seats sold": st.column_config.NumberColumn(format="%.1f", help="Average number of seats sold per Simulated run."),
    })


def rl_evaluation(metadata: dict, study: dict) -> None:
    """Explain held-out performance, the sensitivity gate, and the policy in use."""
    served = policy_label(metadata.get("current_policy", ""))
    status = metadata["rl"]["status"]
    summary = {
        "served": "Q-learning beat every comparator at all three sensitivity settings.",
        "baseline_retained": "Q-learning missed the requirement to beat every comparator at all three sensitivity settings.",
        "table_unavailable": "The evaluated Q-table is unavailable. The API is using the strongest deterministic baseline.",
    }
    if metadata["current_policy"] == "baseline:fixed_multiplier":
        served += f" ({study['fixed_multiplier']:.2f}× the listed fare, within guardrails)"
    st.info(f"**Advisory policy in use · {served}.** {summary[status]}")
    scenario_label = metadata["simulation_scenario_label"]
    st.caption(f"Simulated scenario · {scenario_label}")
    distribution = study.get("opening_distribution")
    if distribution and distribution["flights"]:
        pace = distribution["paces"]
        actions = distribution["seat_factor_actions"]
        st.caption(f"Simulated · {scenario_label} · All {distribution['flights']} archive openings. "
                   f"{pace['ahead']} ahead, {pace['on_pace']} on pace, {pace['behind']} behind. "
                   f"Seat-factor rule gives {actions['decrease']} decreases, {actions['hold']} holds and {actions['increase']} increases.")
    trials = study["heldout_episodes"]
    scenarios = study["partitions"]["heldout"]
    st.caption(f"{trials:,} Simulated episodes per setting across {scenarios['flights']} held-out flights departing "
               f"{scenarios['start']} to {scenarios['end']}. These flights were reserved for testing.")
    if "earliest_lead_days" in scenarios:
        st.caption(f"Booking windows from the last eligible scrape ranged from {scenarios['earliest_lead_days']:.1f} to "
                   f"{scenarios['longest_lead_days']:.1f} days. Long windows can lead to high Simulated seat factors.")
    labels = {variant["label"]: variant for variant in study["variants"]}
    selected = st.segmented_control("Simulated price sensitivity", list(labels), default=next(iter(labels)), required=True,
                                    help="How strongly a price increase reduces purchase probability. Only this assumption changes across settings.")
    variant = labels[selected]
    lift = variant["lift_pct"]
    a, b, c = st.columns(3)
    a.metric("Simulated winner", policy_label(variant["winner"]), help="Policy with the highest mean Simulated revenue at this sensitivity.", border=True)
    b.metric("Simulated Q-learning gap", f"PKR {variant['lift_pkr']:+,.0f}", delta=f"{lift:+.2f}%" if lift is not None else None,
             help=f"Mean revenue for Q-learning minus the strongest comparator here, {policy_label(variant['best_baseline'])}.", border=True)
    c.metric("Simulated Q-learning win rate", f"{variant['paired_win_rate']:.1%}",
             help="Share of matched Simulated episodes where Q-learning earned strictly more than that comparator.", border=True)
    policy_table(variant["policies"])
    st.caption("Mean revenue is the average per run. SD is the spread of revenues across runs. Seat factor is the share of capacity sold at departure.")
    with st.expander("How the policies and test work"):
        st.markdown(
            f"- **Fixed multiplier** holds {study['fixed_multiplier']:.2f}× the starting fare, within guardrails. The multiplier was chosen using separate tuning flights.\n"
            "- **Keep current** holds the initial fare. **Match lowest**, **Index to median**, and **Time-based** update their quotes using the rival reference and their rule.\n"
            "- **Seat factor** changes the fare using booking pace, market position and near-departure fullness. **Q-learning** chooses a daily −10%, −5%, hold, +5%, or +10% step using time left, seat factor, pace, market position, and weekday. **Random control** chooses among the same steps randomly.\n"
            "- Rival inputs start with the public market reference when available. Subsequent rival prices, sales, and revenues are Simulated. The test compares policies through departure. The API gives an analyst one advisory quote at a time."
        )


def simulation_panel(advice: list[dict], metadata: dict, route: dict, revision: str) -> None:
    """Show the revenue comparison, then Booking curve, Policy comparison (Simulated) and Recommendation behaviour."""
    row = flight_simulation(advice)
    st.subheader("Booking curve", help=f"{LOAD_HELP} {PACE_HELP}")
    if row:
        st.caption(f"Shown for {row['flight_code']} · {row['departure_dt'][11:16]} · {fare_label(row['fare_class'])}, "
                   "the flight chosen in Flight and baggage for simulation above.")
        booking_curve(row, route, revision)
    else:
        st.info("The booking curve needs a client flight. Choose a departure date that has client fares, "
                "then pick the flight in Flight and baggage for simulation above.")
    st.subheader("Policy comparison (Simulated)",
                 help="All policies use the same Simulated booking paths for held-out departure dates. The API uses Q-learning only when it beats every comparator under all three demand settings.")
    policy_comparison(metadata)
    behaviour_panel(revision)


def policy_comparison(metadata: dict) -> None:
    """Show the held-out policy evaluation, or the fixed-quote rule comparison when none exists."""
    study = metadata.get("rl", {}).get("evaluation")
    if study:
        rl_evaluation(metadata, study)
        return
    evaluation = metadata.get("simulator", {}).get("evaluation")
    if not evaluation:
        st.warning("Simulated policy ranking needs evaluation. Run scripts/evaluate_simulator.py.")
        return
    variants = evaluation["variants"]
    st.caption(f"{evaluation['scenarios']:,} Simulated episodes across {evaluation['flight_count']} observed flights")
    policy_table(variants[0]["policies"])
    changes_winner = any(variant["winner"] != evaluation["winner"] for variant in variants)
    summary = "the winning policy changes" if changes_winner else "the same policy wins"
    with st.expander(f"Simulated sensitivity · {summary}"):
        for variant in variants:
            st.write(f"**{variant['label']}** · {policy_label(variant['winner'])}")


def behaviour_panel(revision: str) -> None:
    """Show a controlled, read-only exercise of the seat-factor rule."""
    st.subheader("Recommendation behaviour", help="Exercises the same seat-factor pricing rule and guardrails the API uses. Inputs are hypothetical and the market context is observed.")
    try:
        result = read_cached("/recommendation-behaviour", {}, revision)
    except ApiError as error:
        st.info(str(error))
        return
    st.caption(f"Observed market context · {result['client_airline']} {result['flight_id']} · {result['route']} · "
               f"Median {money(result['market_median'])} · Guardrails {money(result['floor'])} to {money(result['ceiling'])}")
    st.write(result["reading"])
    frame = compact_grid(result)
    selected = st.segmented_control("Days to departure in behaviour grid", DAYS, default=7, required=True,
                                    format_func=lambda days: f"{days} days")
    shades = {"Increase": "#1e5847", "Hold": "#34465a", "Decrease": "#684333"}
    band = frame.loc[frame["Days out"].eq(selected)].drop(columns="Days out")
    st.dataframe(band.style.map(lambda text: f"background-color: {shades[text.split()[0]]}; color: #f4f7fa", subset=list(POSITIONS)),
                 hide_index=True, height="auto", column_config={name: st.column_config.TextColumn(help=f"Starting price is {ratio:.0%} of the observed market median.")
                                                                for name, ratio in POSITIONS.items()})


def model_panel(info: dict, metadata: dict, revision: str) -> None:
    """Explain model freshness, holdout accuracy and simulated assumptions."""
    st.subheader("Fare model and data", help="The fare model estimates listed prices. The selected policy uses those estimates and public fares to advise on a quote.")
    with st.container(border=True):
        a, b, c = st.columns(3)
        a.metric("Model freshness", model_freshness(info),
                 help="Fresh means the raw inputs have been processed and the model matches the fare archive.")
        b.metric("Advisory policy", policy_label(metadata.get("current_policy", "")),
                 help="Policy used to suggest today's price. Open Simulation to see how it was selected.")
        c.metric("Scrape coverage", f"{info['scrape_days']} days", help="Distinct dates on which public fares were observed.")
        st.caption(f"Model version · {info['model_version'] or 'Unavailable'}")
        st.button("Reload data", key="model_reload", on_click=request_data_reload,
                  help="Import raw files and retrain the fare model if the archive has changed.")
        st.caption(f"{info['rows']:,} processed observations · Refreshed {info['last_refreshed'][:16].replace('T', ' ')} UTC")
    st.caption("The model sees public listed fares. Lead time, calendar date, and scrape coverage remain intertwined.")
    st.subheader("Fare prediction accuracy", help="These errors compare estimated prices with public listings reserved for testing. Smaller errors are better.")
    metrics = metadata.get("metrics", [])
    overall = next((row for row in metrics if row["airline"] == "Overall" and row["model"] == metadata.get("served_model", "LightGBM")), None)
    if overall:
        a, b, c = st.columns(3)
        a.metric("Average error (MAE)", money(overall["mae_pkr"]), help="Average absolute difference between prediction and listing.", border=True)
        b.metric("Large-error measure (RMSE)", money(overall["rmse_pkr"]), help="Root mean squared error. It penalizes bigger pricing misses more than MAE.", border=True)
        c.metric("Average percent error (MAPE)", f"{overall['mape_pct']:.1f}%", help="Average of each absolute error divided by its listed fare.", border=True)
        split = metadata.get("split", {})
        st.caption(f"Served model: {overall['model']} · {overall['rows']:,} held-out listed fares · Departures from {split.get('departure_cutoff', '—')}"
                   + (f" · Scrapes from {split['scrape_cutoff']}" if split.get("scrape_cutoff") else ""))
    with st.expander("Accuracy by model and airline"):
        if not metrics:
            st.info("Model metrics are unavailable.")
        else:
            st.dataframe(pd.DataFrame(metrics).rename(columns={"airline": "Airline", "model": "Model", "rows": "Test fares",
                         "mae_pkr": "MAE PKR", "rmse_pkr": "RMSE PKR", "mape_pct": "MAPE %", "r2": "R²"}), hide_index=True,
                         column_config={"R²": st.column_config.NumberColumn(format="%.3f", help="1 is a perfect fit, 0 is as good as predicting the mean, and negative is worse than the mean.")})
    load_feature = metadata.get("load_feature")
    if load_feature:
        st.caption(f"Fare-model seat factor · {load_feature['reason']}. Real training snapshots {load_feature['snapshots']}/{load_feature['minimum']}.")
    with st.container(border=True, key="simulation_assumptions"):
        st.subheader("Simulated demand assumptions", help="All parameters are hypothetical. No real DCS loads calibrated them.")
        st.write("Opening estimates replay bookings before the first quote using the selected demand scenario. The comparison projects new bookings from the current reading to departure. Both use price-sensitive purchase chances.")
        assumptions = metadata.get("simulator", {}).get("assumptions", {})
        if not assumptions:
            st.info("Simulated demand settings are unavailable.")
        for key, (name, meaning) in ASSUMPTION_GUIDE.items():
            if key not in assumptions:
                continue
            value = assumptions[key]
            if key in {"competitor_noise_std", "sensitivity_change"}:
                value = f"{value:.0%}"
            elif key == "competitor_behavior":
                value = "Estimated fare plus noise"
            elif isinstance(value, dict):
                value = ", ".join(f"{label} · {amount}" for label, amount in value.items()) or "None configured"
            st.markdown(f"**{name} · {value}**  \n{meaning}")


def workspace_shortcuts() -> None:
    """Expose the work analysts can do from the overview."""
    links = (
        ("Compare fares", "Public market fares and baggage filters", "Market Fares", None),
        ("Review fares", "Apply, override, or decline a fare", "Recommendations", "review_controls"),
        ("Decision history", "Filter and export your audit log", "Recommendations", "decision_history"),
        ("Simulated revenue", "Compare current and advisory prices", "Simulation", None),
    )
    with st.container(key="workspace_shortcuts"):
        for column, (label, summary, tab, anchor) in zip(st.columns(4), links, strict=True):
            with column.container(border=True):
                st.button(label, on_click=jump, args=(tab, anchor), width="stretch",
                          type="primary" if label == "Review fares" else "secondary")
                st.caption(summary)


def main() -> None:
    """Render the selected tab and share one flight selection across views."""
    st.set_page_config(page_title="Airlinify · Revenue pricing", layout="wide", initial_sidebar_state="collapsed")
    st.html(Path(__file__).with_name("workspace.css"))
    if "selected_flight" not in st.session_state:
        st.session_state.selected_flight = None
    st.sidebar.title("Data status", help="Processed snapshot counts and model freshness for the current archive.")
    st.session_state.setdefault("active_scenario", DEFAULT_SCENARIO)
    scenario_picker(st.sidebar, "sidebar_scenario", "simulation_scenario_picker")
    scenario = st.session_state.active_scenario
    scenario_params = {"simulation_scenario": scenario}
    st.sidebar.button("Reload data", key="sidebar_reload", on_click=request_data_reload,
                      help="Import raw files and retrain the fare model if the archive has changed.")
    reload = st.session_state.pop("reload_data", False)
    if reload:
        try:
            with st.spinner("Checking raw files and updating the fare model…"):
                refreshed = api("/refresh-data", params={"retrain": "true"}, body={}, timeout=180)
        except ApiError as error:
            st.error(f"Data reload failed. {error}")
        else:
            read_cached.clear()
            advice_for_day.clear()
            model_message = " Fare model refreshed." if refreshed["model_retrained"] else ""
            st.toast(f"{refreshed['new_rows']:,} new observations added · {refreshed['rows']:,} total.{model_message}")
            if refreshed["training_error"]:
                st.warning(f"Fare data is available. Model retraining failed. {refreshed['training_error']}")
            for source in refreshed["sources"]:
                if source["status"] == "Skipped" and source["reason"] not in {"unsupported file type", "temporary Office file"}:
                    st.warning(f"Skipped {source['file']} ({source['reason']}).")
    try:
        info = api("/data-info", scenario_params)
        revision = f"{info['data_hash']}:{info['model_version']}:{info.get('policy_version', '')}:{info.get('load_version', 0)}:{scenario}"
        catalog = read_cached("/routes", {}, revision)
    except ApiError as error:
        st.error(str(error))
        st.stop()
    watch_data_freshness(info, scenario_params)
    st.sidebar.caption(f"Data last refreshed · {info['last_refreshed'][:16].replace('T', ' ')} UTC")
    if info.get("demo_mode"):
        st.sidebar.caption("Demo database in use. Decisions are not saved to the real audit log.")
    st.sidebar.metric("Scrape days", info["scrape_days"], help="Number of distinct dates with observed scrape timestamps.")
    st.sidebar.metric("Rows", f"{info['rows']:,}", help="Processed observations, including missing listed prices.")
    st.sidebar.metric("Model freshness", model_freshness(info), help="Reload data imports raw files and updates the fare model when needed.")
    if info["pending_raw_files"]:
        st.sidebar.warning(f"Raw files waiting to import · {', '.join(info['pending_raw_files'])}")
    elif info["model_stale"]:
        st.sidebar.caption("Reload data will train the model on the imported archive.")

    if info.get("policy_study_current") is False:
        st.warning("The stored policy study does not match the current data or fare model, so the Simulation results and the Q-learning comparison are out of date. "
                   "Recommendations use the fallback rule shown in the policy version until `scripts\\evaluate_simulator.py` and `scripts\\train_rl.py` are re-run.")
    client = catalog["client_airline"]
    with st.container(key="workspace_header"):
        title, badge = st.columns([3, 1], vertical_alignment="center")
        title.caption("AIRLINIFY")
        title.title(f"{client} pricing workspace", help="Advisory fare review and public market comparison for the client airline.")
        badge.button("Demand is simulated", on_click=jump, args=("Model & Data", "simulation_assumptions"),
                     help="Open the list of hypothetical demand assumptions.", width="stretch")
    routes = {f"{row['origin']} → {row['destination']}": row for row in catalog["routes"]}
    if not routes:
        st.info("No routes have listed fares.")
        st.stop()
    def reset_selection():
        st.session_state.selected_flight = None
        st.session_state.decision_mode = None

    with st.container(border=True, key="workspace_scope"):
        a, b, c = st.columns([1, 1, 1], vertical_alignment="center")
        label = a.selectbox("Route", list(routes), on_change=reset_selection)
        config = routes[label]
        earliest, latest = date.fromisoformat(config["start_date"]), date.fromisoformat(config["end_date"])
        demo_day = date(2026, 12, 5)
        selected_day = b.date_input("Departure date", value=demo_day if earliest <= demo_day <= latest else latest,
                                    min_value=earliest, max_value=latest, key=f"day_{label}", on_change=reset_selection)
        c.caption(f"Last observed · {config['last_scrape_time'][:16].replace('T', ' ')} PKT")
        c.button("Data and model status", on_click=jump, args=("Model & Data",), type="tertiary")
    with st.expander("How to use this dashboard"):
        st.markdown(
            "1. Choose a route and departure date.\n"
            f"2. Select a shaded {client} row in **Market Fares** or choose a fare in the **Review queue**.\n"
            "3. Enter your analyst name to apply, override, or decline a price.\n"
            "4. **Seat factor** is the share of seats sold. **Pace** compares it to the expected share for the days left.\n"
            "5. Use **Update actual load** to replace the Simulated estimate. Imported DCS or Manual readings always take priority.\n"
            "6. Explore Simulated scenarios from the sidebar or the **Simulation** tab. The **Decision history** section at the bottom of **Recommendations** lists every decision and exports it."
        )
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
                    metadata = api("/model-info", scenario_params) if info["model_version"] else {}
                    model_panel(info, metadata, revision)
                    continue
                if name == "Overview":
                    workspace_shortcuts()
                elif name == "Simulation":
                    scenario_picker(st, "simulation_scenario_picker", "sidebar_scenario")
                    st.caption(f"Simulated · {SCENARIO_LABELS[scenario]} · for exploring pricing behaviour")

                with st.spinner("Loading market fares…"):
                    market = read_cached("/market-prices", {**route, "date": day}, revision)
                if name == "Overview":
                    overview_panel(market, client, route, day, revision, scenario)
                elif name == "Market Fares":
                    market_panel(market, client)
                else:
                    with st.spinner("Preparing client recommendations…"):
                        own = [row for row in market if row["airline"] == client]
                        advice, errors = advice_for_day(route, day, own, revision, scenario)
                    if errors:
                        st.warning("\n\n".join(errors))
                    if name == "Recommendations":
                        recommendations_panel(advice, market, client, catalog["bulk_change_threshold_pct"], route, revision)
                    else:
                        metadata = api("/model-info", scenario_params) if info["model_version"] else {}
                        simulation_panel(advice, metadata, route, revision)
            except ApiError as error:
                st.warning(str(error))
    scroll_to_anchor()


if __name__ == "__main__":
    main()
