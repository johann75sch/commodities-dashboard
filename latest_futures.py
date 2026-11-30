"""Fetch the latest completed Yahoo Finance futures close for supported commodities."""

import json
import math
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


YAHOO_FUTURES: dict[str, tuple[str, str, str, str, float]] = {
    "Brent crude oil": (
        "BZ=F",
        "NYMEX Brent last-day financial futures",
        "USD per barrel",
        "USD",
        1.0,
    ),
    "WTI crude oil": (
        "CL=F",
        "NYMEX WTI futures",
        "USD per barrel",
        "USD",
        1.0,
    ),
    "Gold": (
        "GC=F",
        "COMEX gold futures",
        "USD per troy ounce",
        "USD",
        1.0,
    ),
    "Silver": (
        "SI=F",
        "COMEX silver futures",
        "USD per troy ounce",
        "USD",
        1.0,
    ),
    "Copper": (
        "HG=F",
        "COMEX copper futures",
        "USD per pound",
        "USD",
        1.0,
    ),
    "Corn": (
        "ZC=F",
        "CBOT corn futures",
        "USD per bushel",
        "USX",
        0.01,
    ),
}

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart"


def parse_yahoo_latest_close(
    commodity: str, payload: object, now: datetime | None = None
) -> dict[str, object]:
    """Parse Yahoo chart JSON and return the most recent completed close."""
    spec = YAHOO_FUTURES.get(commodity)
    if spec is None:
        raise ValueError(
            f"No Yahoo Finance futures mapping is configured for {commodity}."
        )
    ticker, benchmark, quote_unit, expected_currency, multiplier = spec
    if not isinstance(payload, dict):
        raise ValueError(f"Yahoo Finance returned an invalid response for {ticker}.")
    chart = payload.get("chart")
    if not isinstance(chart, dict):
        raise ValueError(f"Yahoo Finance returned an invalid response for {ticker}.")
    if chart.get("error"):
        raise ValueError(f"Yahoo Finance error for {ticker}: {chart['error']}")
    results = chart.get("result")
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        raise ValueError(f"Yahoo Finance returned no daily prices for {ticker}.")

    result = results[0]
    metadata = result.get("meta", {})
    if not isinstance(metadata, dict):
        raise ValueError(f"Yahoo Finance returned invalid metadata for {ticker}.")
    if metadata.get("symbol") != ticker or metadata.get("instrumentType") != "FUTURE":
        raise ValueError(f"Yahoo Finance returned an unexpected instrument for {ticker}.")
    currency = metadata.get("currency")
    if currency != expected_currency:
        raise ValueError(
            f"Yahoo Finance returned currency {currency!r} for {ticker}; "
            f"expected {expected_currency!r}."
        )

    timestamps = result.get("timestamp")
    indicators = result.get("indicators", {})
    if not isinstance(indicators, dict):
        raise ValueError(f"Yahoo Finance returned incomplete daily data for {ticker}.")
    quote_data = indicators.get("quote", [])
    closes = (
        quote_data[0].get("close")
        if isinstance(quote_data, list)
        and quote_data
        and isinstance(quote_data[0], dict)
        else None
    )
    if (
        not isinstance(timestamps, list)
        or not isinstance(closes, list)
        or len(timestamps) != len(closes)
    ):
        raise ValueError(f"Yahoo Finance returned incomplete daily data for {ticker}.")

    timezone_name = metadata.get("exchangeTimezoneName")
    if not isinstance(timezone_name, str):
        raise ValueError(
            f"Yahoo Finance returned an invalid exchange timezone for {ticker}."
        )
    try:
        exchange_timezone = ZoneInfo(timezone_name)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise ValueError(
            f"Yahoo Finance returned an invalid exchange timezone for {ticker}."
        ) from error

    trading_periods = metadata.get("currentTradingPeriod")
    regular_period = (
        trading_periods.get("regular")
        if isinstance(trading_periods, dict)
        else None
    )
    if not isinstance(regular_period, dict):
        raise ValueError(
            f"Yahoo Finance returned invalid trading-session metadata for {ticker}."
        )
    try:
        session_start = datetime.fromtimestamp(
            regular_period["start"], exchange_timezone
        )
        session_end = datetime.fromtimestamp(regular_period["end"], exchange_timezone)
    except (KeyError, TypeError, ValueError, OverflowError, OSError) as error:
        raise ValueError(
            f"Yahoo Finance returned invalid trading-session metadata for {ticker}."
        ) from error

    incomplete_session_date = None
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        raise ValueError("The parser's current time must include a timezone.")
    if current_time.astimezone(exchange_timezone) < session_end:
        incomplete_session_date = session_start.date()

    completed_closes = []
    for timestamp, close in zip(timestamps, closes):
        if timestamp is None or close is None:
            continue
        try:
            close_value = float(close)
            close_date = datetime.fromtimestamp(
                float(timestamp), exchange_timezone
            ).date()
        except (TypeError, ValueError, OverflowError, OSError) as error:
            raise ValueError(
                f"Yahoo Finance returned an invalid daily close for {ticker}."
            ) from error
        if not math.isfinite(close_value):
            continue
        if incomplete_session_date and close_date >= incomplete_session_date:
            continue
        completed_closes.append((close_date, close_value))

    if not completed_closes:
        raise ValueError(f"No completed daily close is available yet for {ticker}.")
    as_of_date, close_value = max(completed_closes, key=lambda item: item[0])

    return {
        "commodity": commodity,
        "ticker": ticker,
        "benchmark": benchmark,
        "contract": metadata.get("longName") or metadata.get("shortName") or ticker,
        "latest_close_usd": close_value * multiplier,
        "quote_unit": quote_unit,
        "as_of_date": as_of_date.isoformat(),
        "source": "Yahoo Finance futures",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def fetch_latest_yahoo_close(commodity: str) -> dict[str, object]:
    """Fetch the last completed daily close for a mapped futures symbol."""
    spec = YAHOO_FUTURES.get(commodity)
    if spec is None:
        raise ValueError(
            f"No Yahoo Finance futures mapping is configured for {commodity}."
        )
    ticker = spec[0]
    url = f"{YAHOO_CHART_URL}/{ticker}?range=10d&interval=1d"
    request = Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 CommodityPriceComparison/1.0"},
    )
    with urlopen(request, timeout=20) as response:
        payload = json.loads(response.read())
    return parse_yahoo_latest_close(commodity, payload)
