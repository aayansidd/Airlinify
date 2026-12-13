# Raw fare data

These files are **public Sastaticket fare listings** collected by the project team for coursework (route ISB to KHI, one-way). They are included in this repository so the results can be reproduced. No ownership is claimed over the listings, they are removed on request, and they are for academic use only. The repository's MIT licence does not apply to them.

Each workbook has one sheet, `Sastaticket Data`, in the wide format described in the main README: one row per flight and fare tier, one column per scrape timestamp, and a `Route: ISB -> KHI | Type: One-Way` footer. The `DCS LOAD` column holds only `-`, `Skipped` or `N/A`. It contains no booking or load data, and no airline supplied any private data.

| File | Scrape days | Scrape timestamps | First to last scrape (PKT) | Departures | Flights | Cells read | Cells after departure (dropped) | Rows kept | New rows added to the archive |
| --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |
| `3 times.xlsx` | 2 | 6 | 2026-11-21 10:15 to 2026-11-22 13:00 | 2026-11-21 to 2026-12-22 | 452 | 8,316 | 54 | 8,262 | 8,262 |
| `4th file.xlsx` | 10 | 18 | 2026-11-22 17:10 to 2026-12-01 20:49 | 2026-11-22 to 2026-12-30 | 529 | 30,528 | 2,664 | 27,864 | 27,864 |
| `final.xlsx` | 19 | 35 | 2026-11-22 17:10 to 2026-12-13 20:17 | 2026-11-22 to 2027-01-12 | 891 | 97,370 | 15,892 | 81,478 | 53,614 |
| **All files loaded together** | **20** | **41** | 2026-11-21 to 2026-12-13 | 2026-11-21 to 2027-01-12 | **987** | | | | **89,740** |

"Cells read" counts every price cell, including `-` (no listing). "Rows kept" are listed fares scraped before departure. `final.xlsx` repeats earlier scrapes, so only 53,614 of its rows are new. The loader removes repeats on `scrape_ts + flight_id + fare_class + tier_name`, so loading a file twice never changes the counts.

Files are loaded in name order. Do not rename them, because the order decides which copy of a repeated row is kept.

## Adding data

Put new workbooks here, or scraper CSVs in `scrapes/`. Then follow "Adding new data" in the main README.

## Source and collection

The listings were collected from the public Sastaticket search results. The collector is not part of this repository. Any collector used with this project must respect the site's terms, rate limits and `robots.txt`, and must not evade bot protection.
