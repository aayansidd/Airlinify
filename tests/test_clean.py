"""Tests for fare parsing, merged dates, and incremental cleaning."""

import csv
import sys
from datetime import date

import pytest
from openpyxl import Workbook

from src.clean import fill_departure_dates, main, parse_price


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("PKR 43,531", 43531),
        (" pkr 1,025.50 ", 1025.5),
        (22050, 22050),
        ("-", None),
        (None, None),
        ("Scrapper failed", None),
    ],
)
def test_parse_price(raw, expected):
    assert parse_price(raw) == expected


def test_parse_price_rejects_malformed_fare():
    with pytest.raises(ValueError, match="Unrecognized PKR fare"):
        parse_price("PKR 43,53")


def test_departure_dates_fill_down_and_roll_into_next_year():
    labels = ["31-Dec", None, "", "01-Jan", None]
    assert list(fill_departure_dates(labels, date(2026, 12, 30))) == [
        date(2026, 12, 31),
        date(2026, 12, 31),
        date(2026, 12, 31),
        date(2027, 1, 1),
        date(2027, 1, 1),
    ]


def test_departure_dates_require_first_label():
    with pytest.raises(ValueError, match="first fare row"):
        list(fill_departure_dates([None, "22-Nov"], date(2026, 11, 21)))


def _write_workbook(path, snapshot, price, second_price):
    book = Workbook()
    sheet = book.active
    sheet.title = "Sastaticket Data"
    sheet.append(["Date", "Departure", "Airline", "Flight Code", "Tier Name", "Baggage", snapshot, "DCS LOAD"])
    sheet.append(["31-Dec", "07:30 PM", "Airblue", "PA-207", "Value", "nil baggage", price, "-"])
    sheet.append([None, "10:00 PM", "AirSial", "PF-126", "Plus", "40kg", second_price, "-"])
    sheet.merge_cells("A2:A3")
    sheet.append([None])
    sheet.append(["Route: ISB ➔ KHI   |   Type: One-Way"])
    book.save(path)
    book.close()


def test_cleaning_preserves_history_as_snapshots_arrive(tmp_path, monkeypatch):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    raw_file = raw_dir / "fares.xlsx"
    output = tmp_path / "processed" / "fares.csv"
    monkeypatch.setattr(sys, "argv", ["clean", "--raw-dir", str(raw_dir), "--output", str(output)])

    first_snapshot = "06:00:00PM 12/31/2026"
    _write_workbook(raw_file, first_snapshot, "PKR 22,050", "-")
    main()
    first_csv = output.read_bytes()
    main()
    assert output.read_bytes() == first_csv

    _write_workbook(raw_file, "09:00:00PM 12/31/2026", "PKR 23,000", "PKR 34,000")
    main()
    with output.open(encoding="utf-8", newline="") as file:
        first, missing, new = csv.DictReader(file)
    assert first["baggage_tier"] == "0kg"
    assert first["price_pkr"] == "22050.0"
    assert missing["price_pkr"] == ""
    assert new["snapshot_datetime"] == "2026-12-31T21:00:00"
    assert new["hours_to_departure"] == "1.0"
    assert new["flight_id"] == missing["flight_id"]
    assert output.read_bytes().startswith(first_csv)

    _write_workbook(raw_file, first_snapshot, "PKR 22,050", "PKR 33,000")
    accumulated_csv = output.read_bytes()
    main()
    assert output.read_bytes() == accumulated_csv

    _write_workbook(raw_file, first_snapshot, "PKR 22,999", "-")
    with pytest.raises(SystemExit, match="2"):
        main()
    assert output.read_bytes() == accumulated_csv
