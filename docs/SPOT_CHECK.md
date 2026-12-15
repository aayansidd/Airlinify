# Spot-checking scraped prices

The fares in `data/raw/` were scraped from public Sastaticket listings. They have been checked against the workbooks, but not systematically against the live site. This sheet gives the team a quick, reproducible check.

## The sheet

`reports/spot_check_sheet.csv` holds 20 listed fares drawn at random (fixed seed) from the **latest scrape day**. Every flight in it departs after that scrape, so the listing is as recent as possible. Regenerate it with:

```cmd
.venv\Scripts\python.exe scripts\make_spot_check.py
```

The columns are date, departure time, airline, flight code, baggage, tier name, price (PKR) and scrape time (PKT). The **live price** and **match yes/no** columns are left empty for you to fill in.

## How to fill it in

1. Open the sheet in Excel. Do the check as soon as you can, because fares change and departed flights disappear.
2. For each row, search Sastaticket for one-way **ISB to KHI** on that **date**. Find the same **airline**, **flight code** and **departure time**, then open the fare with the same **baggage** and **tier name**.
3. Type the price you see into **live price**, as a number only. If the flight or fare is no longer listed, write `not listed`.
4. In **match yes/no**, write `yes` if the live price equals the sheet price, or is within 2% of it, since fares move between scrapes. Otherwise write `no`. Leave rows you could not check blank.
5. Note the date and time you checked in the commit message or below.

## How to summarise

- **Match rate** = rows marked `yes` / rows marked `yes` or `no`. Write it as "X of Y checked fares matched within 2% (Z%); N flights no longer listed".
- Report the checked count, the match rate, how many were not listed, and the largest difference in PKR.
- A `no` is not necessarily a scraper error, because the listing may have changed since the scrape. If several `no` rows share an airline or tier, check the workbook cell for that row to rule out a parsing problem.
- Put the summary line in the README "Analysis" section and in [LIMITATIONS.md](LIMITATIONS.md), item 9, once the sheet is filled in.

Result: Scraped prices have not been verified against the live site; a 20-row check sheet is provided in reports/spot_check_sheet.csv. Treat price accuracy as unverified. The live price and match columns are still empty.
