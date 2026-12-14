"""Build the analyst-facing decision history table and its CSV and Excel exports.

Everything here derives from the append-only audit rows returned by `list_decisions`.
Nothing is written back to the database, and no column is added to it.
"""

from datetime import datetime
from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.predict import PAKISTAN_TIME

NOT_APPLICABLE = "-"
TIMEZONE_NAME = "PKT"
HISTORY_TOOLTIP = ("Decisions are never deleted. A revised or undone decision is a new record "
                   "that replaces an earlier one.")

DECISION_LABELS = {"accepted": "Accepted", "edited": "Edited", "rejected": "Declined", "pending": "Undone"}

# Fixed column order. The dashboard table, the CSV and the Excel file all use these names.
HEADINGS = [
    "Decision ID", f"Decided at ({TIMEZONE_NAME})", "Analyst", "Route", "Flight", f"Departure ({TIMEZONE_NAME})",
    "Fare class", "Decision", "Current price (PKR)", "Recommended price (PKR)", "Final price (PKR)",
    "Change vs current (%)", "Reason", "Note", "Replaces decision ID", "Status",
]
PRICE_COLUMNS = ["Current price (PKR)", "Recommended price (PKR)", "Final price (PKR)"]
PERCENT_COLUMNS = ["Change vs current (%)"]
ID_COLUMNS = ["Decision ID", "Replaces decision ID"]
TEXT_COLUMNS = [name for name in HEADINGS if name not in PRICE_COLUMNS + PERCENT_COLUMNS + ID_COLUMNS]


def fare_label(value: str) -> str:
    """Convert internal baggage classes to reader-facing labels."""
    return "No checked baggage" if value == "nil" else value.replace("kg", " kg")


def _local(timestamp: str) -> str:
    """Show an ISO timestamp as YYYY-MM-DD HH:MM in Pakistan time. Naive values are already local."""
    parsed = datetime.fromisoformat(timestamp)
    if parsed.tzinfo:
        parsed = parsed.astimezone(PAKISTAN_TIME)
    return parsed.strftime("%Y-%m-%d %H:%M")


def _text(value) -> str:
    """Return stripped text, or the not-applicable marker when there is nothing to show."""
    return value.strip() if isinstance(value, str) and value.strip() else NOT_APPLICABLE


def decision_frame(entries: list[dict]) -> pd.DataFrame:
    """One row per audit record, newest first, with raw numbers and missing values as NA.

    A record is Replaced when a later record names it as the one it replaces. The status is
    derived from the whole log, so filtering the table afterwards never changes it.
    """
    replaced = {entry["supersedes_id"] for entry in entries if entry.get("supersedes_id") is not None}
    rows = []
    for entry in entries:
        advice, flight = entry["advice"], entry["flight"]
        # A declined or undone record keeps the current fare, so it has no final price of its own.
        final = entry.get("final_price") if entry["decision"] in ("accepted", "edited") else None
        current = advice.get("current_price")
        change = round(100 * (final / current - 1), 2) if final is not None and current else None
        rows.append({
            "Decision ID": entry["id"],
            f"Decided at ({TIMEZONE_NAME})": _local(entry["decided_at"]),
            "Analyst": _text(entry["analyst"]),
            "Route": f"{flight['origin']}-{flight['destination']}",
            "Flight": flight["flight_code"],
            f"Departure ({TIMEZONE_NAME})": _local(flight["departure_dt"]),
            "Fare class": fare_label(flight["fare_class"]),
            "Decision": DECISION_LABELS[entry["decision"]],
            "Current price (PKR)": current,
            "Recommended price (PKR)": advice.get("recommended_price"),
            "Final price (PKR)": final,
            "Change vs current (%)": change,
            "Reason": _text(entry.get("reason")),
            "Note": _text(entry.get("note")),
            "Replaces decision ID": entry.get("supersedes_id"),
            "Status": "Replaced" if entry["id"] in replaced else "Current",
        })
    frame = pd.DataFrame(rows, columns=HEADINGS)
    for column in ID_COLUMNS + PRICE_COLUMNS:
        frame[column] = frame[column].astype("Int64")
    frame[PERCENT_COLUMNS] = frame[PERCENT_COLUMNS].astype("float64")
    return frame


def display_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Text version of the table for the screen: thousands separators, signed percentages, '-' for no data.

    Streamlit shows a missing number as "None" whatever the number format says, so the on-screen
    table uses text. The CSV and Excel exports keep the raw numbers.
    """
    shown = frame.copy()
    formats = {**{name: "{:,}" for name in PRICE_COLUMNS}, **{name: "{:+.2f}%" for name in PERCENT_COLUMNS},
               **{name: "{}" for name in ID_COLUMNS}}
    for name, template in formats.items():
        whole = name in PRICE_COLUMNS + ID_COLUMNS  # Int64 values turn into floats inside Series.map
        shown[name] = [NOT_APPLICABLE if pd.isna(value) else template.format(int(value) if whole else value)
                       for value in frame[name].tolist()]
    return shown


def csv_bytes(frame: pd.DataFrame) -> bytes:
    """UTF-8 with a byte-order mark so Excel reads it correctly. Empty cells are written as '-'.

    Text that a spreadsheet would run as a formula gets a leading apostrophe. A lone '-' is the
    not-applicable marker and is left alone.
    """
    safe = frame.copy()
    for column in safe.select_dtypes(include=["object", "string"]):
        safe[column] = safe[column].map(
            lambda value: f"'{value}" if isinstance(value, str) and value != NOT_APPLICABLE
            and value.lstrip().startswith(("=", "+", "-", "@")) else value
        )
    return safe.to_csv(index=False, na_rep=NOT_APPLICABLE).encode("utf-8-sig")


HEADER_FILL = PatternFill("solid", start_color="1F3A5F")
HEADER_FONT = Font(bold=True, color="FFFFFF")
CURRENT_FILL = PatternFill("solid", start_color="D9EAD3")
REPLACED_FILL = PatternFill("solid", start_color="E3E3E3")
REPLACED_FONT = Font(color="7F7F7F")
PRICE_FORMAT = "#,##0"
PERCENT_FORMAT = '+0.00"%";-0.00"%";0.00"%"'


def excel_bytes(frame: pd.DataFrame, sheet_name: str = "Decision history") -> bytes:
    """Write the table as a styled workbook: frozen bold header, fitted widths, number formats.

    Replaced rows are grey and Current status cells are green. Cells with no data hold '-'.
    """
    book = Workbook()
    sheet = book.active
    sheet.title = sheet_name
    sheet.append(list(frame.columns))
    for cell in sheet[1]:
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for values in frame.itertuples(index=False):
        sheet.append([NOT_APPLICABLE if pd.isna(value) else getattr(value, "item", lambda: value)() for value in values])
    columns = {name: index for index, name in enumerate(frame.columns, start=1)}
    for row_number in range(2, sheet.max_row + 1):
        status = sheet.cell(row_number, columns["Status"]).value if "Status" in columns else None
        for name, index in columns.items():
            cell = sheet.cell(row_number, index)
            if isinstance(cell.value, str):
                cell.data_type = "s"  # keep user text such as "=1+1" from running as a formula
            if name in PRICE_COLUMNS:
                cell.number_format = PRICE_FORMAT
            elif name in PERCENT_COLUMNS:
                cell.number_format = PERCENT_FORMAT
            if name in PRICE_COLUMNS + PERCENT_COLUMNS + ID_COLUMNS:
                cell.alignment = Alignment(horizontal="right")
            if status == "Replaced":
                cell.fill, cell.font = REPLACED_FILL, REPLACED_FONT
            elif status == "Current" and name == "Status":
                cell.fill = CURRENT_FILL
    for name, index in columns.items():
        longest = max(len(str(cell.value)) for cell in sheet[get_column_letter(index)] if cell.value is not None)
        sheet.column_dimensions[get_column_letter(index)].width = min(max(longest, len(name)) + 3, 60)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()
