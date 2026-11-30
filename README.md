# Commodity Price Comparison

[Commodity Prices · Streamlit](https://commodities-dashboard.streamlit.app/)

This project compares nominal USD commodity-price movements and the historical price relationship between two selected commodities.

For compared commodity A and a reference commodity or basket, the dashboard rebases each price series to 100 at its first positive observation in the selected date range. A basket is the equal-weighted average of its available member indexes each month. The app takes the historical median of `A_index / reference_index`, then calculates `implied_A = A_base_price × reference_index × median_ratio / 100`. The chart compares A's observed price with its reference-implied price, both in A's quote unit.

## Scope

The following categories provide an initial scope:

- Precious metals
- Industrial metals
- Agricultural commodities
- Energy
- Industrial materials

This is a working list, not a complete or authoritative commodity ranking.

## Examples of widely traded commodities

The list below includes examples with high economic importance or trading activity. Ranking it by volume would require a specific market, contract, period, and data source, so no fixed ranking is claimed.

1. Crude oil — Brent and West Texas Intermediate (WTI)
2. Natural gas
3. Gold
4. Copper
5. Silver
6. Corn
7. Wheat
8. Soybeans
9. Iron ore
10. Aluminum

## Indicative benchmarks, exchanges, ticker, notes

An exchange symbol identifies a tradable futures or options contract; it is not necessarily the global physical benchmark. The benchmark and contract month must be recorded separately.

| Category | Commodity | Common benchmark or exchange | Ticker / symbol | Notes |
| --- | --- | --- | --- | --- |
| Precious metals | Gold | LBMA gold price; COMEX gold futures | `GC` (COMEX) | LBMA physical reference has no exchange ticker. |
| Precious metals | Silver | LBMA silver price; COMEX silver futures | `SI` (COMEX) | Record the LBMA benchmark separately from the futures contract. |
| Precious metals | Platinum | LPPM platinum price; NYMEX platinum futures | `PL` (NYMEX) | Physical and futures prices may differ. |
| Precious metals | Palladium | LPPM palladium price; NYMEX palladium futures | `PA` (NYMEX) | Physical and futures prices may differ. |
| Industrial metals | Copper | LME copper; COMEX copper futures | `CA` (LME); `HG` (COMEX) | COMEX copper is a North American futures contract; the LME 3-month contract is separate. |
| Industrial metals | Aluminum | LME aluminium | `AH` (LME, metal code) | LME contracts use cash/3-month dates and deliverable grades. |
| Industrial metals | Nickel | LME nickel | `LN` (LME, metal code) | Use specification and delivery terms in comparisons. |
| Industrial metals | Zinc | LME zinc | `ZS` (LME, metal code) | Trading data also uses market-specific symbols. |
| Industrial metals | Lead | LME lead | `LL` (LME, metal code) | Use LME cash or 3-month dates consistently. |
| Industrial metals | Tin | LME tin | `SN` (LME, metal code) | Use LME cash or 3-month dates consistently. |
| Industrial metals | Iron ore | SGX, CME, DCE indexes and derivatives | Market-specific | Specify the index, grade, moisture, and delivery port. |
| Industrial metals | Steel | SHFE rebar; regional HRC indexes | `rb` (SHFE rebar) | Steel grades and regional products are not interchangeable. |
| Industrial metals | Lithium | Hydroxide, carbonate, and spodumene assessments | Market-specific | Compare the same chemical grade and basis location. |
| Industrial metals | Cobalt | Independent physical assessments | None consistently listed | Contract availability and specifications vary. |
| Agriculture | Wheat | CBOT futures | `ZW` (soft red winter); `KE` (hard red winter) | Contract type and wheat class must match. |
| Agriculture | Corn | CBOT corn futures | `ZC` (CBOT) | Use the same contract month and delivery specification. |
| Agriculture | Rough rice | CBOT rough rice futures | `ZR` (CBOT) | A delivered grade; not directly comparable to milled rice. |
| Agriculture | Soybeans | CBOT soybean futures | `ZS` (CBOT) | Confirm contract month and soybean grade. |
| Agriculture | Rapeseed/canola | Euronext/MATIF rapeseed; ICE Futures Canada canola | Market-specific | Rapeseed and canola specifications differ. |
| Agriculture | Sugar | ICE Futures U.S. Sugar No. 11 | `SB` (ICE) | Use the contract grade and contract month consistently. |
| Agriculture | Coffee | ICE Futures U.S. Coffee C | `KC` (ICE) | Arabica only; Robusta uses a separate market and contract. |
| Agriculture | Cocoa | ICE Futures U.S. cocoa | `CC` (ICE) | Contract grade and exchange location affect comparability. |
| Agriculture | Cotton | ICE Futures U.S. Cotton No. 2 | `CT` (ICE) | Record the official grade and delivery basis. |
| Energy | Brent crude oil | ICE Futures Europe Brent | `B` (ICE) | Brent is a North Sea crude benchmark; one ICE contract is 1,000 barrels. |
| Energy | WTI crude oil | CME/NYMEX WTI | `CL` (NYMEX) | WTI and Brent have different quality and delivery locations. |
| Energy | Natural gas | CME/NYMEX Henry Hub futures | `NG` (NYMEX) | Price is commonly quoted in US dollars per MMBtu. |
| Energy | Coal | Newcastle or regional physical indexes | Market-specific | Specify grade, energy content, sulfur, ash, and origin. |
| Industrial materials | Timber | Regional lumber futures and physical indexes | `LB` (CME lumber) | Physical timber and lumber contracts represent different products. |
| Industrial materials | Rubber | RSS/SIR assessments; regional futures | Market-specific | Specify rubber grade, origin, and benchmark. |
| Industrial materials | Phosphate rock | Physical spot assessments | None consistently listed | Fertilizer compounds are distinct products. |
| Industrial materials | Urea | Regional physical indexes and fertilizer contracts | Market-specific | Record grade, basis location, and bagged/bulk terms. |
| Industrial materials | Potash | Regional physical indexes | None consistently listed | Record nutrient grade, form, and location. |
| Industrial materials | Graphite | Natural and synthetic graphite assessments | None consistently listed | Grade, purity, particle size, and processing differ. |

## Comparison method

A relative-price series should use the following fields for every observation:

- Commodity
- Benchmark or contract
- Market and exchange, when applicable
- Quote currency
- Quote unit
- Observation date
- Source and retrieval timestamp
- Adjustment or conversion method

To calculate how much of one commodity a given amount of another could physically buy, convert both prices to a common volume or mass basis first. For example, if one troy ounce of gold costs `G` US dollars and one bushel of wheat costs `W` US dollars:

```text
wheat bushels purchasable with the value of one gold ounce = G / W
```

That physical-quantity calculation is separate from the dashboard's historical relative-price estimate. Where possible, use physically comparable units and quality specifications. A simple nominal conversion should not be described as inflation-adjusted or as real purchasing power unless an appropriate deflator is applied.

## Data source and first data pull

The source is the World Bank's [Commodity Markets "Pink Sheet"](https://www.worldbank.org/en/research/commodity-markets), specifically its historical monthly prices workbook. It provides a broad set of monthly, nominal USD benchmarks in one place and is free to download. The downloader pulls every series in that workbook that matches a commodity or benchmark discussed above:

- **Energy:** Brent and WTI crude oil; US and European natural gas; Japanese liquefied natural gas; Australian and South African coal.
- **Metals:** gold, silver, platinum, copper, aluminum, nickel, zinc, lead, tin, and CFR spot iron ore.
- **Agriculture:** corn (source label: maize); US SRW and HRW wheat; soybeans; Thai 5%, Thai 25%, Thai A.1, and Vietnamese 5% rice; rapeseed oil; EU, US, and world sugar; Arabica and Robusta coffee; cocoa; and Cotton A Index.
- **Industrial materials and fertilizers:** Cameroon and Malaysian logs and sawnwood; TSR20 and RSS3 rubber; phosphate rock; urea; and potassium chloride (a potash product).

Some README entries do not have a directly equivalent Pink Sheet series: palladium, steel, lithium, cobalt, graphite, and CBOT rough rice. The workbook has rice grades, but these are not rough rice; rapeseed oil is not rapeseed/canola seed; World Bank sugar series are not a substitute for the ICE Sugar No. 11 contract; and regional logs/sawnwood are not lumber futures. These distinctions are kept in the exported commodity names and should not be treated as interchangeable benchmarks.

This is a good starting point for long-run, cross-commodity comparisons, but it is not a real-time feed or exchange settlement data. The source's quote units differ by commodity (for example, barrels, metric tonnes, MMBtu, and troy ounces); the CSV preserves those units rather than implying they are directly interchangeable. Prices are nominal USD and do not account for inflation.

To download the current workbook and write the selected history to `data/commodity_prices.csv`:

```powershell
python -m pip install -r requirements.txt
python world-bank-csv.py
```

Choose another output location with `python world-bank-csv.py --output path\to\prices.csv`. The downloader finds the current monthly workbook link on the World Bank page, so it does not rely on a dated workbook URL. Each run replaces the CSV with the source's full available history, making repeated downloads reproducible rather than duplicating rows.

Each CSV row contains commodity and benchmark identifiers, source, observation date, monthly frequency, USD price, source quote unit, currency, and retrieval timestamp (`retrieved_at`). Missing prices are left blank; they are not filled or interpolated.

## Local comparison dashboard

Run the dashboard in a browser after installing requirements:

```powershell
streamlit run app.py
```

The top chart compares the observed price of the selected commodity with its historical basket-implied price. Gold is the default compared commodity, with a basket of ten common commodities (excluding Gold). The default basket is Brent and WTI crude oil, US natural gas, copper, silver, corn, US soft red winter wheat, soybeans, iron ore, and aluminum. Use **Select all** or **Top 10** below the basket selector to quickly change its members; the compared commodity is excluded. The bottom chart defaults to Brent crude oil, US natural gas, and Gold. Change selections in the sidebar; the date range at the top applies to both charts.

For the top chart, each series is rebased to 100 at its first positive observation in the selected date range. The basket index is the equal-weighted mean of available member indexes per month; missing observations are not filled. The chart compares A's observed price with the price implied by the historical median of `A_index / reference_index`, both in A's quote unit. Its summary reports the latest common-month values and reference participation.

The historical relationship is the median of `A_index / reference_index` over overlapping months in the selected range. The implied price is `A_base_price × reference_index × median relationship / 100`. This is a relative-value estimate, not a forward-looking forecast or an inflation-adjusted fair value. Because the chart and reference relationship use the same selected period, this is an in-sample comparison.

Use **Reset** to restore the default range (1975, when available, through the latest observation), or **Max** to show the full available history. Historical date-range charts use World Bank monthly observations only; their markers show the latest observation on or before the selected end date. When the end date is the dataset's latest available monthly date, markers instead use the latest scheduled Yahoo completed closes where supported, with World Bank monthly fallback. The separate **Latest available prices** table shows scheduled prices independently of the selected date range. Yahoo futures symbols include Gold (`GC=F`), Silver (`SI=F`), Brent (`BZ=F`), WTI (`CL=F`), Copper (`HG=F`), and Corn (`ZC=F`). Futures prices are not identical to World Bank spot or assessment benchmarks.

The `Update commodity data` GitHub Actions workflow downloads the World Bank workbook and fetches completed Yahoo futures closes daily at 23:35 UTC. It retries transient failures, commits the CSV and Yahoo snapshot, and reports a failed run if either source could not refresh; any successful source data is still committed. You can also run the workflow manually from the repository's **Actions** tab. Streamlit Community Cloud redeploys from the updated branch after the data commit. The app reads committed files and makes no live source requests on startup. If the Yahoo snapshot is missing, malformed, or over 36 hours old, the app uses World Bank monthly prices where available and displays a warning. The dashboard uses Streamlit's dark theme by default.

The app reads the refreshed local CSV for monthly history. You can also run `python world-bank-csv.py` manually to update it outside the dashboard.

## Publish to Streamlit Community Cloud

1. Create a GitHub repository and open PowerShell in this project folder.
2. Check that the files to publish are correct. `.gitignore` excludes the virtual environment, Python caches, local Streamlit secrets, and the temporary code-runner file.
3. Initialize and push the project (replace the URL with your repository URL):

   ```powershell
   git init
   git add app.py latest_futures.py refresh_yahoo_quotes.py world-bank-csv.py requirements.txt README.md .gitignore .streamlit\config.toml .github\workflows\update-commodity-data.yml data\commodity_prices.csv tests
   git status
   git commit -m "Publish commodity dashboard"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
   git push -u origin main
   ```

   If this folder is already a Git repository, skip `git init`; if `origin` is already configured, skip `git remote add`.
4. Sign in to Streamlit Community Cloud, choose **Create app**, select the GitHub repository and `main` branch, and set the app file to `app.py`.
5. Deploy. The host installs packages from `requirements.txt`; include `data\commodity_prices.csv` as a starting/fallback dataset.

To publish later code changes, run `git add`, `git commit`, and `git push`; Streamlit Community Cloud redeploys from the updated branch. Do not push `.venv` or credentials. This app needs no secrets configuration.

World Bank and Yahoo refreshes run in GitHub Actions, independently of dashboard visitors. The app reads the committed CSV and Yahoo snapshot, so it does not depend on either source responding to dashboard requests. Review the workflow run in **Actions** to see a failed refresh or trigger one manually.

## Notes

- Metals, grains, energy products, and fertilizers have different delivery grades and local quality adjustments.
- Futures prices include contract-month and roll effects; spot benchmarks and futures contracts are not interchangeable.
- Exchange availability and contract specifications change over time.
- World Bank Pink Sheet series are broad monthly benchmarks; use an exchange/vendor feed instead if the project later needs daily prices or specific futures contracts.
- Yahoo Finance latest-close values are futures quotes and may not match the World Bank's monthly spot or assessment benchmark.

## Data fields

The downloader currently writes these fields for every observation:

- `commodity`
- `benchmark_id`
- `source`
- `observation_date`
- `frequency`
- `price_usd`
- `quote_unit`
- `currency`
- `retrieved_at`


## Sources
- https://www.worldbank.org/en/research/commodity-markets
- https://finance.yahoo.com/
