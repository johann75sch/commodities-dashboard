"""Download selected monthly commodity prices from the World Bank Pink Sheet."""

import argparse
import csv
from datetime import datetime, timezone
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from openpyxl import load_workbook


SOURCE_PAGE = "https://www.worldbank.org/en/research/commodity-markets"
SOURCE_NAME = "World Bank Pink Sheet"
USER_AGENT = "CommodityPriceComparison/1.0"
COMMODITIES = {
    "Crude oil, Brent": ("Brent crude oil", "world_bank_brent"),
    "Crude oil, WTI": ("WTI crude oil", "world_bank_wti"),
    "Natural gas, US": ("US natural gas", "world_bank_us_natural_gas"),
    "Natural gas, Europe": ("European natural gas", "world_bank_europe_natural_gas"),
    "Liquefied natural gas, Japan": (
        "Japanese liquefied natural gas",
        "world_bank_japan_lng",
    ),
    "Coal, Australian": ("Australian coal", "world_bank_australian_coal"),
    "Coal, South African **": (
        "South African coal",
        "world_bank_south_african_coal",
    ),
    "Gold": ("Gold", "world_bank_gold"),
    "Silver": ("Silver", "world_bank_silver"),
    "Platinum": ("Platinum", "world_bank_platinum"),
    "Copper": ("Copper", "world_bank_copper"),
    "Aluminum": ("Aluminum", "world_bank_aluminum"),
    "Nickel": ("Nickel", "world_bank_nickel"),
    "Zinc": ("Zinc", "world_bank_zinc"),
    "Lead": ("Lead", "world_bank_lead"),
    "Tin": ("Tin", "world_bank_tin"),
    "Iron ore, cfr spot": ("Iron ore (CFR spot)", "world_bank_iron_ore_cfr"),
    "Maize": ("Corn", "world_bank_corn"),
    "Wheat, US SRW": ("Wheat (US soft red winter)", "world_bank_wheat_srw"),
    "Wheat, US HRW": ("Wheat (US hard red winter)", "world_bank_wheat_hrw"),
    "Soybeans": ("Soybeans", "world_bank_soybeans"),
    "Rice, Thai 5%": ("Rice (Thai 5%)", "world_bank_rice_thai_5"),
    "Rice, Thai 25%": ("Rice (Thai 25%)", "world_bank_rice_thai_25"),
    "Rice, Thai A.1": ("Rice (Thai A.1)", "world_bank_rice_thai_a1"),
    "Rice, Viet Namese 5%": (
        "Rice (Vietnamese 5%)",
        "world_bank_rice_vietnamese_5",
    ),
    "Rapeseed oil": ("Rapeseed oil", "world_bank_rapeseed_oil"),
    "Sugar, EU": ("Sugar (World Bank EU)", "world_bank_sugar_eu"),
    "Sugar, US": ("Sugar (World Bank US)", "world_bank_sugar_us"),
    "Sugar, world": ("Sugar (World Bank world)", "world_bank_sugar_world"),
    "Coffee, Arabica": ("Coffee (Arabica)", "world_bank_coffee_arabica"),
    "Coffee, Robusta": ("Coffee (Robusta)", "world_bank_coffee_robusta"),
    "Cocoa": ("Cocoa", "world_bank_cocoa"),
    "Cotton, A Index": ("Cotton (A Index)", "world_bank_cotton_a_index"),
    "Logs, Cameroon": ("Logs (Cameroon)", "world_bank_logs_cameroon"),
    "Logs, Malaysian": ("Logs (Malaysia)", "world_bank_logs_malaysia"),
    "Sawnwood, Cameroon": ("Sawnwood (Cameroon)", "world_bank_sawnwood_cameroon"),
    "Sawnwood, Malaysian": ("Sawnwood (Malaysia)", "world_bank_sawnwood_malaysia"),
    "Rubber, TSR20 **": ("Rubber (TSR20)", "world_bank_rubber_tsr20"),
    "Rubber, RSS3": ("Rubber (RSS3)", "world_bank_rubber_rss3"),
    "Phosphate rock": ("Phosphate rock", "world_bank_phosphate_rock"),
    "Urea": ("Urea", "world_bank_urea"),
    "Potassium chloride **": (
        "Potash (potassium chloride)",
        "world_bank_potassium_chloride",
    ),
}
MISSING_PRICE_MARKERS = {
    "…",
    "...",
    "⋯",
    "#VALUE!",
    "#N/A",
    "#DIV/0!",
    "#REF!",
    "#NAME?",
    "#NUM!",
    "#NULL!",
}
CSV_FIELDS = [
    "commodity",
    "benchmark_id",
    "source",
    "observation_date",
    "frequency",
    "price_usd",
    "quote_unit",
    "currency",
    "retrieved_at",
]


class MonthlyWorkbookLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.workbook_url = None

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        href = dict(attrs).get("href", "")
        if "CMO-Historical-Data-Monthly.xlsx" in href:
            self.workbook_url = urljoin(SOURCE_PAGE, href)


def fetch_url(url):
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=60) as response:
        return response.read()


def current_workbook_url():
    parser = MonthlyWorkbookLinkParser()
    parser.feed(fetch_url(SOURCE_PAGE).decode("utf-8", errors="replace"))
    if parser.workbook_url is None:
        raise RuntimeError(
            "Could not find the monthly workbook link on the World Bank "
            "commodity markets page."
        )
    return parser.workbook_url


def load_observations(workbook_bytes, retrieved_at):
    workbook = load_workbook(BytesIO(workbook_bytes), read_only=True, data_only=True)
    if "Monthly Prices" not in workbook.sheetnames:
        raise ValueError("The World Bank workbook has no 'Monthly Prices' sheet.")

    sheet = workbook["Monthly Prices"]
    headers = next(sheet.iter_rows(min_row=5, max_row=5, values_only=True))
    units = next(sheet.iter_rows(min_row=6, max_row=6, values_only=True))
    column_indexes = {
        str(header).strip(): index
        for index, header in enumerate(headers)
        if header is not None
    }

    missing = [name for name in COMMODITIES if name not in column_indexes]
    if missing:
        raise ValueError(
            "Expected commodity columns are missing from the World Bank workbook: "
            + ", ".join(missing)
        )

    observations = []
    for row in sheet.iter_rows(min_row=7, values_only=True):
        period = row[0]
        if not period:
            continue
        year, month = str(period).split("M")
        observation_date = f"{year}-{month}-01"

        for source_column, (commodity, benchmark_id) in COMMODITIES.items():
            index = column_indexes[source_column]
            price = row[index] if index < len(row) else None
            if price is None or (
                isinstance(price, str) and price.strip() in MISSING_PRICE_MARKERS
            ):
                price = ""
            elif not isinstance(price, (int, float)):
                raise ValueError(
                    f"Unexpected price value for {source_column} in {period}: "
                    f"{price!r}"
                )
            observations.append(
                {
                    "commodity": commodity,
                    "benchmark_id": benchmark_id,
                    "source": SOURCE_NAME,
                    "observation_date": observation_date,
                    "frequency": "monthly",
                    "price_usd": price,
                    "quote_unit": units[index],
                    "currency": "USD",
                    "retrieved_at": retrieved_at,
                }
            )
    workbook.close()
    if not observations:
        raise ValueError("The World Bank workbook contained no usable prices.")
    return observations


def write_csv(observations, output_path):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(observations)


def main():
    parser = argparse.ArgumentParser(
        description="Download monthly World Bank commodity prices to CSV."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent / "data" / "commodity_prices.csv",
        help="CSV output path (default: data/commodity_prices.csv)",
    )
    args = parser.parse_args()

    workbook_url = current_workbook_url()
    workbook_bytes = fetch_url(workbook_url)
    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    observations = load_observations(workbook_bytes, retrieved_at)
    write_csv(observations, args.output)

    dates = [row["observation_date"] for row in observations]
    print(
        f"Wrote {len(observations)} monthly prices for {len(COMMODITIES)} "
        f"commodity series ({min(dates)} to {max(dates)}) to {args.output}"
    )


if __name__ == "__main__":
    main()