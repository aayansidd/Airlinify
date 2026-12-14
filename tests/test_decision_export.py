"""Check the decision history table and its CSV and Excel exports."""

import csv
import io
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

from src.pricing.audit import log
from src.pricing.audit.export import HEADINGS, NOT_APPLICABLE, csv_bytes, decision_frame, display_frame, excel_bytes

EXPECTED_HEADINGS = [
    "Decision ID", "Decided at (PKT)", "Analyst", "Route", "Flight", "Departure (PKT)", "Fare class", "Decision",
    "Current price (PKR)", "Recommended price (PKR)", "Final price (PKR)", "Change vs current (%)", "Reason", "Note",
    "Replaces decision ID", "Status",
]


def _recommend(path: Path, code: str, current: int, recommended: int, fare_class: str = "nil") -> str:
    flight = {"airline": "PIA", "origin": "ISB", "destination": "KHI", "flight_code": code,
              "departure_dt": "2027-01-10T16:30:00", "fare_class": fare_class}
    advice = {"current_price": current, "recommended_price": recommended, "action": "decrease",
              "guardrails": {"floor": 20000, "ceiling": 40000}}
    return log.record_recommendation(path, flight, advice)


@pytest.fixture
def entries(tmp_path):
    """A revision chain (accept, undo, override) and a separate declined recommendation."""
    path = tmp_path / "audit.sqlite3"
    log.initialize(path)
    first = _recommend(path, "PK-369", 30000, 28800)
    second = _recommend(path, "PK-309", 29000, 29500, fare_class="20kg")
    log.record_decision(path, "PIA", first, "Demo", "accepted", None, None)
    log.record_decision(path, "PIA", first, "Demo", "pending", None, "=SUM(A1)")
    log.record_decision(path, "PIA", first, "Demo", "edited", 27000, "-5% promo match")
    log.record_decision(path, "PIA", second, "Demo", "rejected", None, None, "Strategic fare")
    return log.list_decisions(path, "PIA")


def test_headings_are_fixed_and_in_order(entries):
    assert HEADINGS == EXPECTED_HEADINGS
    assert list(decision_frame(entries).columns) == EXPECTED_HEADINGS
    assert list(decision_frame([]).columns) == EXPECTED_HEADINGS


def test_status_is_derived_along_the_revision_chain(entries):
    frame = decision_frame(entries).set_index("Decision ID")
    assert frame["Status"].to_dict() == {4: "Current", 3: "Current", 2: "Replaced", 1: "Replaced"}
    assert frame.loc[3, "Replaces decision ID"] == 2
    assert frame.loc[2, "Replaces decision ID"] == 1
    assert pd.isna(frame.loc[1, "Replaces decision ID"])


def test_status_ignores_the_view_filter(entries):
    """Filtering after the fact must not turn a replaced record into a current one."""
    frame = decision_frame(entries)
    accepted = frame[frame["Decision"] == "Accepted"]
    assert accepted["Status"].tolist() == ["Replaced"]


def test_not_applicable_cells_use_a_dash_in_the_csv(entries):
    rows = list(csv.DictReader(io.StringIO(csv_bytes(decision_frame(entries)).decode("utf-8-sig"))))
    by_id = {row["Decision ID"]: row for row in rows}
    declined = by_id["4"]
    assert declined["Decision"] == "Declined"
    assert declined["Final price (PKR)"] == NOT_APPLICABLE
    assert declined["Change vs current (%)"] == NOT_APPLICABLE
    assert declined["Reason"] == "Strategic fare"
    assert declined["Note"] == NOT_APPLICABLE
    assert declined["Replaces decision ID"] == NOT_APPLICABLE
    accepted = by_id["1"]
    assert accepted["Decision"] == "Accepted"
    assert accepted["Reason"] == NOT_APPLICABLE
    assert accepted["Final price (PKR)"] == "28800"
    assert accepted["Change vs current (%)"] == "-4.0"
    assert by_id["2"]["Decision"] == "Undone"
    assert all(cell != "" for row in rows for cell in row.values())


def test_csv_has_bom_one_header_row_iso_dates_and_no_index(entries):
    raw = csv_bytes(decision_frame(entries))
    assert raw.startswith(b"\xef\xbb\xbf")
    lines = raw.decode("utf-8-sig").splitlines()
    assert lines[0].split(",") == EXPECTED_HEADINGS
    assert len(lines) == 1 + len(entries)
    row = next(csv.DictReader(io.StringIO("\n".join(lines))))
    assert len(row["Decided at (PKT)"]) == len("2026-12-14 02:40")
    assert row["Departure (PKT)"] == "2027-01-10 16:30"
    assert row["Fare class"] in {"No checked baggage", "20 kg"}


def test_decided_at_is_converted_to_pakistan_time():
    entry = {"id": 7, "decided_at": "2026-12-13T21:40:28.123456+00:00", "analyst": "A", "decision": "accepted",
             "final_price": 900, "note": None, "reason": None, "supersedes_id": None,
             "flight": {"origin": "ISB", "destination": "KHI", "flight_code": "PK-1",
                        "departure_dt": "2027-01-10T08:05:00", "fare_class": "nil"},
             "advice": {"current_price": 1000, "recommended_price": 900}}
    row = decision_frame([entry]).iloc[0]
    assert row["Decided at (PKT)"] == "2026-12-14 02:40"
    assert row["Change vs current (%)"] == -10.0


def test_csv_text_guard_keeps_the_dash_marker_and_protects_formulas(entries):
    rows = list(csv.DictReader(io.StringIO(csv_bytes(decision_frame(entries)).decode("utf-8-sig"))))
    notes = {row["Decision ID"]: row["Note"] for row in rows}
    assert notes["2"] == "'=SUM(A1)"
    assert notes["3"] == "'-5% promo match"
    assert notes["1"] == NOT_APPLICABLE


def test_excel_file_is_styled_frozen_and_fitted(entries):
    frame = decision_frame(entries)
    sheet = load_workbook(io.BytesIO(excel_bytes(frame))).active
    assert sheet.freeze_panes == "A2"
    assert [cell.value for cell in sheet[1]] == EXPECTED_HEADINGS
    assert all(cell.font.bold for cell in sheet[1])
    assert sheet["A1"].fill.start_color.rgb.endswith("1F3A5F")
    for index, heading in enumerate(EXPECTED_HEADINGS, start=1):
        assert sheet.column_dimensions[sheet.cell(1, index).column_letter].width >= len(heading) + 2
    columns = {cell.value: cell.column for cell in sheet[1]}
    rows = {sheet.cell(row, columns["Decision ID"]).value: row for row in range(2, sheet.max_row + 1)}
    declined = rows[4]
    assert sheet.cell(declined, columns["Final price (PKR)"]).value == NOT_APPLICABLE
    assert sheet.cell(declined, columns["Replaces decision ID"]).value == NOT_APPLICABLE
    assert sheet.cell(rows[1], columns["Final price (PKR)"]).value == 28800
    assert sheet.cell(rows[1], columns["Final price (PKR)"]).number_format == "#,##0"
    assert "%" in sheet.cell(rows[3], columns["Change vs current (%)"]).number_format
    assert sheet.cell(rows[2], columns["Note"]).value == "=SUM(A1)"
    assert sheet.cell(rows[2], columns["Note"]).data_type == "s"


def test_excel_shades_replaced_rows_grey_and_current_status_green(entries):
    sheet = load_workbook(io.BytesIO(excel_bytes(decision_frame(entries)))).active
    columns = {cell.value: cell.column for cell in sheet[1]}
    for row in range(2, sheet.max_row + 1):
        status = sheet.cell(row, columns["Status"])
        first = sheet.cell(row, 1)
        if status.value == "Replaced":
            assert first.fill.start_color.rgb.endswith("E3E3E3")
            assert status.fill.start_color.rgb.endswith("E3E3E3")
        else:
            assert status.fill.start_color.rgb.endswith("D9EAD3")
            assert not first.fill.start_color.rgb.endswith("E3E3E3")


def test_empty_history_still_exports_a_header_only_file():
    frame = decision_frame([])
    assert csv_bytes(frame).decode("utf-8-sig").strip().split(",") == EXPECTED_HEADINGS
    assert load_workbook(io.BytesIO(excel_bytes(frame))).active.max_row == 1


def test_screen_table_uses_separators_signs_and_dashes(entries):
    shown = display_frame(decision_frame(entries)).set_index("Decision ID", drop=False)
    assert shown.loc["3", "Final price (PKR)"] == "27,000"
    assert shown.loc["3", "Change vs current (%)"] == "-10.00%"
    assert shown.loc["3", "Replaces decision ID"] == "2"
    assert shown.loc["4", "Final price (PKR)"] == NOT_APPLICABLE
    assert shown.loc["4", "Change vs current (%)"] == NOT_APPLICABLE
    assert shown.loc["1", "Replaces decision ID"] == NOT_APPLICABLE
    assert not shown.isna().any().any()
    assert (shown != "").all().all()
