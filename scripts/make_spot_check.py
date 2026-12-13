"""Write reports/spot_check_sheet.csv: 20 seeded random listed fares to compare by hand with the live site.

The sample comes from the latest scrape day only, so every flight still departs after that scrape and the
listing is as recent as possible when it is compared with Sastaticket.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.data.clean import read_fares

OUTPUT = Path("reports/spot_check_sheet.csv")
SEED = 20261215
ROWS = 20


def main() -> None:
    fares = read_fares()
    latest_day = fares["scrape_ts"].dt.normalize().max()
    priced = fares.loc[fares["price_pkr"].gt(0) & fares["scrape_ts"].dt.normalize().eq(latest_day)]
    sample = priced.sample(n=ROWS, random_state=SEED).sort_values(["departure_dt", "airline", "flight_code"])
    sheet = sample.assign(
        **{"date": sample["departure_dt"].dt.strftime("%Y-%m-%d"), "departure time": sample["departure_dt"].dt.strftime("%H:%M"),
           "flight code": sample["flight_code"], "baggage": sample["fare_class"].replace({"nil": "no checked baggage"}),
           "tier name": sample["tier_name"], "price (PKR)": sample["price_pkr"].round().astype(int),
           "scrape time (PKT)": sample["scrape_ts"].dt.strftime("%Y-%m-%d %H:%M:%S"), "live price": "", "match yes/no": ""}
    )[["date", "departure time", "airline", "flight code", "baggage", "tier name", "price (PKR)", "scrape time (PKT)", "live price", "match yes/no"]]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.to_csv(OUTPUT, index=False, lineterminator="\n")
    print(f"Wrote {len(sheet)} rows to {OUTPUT}.")


if __name__ == "__main__":
    main()
