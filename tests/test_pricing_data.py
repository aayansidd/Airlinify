"""Cover v2 ingestion from Excel and future scraper CSV files."""

from pathlib import Path

import pandas as pd
from openpyxl import Workbook

from src.pricing.data.clean import read_fares, run_pipeline
from src.pricing.data.features import LONG_COLUMNS


def test_pipeline_normalizes_both_formats_and_preserves_old_keys(tmp_path):
    raw = tmp_path / "raw"
    (raw / "scrapes").mkdir(parents=True)
    book = Workbook()
    sheet = book.active
    sheet.title = "Sastaticket Data"
    sheet.append(["Date", "Departure", "Airline", "Flight Code", "Tier Name", "Baggage", "05:10:06PM 11/22/2026", "DCS LOAD"])
    sheet.append(["22-Nov", "07:30 PM", "PIA", "PK-207", "Value", "nil baggage", "PKR 22,050", "-"])
    sheet.append([None, "07:30 PM", "PIA", "PK-207", "Extra", "20kg", "-", "-"])
    sheet.merge_cells("A2:A3")
    sheet.append(["Route: ISB ➔ KHI | Type: One-Way"])
    book.save(raw / "MASTER_FARES_TRACKER_ISB_KHI.xlsx")
    book.close()

    common = {"origin": " isb ", "destination": "khi", "airline": "Pakistan International Airlines", "flight_code": "pk-207"}
    scraper = [
        {**common, "departure_dt": "2026-11-22T19:30:00", "scrape_ts": "2026-11-22T12:10:06Z", "price": "22050", "baggage": "0", "tier_name": "Value"},
        {**common, "departure_dt": "2026-11-23T19:30:00", "scrape_ts": "2026-11-23T15:00:00", "price": "22500", "baggage": "20 KG", "tier_name": "Extra"},
        {**common, "departure_dt": "2026-11-23T19:30:00", "scrape_ts": "2026-11-23T20:00:00", "price": "23000", "baggage": "20kg", "tier_name": "Extra"},
    ]
    pd.DataFrame(scraper).to_csv(raw / "scrapes/day.csv", index=False)
    output, report = tmp_path / "fares_long.csv", tmp_path / "quality.md"
    fares = run_pipeline(raw, output, report, Path("config/config.yaml"))
    assert fares.columns.tolist() == LONG_COLUMNS
    assert len(fares) == 3
    assert set(fares["airline"]) == {"PIA"}
    assert set(fares["fare_class"]) == {"nil", "20kg"}
    assert fares["price_pkr"].isna().sum() == 1
    assert fares["is_domestic_direct"].all()
    assert "1 post-departure observations excluded" in report.read_text(encoding="utf-8")
    original_csv = output.read_bytes()
    run_pipeline(raw, output, report, Path("config/config.yaml"))
    assert output.read_bytes() == original_csv
    assert read_fares(output).iloc[0]["flight_id"] == "2026-11-22_19:30:00_PK-207"


def test_discovery_appends_superset_snapshots_and_preserves_second_route(tmp_path):
    raw = tmp_path / "raw"
    (raw / "scrapes").mkdir(parents=True)
    first = "05:10:06PM 11/22/2026"
    extra = "05:14:00PM 11/23/2026"
    headers = ["Date", "Departure", "Airline", "Flight Code", "Tier Name", "Baggage"]

    def sheet(workbook, title, destination, snapshots, prices):
        tab = workbook.create_sheet(title)
        tab.append([*headers, *snapshots, "Comment"])
        tab.append(["25-Nov", "07:30 PM", "PIA", "PK-207", "Value", "nil baggage", *prices, "memo"])
        tab.append([f"Route: ISB ➔ {destination} | Type: One-Way"])

    old = Workbook()
    old.active.title = "Notes"
    sheet(old, "Original", "KHI", [first], ["PKR 22,050"])
    old.save(raw / "new-name.xlsx")
    output, report = tmp_path / "fares_long.csv", tmp_path / "quality.md"
    assert len(run_pipeline(raw, output, report)) == 1

    new = Workbook()
    new.active.title = "Notes"
    sheet(new, "More snapshots", "KHI", [first, extra], ["PKR 22,050", "PKR 23,010"])
    sheet(new, "Second route", "LHE", [first], ["PKR 14,900"])
    new.save(raw / "scrapes" / "superset.xlsx")
    (raw / "~$superset.xlsx").write_text("ignored")
    pd.DataFrame([{
        "origin": "KHI", "destination": "LHE", "airline": "PIA", "flight_code": "PK-123",
        "departure_dt": "2026-11-25T19:30:00", "scrape_ts": "2026-11-22T17:10:06", "price": "18000",
    }]).to_csv(raw / "another-route.csv", index=False)
    fares = run_pipeline(raw, output, report)
    assert len(fares) == 4
    assert fares.attrs["refresh"]["new_rows"] == 3
    assert fares.attrs["refresh"]["scrape_days"] == 2
    assert fares.attrs["refresh"]["routes"] == ["ISB-KHI", "ISB-LHE", "KHI-LHE"]
    assert "temporary Office file" in report.read_text(encoding="utf-8")
    assert "missing fare headers" in report.read_text(encoding="utf-8")
    persisted = output.read_bytes()
    assert run_pipeline(raw, output, report).attrs["refresh"]["new_rows"] == 0
    assert output.read_bytes() == persisted
