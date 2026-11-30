"""Local Streamlit dashboard for comparing commodity price movements."""

import json
import math
from datetime import timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


DATA_PATH = Path(__file__).resolve().parent / "data" / "commodity_prices.csv"
LATEST_QUOTES_PATH = Path(__file__).resolve().parent / "data" / "latest_futures.json"
REQUIRED_COLUMNS = {
    "commodity",
    "benchmark_id",
    "observation_date",
    "price_usd",
    "quote_unit",
}
DEFAULT_COMMODITIES = [
    "Brent crude oil",
    "US natural gas",
    "Gold",
]
DEFAULT_IMPLIED_BASKET = [
    "Brent crude oil",
    "WTI crude oil",
    "US natural gas",
    "Copper",
    "Silver",
    "Corn",
    "Wheat (US soft red winter)",
    "Soybeans",
    "Iron ore (CFR spot)",
    "Aluminum",
]
FUTURES_TO_MONTHLY_UNIT_MULTIPLIER = {
    "Copper": 2204.6226218488,
    "Corn": 2204.6226218488 / 56,
}


@st.cache_data(show_spinner="Loading commodity data...")
def load_data(csv_path: str) -> pd.DataFrame:
    data = pd.read_csv(csv_path, na_values=["Null", "…", "...", "⋯"])
    missing_columns = REQUIRED_COLUMNS - set(data.columns)
    if missing_columns:
        raise ValueError(
            "The commodity CSV is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    data["observation_date"] = pd.to_datetime(
        data["observation_date"], errors="coerce"
    )
    if data["observation_date"].isna().any():
        raise ValueError("The commodity CSV contains invalid observation dates.")
    data["price_usd"] = pd.to_numeric(data["price_usd"], errors="coerce")
    data["commodity"] = data["commodity"].astype(str)
    data["quote_unit"] = data["quote_unit"].fillna("unit not specified").astype(str)
    return data


def load_latest_yahoo_quotes(
    json_path: str, now: pd.Timestamp | None = None
) -> tuple[dict[str, dict[str, object]], list[str]]:
    path = Path(json_path)
    if not path.is_file():
        return {}, ["Stored Yahoo quotes are missing; World Bank fallback used."]

    snapshot = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(snapshot, dict):
        raise ValueError("The Yahoo quote snapshot must contain a JSON object.")
    quotes = snapshot.get("quotes")
    if not isinstance(quotes, dict):
        raise ValueError("The Yahoo quote snapshot has no valid 'quotes' object.")
    source_errors = snapshot.get("errors", {})
    if not isinstance(source_errors, dict):
        raise ValueError("The Yahoo quote snapshot has invalid 'errors' data.")
    if any(
        not isinstance(commodity, str) or not isinstance(message, str)
        for commodity, message in source_errors.items()
    ):
        raise ValueError("The Yahoo quote snapshot has invalid source error entries.")

    errors = [
        f"{commodity}: {message}"
        for commodity, message in source_errors.items()
    ]
    current_time = now or pd.Timestamp.now(tz="UTC")
    if current_time.tzinfo is None:
        raise ValueError("The quote snapshot validation time must include a timezone.")

    latest_quotes = {}
    for commodity, quote in quotes.items():
        if not isinstance(commodity, str) or not isinstance(quote, dict):
            raise ValueError("The Yahoo quote snapshot contains an invalid quote.")
        try:
            latest_close = float(quote.get("latest_close_usd"))
        except (TypeError, ValueError):
            latest_close = float("nan")
        as_of_date = pd.to_datetime(
            quote.get("as_of_date"), utc=True, errors="coerce"
        )
        if (
            not math.isfinite(latest_close)
            or latest_close <= 0
            or pd.isna(as_of_date)
            or not isinstance(quote.get("quote_unit"), str)
            or not isinstance(quote.get("source"), str)
        ):
            errors.append(
                f"{commodity}: quote data is invalid; World Bank fallback used."
            )
            continue
        retrieved_at = pd.to_datetime(
            quote.get("retrieved_at_utc"), utc=True, errors="coerce"
        )
        if pd.isna(retrieved_at):
            errors.append(
                f"{commodity}: quote has no valid retrieval time; World Bank fallback used."
            )
            continue
        quote_age = current_time - retrieved_at
        if quote_age > pd.Timedelta(hours=36):
            errors.append(
                f"{commodity}: scheduled quote is over 36 hours old; "
                "World Bank fallback used."
            )
            continue
        if quote_age < pd.Timedelta(minutes=-5):
            errors.append(
                f"{commodity}: quote timestamp is in the future; "
                "World Bank fallback used."
            )
            continue
        latest_quotes[commodity] = quote

    return latest_quotes, errors


def build_indexed_data(
    data: pd.DataFrame, selected_commodities: list[str], start_date, end_date
) -> tuple[pd.DataFrame, list[str]]:
    selected = data[
        data["commodity"].isin(selected_commodities)
        & data["observation_date"].between(
            pd.Timestamp(start_date), pd.Timestamp(end_date)
        )
    ]
    indexed_rows = []
    unavailable = []

    for commodity, series in selected.groupby("commodity", sort=False):
        series = series.dropna(subset=["price_usd"]).sort_values("observation_date")
        if series.empty:
            unavailable.append(commodity)
            continue

        base_price = series.iloc[0]["price_usd"]
        if base_price <= 0:
            unavailable.append(commodity)
            continue

        series = series.copy()
        series["indexed_price"] = series["price_usd"] / base_price * 100
        indexed_rows.append(series)

    if not indexed_rows:
        return pd.DataFrame(), unavailable
    return pd.concat(indexed_rows, ignore_index=True), unavailable


def implied_basket_choices(
    commodity_names: list[str], commodity_a: str
) -> tuple[list[str], list[str]]:
    comparison_options = [
        name for name in commodity_names if name != commodity_a
    ]
    top_ten = [
        name
        for name in DEFAULT_IMPLIED_BASKET
        if name in comparison_options
    ]
    return comparison_options, top_ten


def latest_world_bank_price(
    data: pd.DataFrame, commodity: str
) -> dict[str, object] | None:
    """Return the latest positive monthly World Bank observation for a commodity."""
    series = data.loc[data["commodity"] == commodity].dropna(subset=["price_usd"])
    series = series[series["price_usd"] > 0].sort_values("observation_date")
    if series.empty:
        return None

    latest = series.iloc[-1]
    return {
        "commodity": commodity,
        "latest_close_usd": float(latest["price_usd"]),
        "quote_unit": latest["quote_unit"],
        "as_of_date": pd.Timestamp(latest["observation_date"]).date().isoformat(),
        "ticker": "—",
        "contract": latest["benchmark_id"],
        "benchmark": "World Bank Pink Sheet",
        "source": "World Bank Pink Sheet",
        "retrieved_at_utc": latest.get("retrieved_at", "—"),
    }


def latest_price_in_monthly_unit(
    commodity: str, latest_quote: dict[str, object]
) -> float:
    """Convert a futures close to World Bank units; fallback rows are already in-unit."""
    if latest_quote.get("source") != "Yahoo Finance futures":
        return float(latest_quote["latest_close_usd"])
    multiplier = FUTURES_TO_MONTHLY_UNIT_MULTIPLIER.get(commodity, 1.0)
    return float(latest_quote["latest_close_usd"]) * multiplier


def set_chart_date_range(start_date, end_date) -> None:
    st.session_state["chart_date_range"] = (start_date, end_date)


def set_implied_basket(widget_key: str, commodities: list[str]) -> None:
    st.session_state[widget_key] = commodities


def build_latest_index_points(
    chart_data: pd.DataFrame,
    latest_quotes: dict[str, dict[str, object]] | None = None,
) -> pd.DataFrame:
    """Build end-of-range markers, optionally replacing them with current quotes."""
    if chart_data.empty:
        return pd.DataFrame()

    latest = (
        chart_data.sort_values("observation_date")
        .groupby("commodity", sort=False)
        .tail(1)
        .copy()
    )
    latest_quotes = latest_quotes or {}
    points = []
    for _, row in latest.iterrows():
        commodity = row["commodity"]
        quote = latest_quotes.get(commodity)
        if quote is None:
            price = float(row["price_usd"])
            observation_date = row["observation_date"]
            source_label = "World Bank"
        else:
            price = latest_price_in_monthly_unit(commodity, quote)
            observation_date = pd.Timestamp(quote["as_of_date"])
            source_label = (
                "Yahoo"
                if quote["source"] == "Yahoo Finance futures"
                else "World Bank"
            )

        base_price = float(
            chart_data.loc[chart_data["commodity"] == commodity]
            .sort_values("observation_date")
            .iloc[0]["price_usd"]
        )
        if base_price <= 0:
            continue
        points.append(
            {
                "commodity": commodity,
                "observation_date": observation_date,
                "indexed_price": price / base_price * 100,
                "latest_close_usd": price,
                "quote_unit": row["quote_unit"],
                "as_of_date": pd.Timestamp(observation_date).strftime("%Y-%m-%d"),
                "source_label": source_label,
            }
        )
    return pd.DataFrame(points)


def build_latest_comparison_points(
    comparison_data: pd.DataFrame, selected_reference_count: int
) -> pd.DataFrame:
    """Mark the latest historical A and implied values within the selected range."""
    if comparison_data.empty:
        return pd.DataFrame()

    points = []
    actual = comparison_data.loc[
        comparison_data["line_type"] == "Actual A"
    ].sort_values("observation_date")
    if not actual.empty:
        latest_actual = actual.iloc[-1]
        points.append(
            {
                "observation_date": latest_actual["observation_date"],
                "display_price": latest_actual["display_price"],
                "display_quote_unit": latest_actual["display_quote_unit"],
                "line_type": "Latest actual A",
                "marker_detail": "World Bank monthly",
                "marker_type": "actual",
            }
        )
    implied = comparison_data.loc[
        comparison_data["line_type"] == "Reference-implied A"
    ].sort_values("observation_date")
    if not implied.empty:
        latest_implied = implied.iloc[-1]
        points.append(
            {
                "observation_date": latest_implied["observation_date"],
                "display_price": latest_implied["display_price"],
                "display_quote_unit": latest_implied["display_quote_unit"],
                "line_type": "Latest reference-implied A",
                "marker_detail": (
                    f"{int(latest_implied['reference_component_count'])} "
                    f"of {selected_reference_count} references"
                ),
                "marker_type": "implied",
                "reference_component_count": int(
                    latest_implied["reference_component_count"]
                ),
                "selected_reference_count": selected_reference_count,
            }
        )

    return pd.DataFrame(points)


def build_current_comparison_points(
    data: pd.DataFrame,
    commodity_a: str,
    commodities_b: list[str],
    start_date,
    end_date,
    comparison_summary: pd.DataFrame,
    latest_quotes: dict[str, dict[str, object]],
) -> pd.DataFrame:
    """Build current-price markers in the monthly units used by the chart."""
    selected = data[
        data["commodity"].isin([commodity_a, *commodities_b])
        & data["observation_date"].between(
            pd.Timestamp(start_date), pd.Timestamp(end_date)
        )
    ]
    base_prices = {}
    quote_units = {}
    for commodity, series in selected.groupby("commodity", sort=False):
        series = series.dropna(subset=["price_usd"]).sort_values("observation_date")
        series = series[series["price_usd"] > 0]
        if not series.empty:
            base_prices[commodity] = float(series.iloc[0]["price_usd"])
            quote_units[commodity] = series.iloc[0]["quote_unit"]

    if commodity_a not in base_prices or comparison_summary.empty:
        return pd.DataFrame()

    def current_price(
        commodity: str,
    ) -> tuple[float, pd.Timestamp, str] | None:
        quote = latest_quotes.get(commodity)
        if quote is not None:
            return (
                latest_price_in_monthly_unit(commodity, quote),
                pd.Timestamp(quote["as_of_date"]),
                (
                    "Yahoo"
                    if quote["source"] == "Yahoo Finance futures"
                    else "World Bank"
                ),
            )

        series = selected.loc[
            selected["commodity"] == commodity
        ].sort_values("observation_date")
        if series.empty:
            return None
        latest = series.iloc[-1]
        return (
            float(latest["price_usd"]),
            pd.Timestamp(latest["observation_date"]),
            "World Bank",
        )

    historical_ratio = float(
        comparison_summary.iloc[0][
            "historical_median_A_index_per_reference_index"
        ]
    )
    anchor_current = current_price(commodity_a)
    if anchor_current is None:
        return pd.DataFrame()
    anchor_price, anchor_date, anchor_source = anchor_current
    points = [
        {
            "observation_date": anchor_date,
            "display_price": anchor_price,
            "display_quote_unit": quote_units[commodity_a],
            "line_type": "Latest actual A",
            "marker_detail": anchor_source,
            "marker_type": "actual",
        }
    ]

    reference_indexes = []
    reference_dates = []
    reference_sources = []
    for commodity in commodities_b:
        base_price = base_prices.get(commodity)
        current = current_price(commodity)
        if base_price is None or current is None:
            continue
        price, observation_date, source_label = current
        reference_indexes.append(price / base_price * 100)
        reference_dates.append(observation_date)
        reference_sources.append(source_label)

    if reference_indexes:
        source_label = (
            reference_sources[0]
            if len(set(reference_sources)) == 1
            else "Yahoo + World Bank"
        )
        points.append(
            {
                "observation_date": max(reference_dates),
                "display_price": (
                    base_prices[commodity_a]
                    * (sum(reference_indexes) / len(reference_indexes))
                    * historical_ratio
                    / 100
                ),
                "display_quote_unit": quote_units[commodity_a],
                "line_type": "Latest reference-implied A",
                "marker_detail": (
                    f"{len(reference_indexes)} refs, {source_label}"
                ),
                "marker_type": "implied",
                "reference_component_count": len(reference_indexes),
                "selected_reference_count": len(commodities_b),
            }
        )
    return pd.DataFrame(points)


def build_anchor_vs_reference_data(
    data: pd.DataFrame,
    commodity_a: str,
    commodities_b: list[str],
    start_date,
    end_date,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    selected = data[
        data["commodity"].isin([commodity_a, *commodities_b])
        & data["observation_date"].between(
            pd.Timestamp(start_date), pd.Timestamp(end_date)
        )
    ]
    indexed_rows = []
    unavailable = []

    for commodity in [commodity_a, *commodities_b]:
        series = selected.loc[
            selected["commodity"] == commodity,
            ["observation_date", "price_usd", "quote_unit"],
        ]
        series = series.dropna(subset=["price_usd"]).sort_values("observation_date")
        series = series[series["price_usd"] > 0]
        if series.empty:
            unavailable.append(commodity)
            continue

        series = series.copy()
        series["indexed_price"] = series["price_usd"] / series.iloc[0]["price_usd"] * 100
        series["commodity"] = commodity
        indexed_rows.append(series)

    if not indexed_rows:
        return pd.DataFrame(), pd.DataFrame(), unavailable

    indexed = pd.concat(indexed_rows, ignore_index=True)
    anchor = (
        indexed.loc[indexed["commodity"] == commodity_a]
        .set_index("observation_date")
        .rename(
            columns={
                "price_usd": "price_A",
                "quote_unit": "quote_unit_A",
                "indexed_price": "anchor_index",
            }
        )
        .sort_index()
    )
    if anchor.empty:
        return pd.DataFrame(), pd.DataFrame(), unavailable

    component_indices = [
        indexed.loc[indexed["commodity"] == commodity_b]
        .set_index("observation_date")["indexed_price"]
        .rename(commodity_b)
        for commodity_b in commodities_b
        if commodity_b not in unavailable
    ]
    if not component_indices:
        return pd.DataFrame(), pd.DataFrame(), unavailable

    component_indices_by_date = pd.concat(
        component_indices, axis=1, sort=True
    ).sort_index()
    reference = pd.DataFrame(
        {
            "reference_index": component_indices_by_date.mean(axis=1),
            "reference_component_count": component_indices_by_date.count(axis=1),
        }
    )
    anchor_index = anchor[["anchor_index"]].join(reference, how="inner")
    paired = anchor_index.dropna(subset=["anchor_index", "reference_index"])
    paired = paired[
        (paired["anchor_index"] > 0) & (paired["reference_index"] > 0)
    ]
    if paired.empty:
        return pd.DataFrame(), pd.DataFrame(), unavailable

    historical_ratio = (
        paired["anchor_index"] / paired["reference_index"]
    ).median()
    anchor_base_price = anchor.iloc[0]["price_A"]
    anchor_quote_unit = anchor.iloc[0]["quote_unit_A"]
    chart_base = anchor.join(reference, how="outer").sort_index()

    actual = chart_base.dropna(subset=["price_A"]).reset_index()
    actual["display_price"] = actual["price_A"]
    actual["display_quote_unit"] = actual["quote_unit_A"]
    actual["line_type"] = "Actual A"
    actual["historical_median_A_index_per_reference_index"] = historical_ratio

    implied = chart_base.dropna(subset=["reference_index"]).reset_index()
    implied["display_price"] = (
        anchor_base_price * implied["reference_index"] * historical_ratio / 100
    )
    implied["quote_unit_A"] = implied["quote_unit_A"].fillna(anchor_quote_unit)
    implied["display_quote_unit"] = anchor_quote_unit
    implied["line_type"] = "Reference-implied A"
    implied["historical_median_A_index_per_reference_index"] = historical_ratio

    latest_date = paired.sort_index().index[-1]
    latest_anchor = anchor.loc[latest_date]
    latest_reference = reference.loc[latest_date]
    summary = pd.DataFrame(
        [
            {
                "latest_common_month": latest_date,
                "actual_price_A": latest_anchor["price_A"],
                "implied_price_A": (
                    anchor_base_price
                    * latest_reference["reference_index"]
                    * historical_ratio
                    / 100
                ),
                "quote_unit_A": latest_anchor["quote_unit_A"],
                "reference_index": latest_reference["reference_index"],
                "historical_median_A_index_per_reference_index": historical_ratio,
                "reference_component_count": int(
                    latest_reference["reference_component_count"]
                ),
            }
        ]
    )

    return (
        pd.concat([actual, implied], ignore_index=True),
        summary,
        unavailable,
    )


@st.fragment(run_every=timedelta(days=1))
def render_dashboard() -> None:
    st.title("Commodity prices")
    st.caption(
        "World Bank history and Yahoo closes are refreshed daily by GitHub Actions."
    )

    if not DATA_PATH.is_file():
        st.error(
            f"Commodity data not found at {DATA_PATH}. "
            "Check the GitHub Actions data refresh or run `python world-bank-csv.py`."
        )
        st.stop()

    try:
        data = load_data(str(DATA_PATH))
    except (OSError, ValueError, pd.errors.ParserError) as error:
        st.error(f"Could not load the commodity CSV: {error}")
        st.stop()

    try:
        scheduled_yahoo_quotes, quote_errors = load_latest_yahoo_quotes(
            str(LATEST_QUOTES_PATH)
        )
    except (OSError, ValueError) as error:
        scheduled_yahoo_quotes = {}
        quote_errors = [
            f"Could not load scheduled Yahoo quotes; using World Bank fallback: {error}"
        ]

    valid_dates = data["observation_date"].dropna()
    if valid_dates.empty:
        st.error("The commodity CSV contains no valid observation dates.")
        st.stop()

    commodity_names = sorted(data["commodity"].unique())
    relative_defaults = [
        name for name in DEFAULT_COMMODITIES if name in commodity_names
    ]
    earliest_available_date = valid_dates.min().date()
    default_start_date = max(
        earliest_available_date, pd.Timestamp("1975-01-01").date()
    )
    maximum_date = valid_dates.max().date()

    with st.sidebar:
        st.header("Chart settings")
        if "chart_date_range" not in st.session_state:
            st.session_state["chart_date_range"] = (
                default_start_date,
                maximum_date,
            )
        date_range = st.date_input(
            "Date range (both charts)",
            min_value=earliest_available_date,
            max_value=maximum_date,
            key="chart_date_range",
        )
        reset_col, max_col = st.columns(2)
        with reset_col:
            st.button(
                " Defaults ",
                key="reset_chart_date_range",
                on_click=set_chart_date_range,
                args=(default_start_date, maximum_date),
            )
        with max_col:
            st.button(
                "Max Range",
                key="max_chart_date_range",
                on_click=set_chart_date_range,
                args=(earliest_available_date, maximum_date),
            )
        st.subheader("Compared vs implied chart")
        preferred_anchor = "Gold" if "Gold" in commodity_names else commodity_names[0]
        commodity_a = st.selectbox(
            "Compared commodity",
            options=commodity_names,
            index=commodity_names.index(preferred_anchor),
        )
        comparison_options, top_ten_basket = implied_basket_choices(
            commodity_names, commodity_a
        )
        comparison_mode = st.radio(
            "Implied against",
            options=["One commodity", "Basket"],
            index=1,
        )
        if comparison_mode == "One commodity":
            preferred_b = (
                "Silver"
                if "Silver" in comparison_options
                else comparison_options[0]
            )
            commodities_b = [
                st.selectbox(
                    "Implied from",
                    options=comparison_options,
                    index=comparison_options.index(preferred_b),
                )
            ]
        else:
            basket_key = f"implied_basket_{commodity_a}"
            if basket_key not in st.session_state:
                st.session_state[basket_key] = top_ten_basket
            else:
                st.session_state[basket_key] = [
                    name
                    for name in st.session_state[basket_key]
                    if name in comparison_options
                ]
            commodities_b = st.multiselect(
                "Implied basket",
                options=comparison_options,
                wrap=True,
                key=basket_key,
            )
            all_col, top_ten_col = st.columns(2)
            with all_col:
                st.button(
                    "Select all",
                    key=f"select_all_implied_{commodity_a}",
                    on_click=set_implied_basket,
                    args=(basket_key, comparison_options),
                )
            with top_ten_col:
                st.button(
                    "Top 10",
                    key=f"select_top_ten_implied_{commodity_a}",
                    on_click=set_implied_basket,
                    args=(basket_key, top_ten_basket),
                )
        st.divider()
        st.subheader("Relative price index")
        selected_commodities = st.multiselect(
            "Relative index commodities",
            options=commodity_names,
            default=relative_defaults,
        )

    if not isinstance(date_range, (tuple, list)) or len(date_range) != 2:
        st.info("Select both dates.")
        st.stop()
    if date_range[0] > date_range[1]:
        st.error("Start date must be on or before end date.")
        st.stop()

    use_latest_quotes = date_range[1] == maximum_date
    comparison_quote_commodities = list(dict.fromkeys([commodity_a, *commodities_b]))
    quote_commodities = list(comparison_quote_commodities)
    if use_latest_quotes:
        quote_commodities.extend(selected_commodities)
    quote_commodities = list(dict.fromkeys(quote_commodities))
    latest_quotes_by_commodity = {}
    for commodity in quote_commodities:
        latest_quote = scheduled_yahoo_quotes.get(commodity)
        if latest_quote is None:
            latest_quote = latest_world_bank_price(data, commodity)
        if latest_quote is not None:
            latest_quotes_by_commodity[commodity] = latest_quote

    st.subheader("Compared Commodity Price vs Implied")
    if not commodities_b:
        st.info("Select one or more implied commodities.")
    else:
        (
            comparison_data,
            comparison_values,
            comparison_unavailable,
        ) = build_anchor_vs_reference_data(
            data, commodity_a, commodities_b, date_range[0], date_range[1]
        )
        if comparison_data.empty:
            st.warning("No overlapping monthly prices are available for this comparison.")
            if comparison_unavailable:
                st.warning(
                    "No prices in the selected period for: "
                    + ", ".join(comparison_unavailable)
                )
        else:
            if use_latest_quotes:
                latest_comparison_points = build_current_comparison_points(
                    data,
                    commodity_a,
                    commodities_b,
                    date_range[0],
                    date_range[1],
                    comparison_values,
                    latest_quotes_by_commodity,
                )
                if latest_comparison_points.empty:
                    latest_comparison_points = build_latest_comparison_points(
                        comparison_data, len(commodities_b)
                    )
            else:
                latest_comparison_points = build_latest_comparison_points(
                    comparison_data, len(commodities_b)
                )
            is_basket = comparison_mode == "Basket"
            implied_label = (
                f"Basket-implied {commodity_a}"
                if is_basket
                else f"{commodities_b[0]}-implied {commodity_a}"
            )
            compared_label = f"{commodity_a} price"
            comparison_data.loc[
                comparison_data["line_type"] == "Actual A", "line_type"
            ] = compared_label
            comparison_data.loc[
                comparison_data["line_type"] != compared_label, "line_type"
            ] = implied_label
            comparison_title = f"{compared_label} vs {implied_label}"
            comparison_figure = px.line(
                comparison_data,
                x="observation_date",
                y="display_price",
                color="line_type",
                hover_data={
                    "observation_date": "|%Y-%m",
                    "display_price": ":.2f",
                    "display_quote_unit": True,
                    "price_A": False,
                    "quote_unit_A": False,
                    "anchor_index": False,
                    "reference_index": False,
                    "reference_component_count": False,
                    "historical_median_A_index_per_reference_index": False,
                },
                labels={
                    "observation_date": "Month",
                    "display_price": "Price",
                    "display_quote_unit": "Unit",
                    "line_type": "Series",
                },
                title=comparison_title,
            )
            comparison_figure.update_layout(
                legend_title_text="Series", hovermode="x unified"
            )
            for _, point in latest_comparison_points.iterrows():
                is_actual = point["marker_type"] == "actual"
                comparison_figure.add_trace(
                    go.Scatter(
                        x=[point["observation_date"]],
                        y=[point["display_price"]],
                        mode="markers",
                        name=(
                            "Latest compared price"
                            if is_actual
                            else "Latest implied"
                        ),
                        marker={
                            "symbol": "triangle-up" if is_actual else "diamond",
                            "size": 12,
                            "color": "#e45756" if is_actual else "#7a5195",
                            "line": {"color": "white", "width": 1},
                        },
                        customdata=[
                            [point["marker_detail"], point["display_quote_unit"]]
                        ],
                        hovertemplate=(
                            "<b>%{fullData.name}</b><br>"
                            "%{x|%b %d, %Y}<br>"
                            "%{y:.2f} %{customdata[1]} · %{customdata[0]}"
                            "<extra></extra>"
                        ),
                    )
                )
            st.plotly_chart(comparison_figure, width="stretch")
            if use_latest_quotes:
                st.caption(
                    "Monthly history; latest markers use Yahoo closes where "
                    "available, with World Bank fallback."
                )
            else:
                st.caption(
                    "World Bank monthly only. Markers use the latest observation "
                    "on or before the selected end date."
                )

            actual_markers = latest_comparison_points[
                latest_comparison_points["marker_type"] == "actual"
            ]
            if actual_markers.empty:
                st.info(f"No latest price is available for {commodity_a}.")
            implied_markers = latest_comparison_points[
                latest_comparison_points["marker_type"] == "implied"
            ]
            if not implied_markers.empty:
                marker = implied_markers.iloc[0]
                if (
                    marker["reference_component_count"]
                    < marker["selected_reference_count"]
                ):
                    st.warning(
                        "Latest implied price uses only references with available "
                        "prices and historical data."
                    )
            elif not latest_comparison_points.empty:
                st.warning("No latest price is available for the selected references.")

            summary_columns = [
                "latest_common_month",
                "actual_price_A",
                "implied_price_A",
                "quote_unit_A",
                "reference_index",
                "reference_component_count",
            ]
            summary_labels = comparison_values[summary_columns].rename(
                columns={
                    "latest_common_month": "Latest month",
                    "actual_price_A": "Compared price",
                    "implied_price_A": "Implied price",
                    "quote_unit_A": "Unit",
                    "reference_index": "Reference index",
                    "reference_component_count": "References used",
                }
            )
            st.dataframe(summary_labels, width="stretch", hide_index=True)

    st.subheader("Relative price index")
    if not selected_commodities:
        st.info("Select commodities to chart.")
    else:
        chart_data, unavailable = build_indexed_data(
            data, selected_commodities, date_range[0], date_range[1]
        )
        if chart_data.empty:
            st.warning("No valid monthly prices are available for the selected series.")
        else:
            figure = px.line(
                chart_data,
                x="observation_date",
                y="indexed_price",
                color="commodity",
                hover_data={
                    "observation_date": "|%Y-%m",
                    "indexed_price": ":.1f",
                    "price_usd": ":.2f",
                    "quote_unit": True,
                    "benchmark_id": False,
                },
                labels={
                    "observation_date": "Month",
                    "indexed_price": "Index (start = 100)",
                    "commodity": "Commodity",
                    "price_usd": "Price",
                    "quote_unit": "Unit",
                },
                title="Relative price index",
            )
            figure.update_layout(legend_title_text="Commodity", hovermode="x unified")
            latest_index_points = build_latest_index_points(
                chart_data,
                latest_quotes_by_commodity if use_latest_quotes else None,
            )
            if not latest_index_points.empty:
                line_colors = {trace.name: trace.line.color for trace in figure.data}
                figure.add_trace(
                    go.Scatter(
                        x=latest_index_points["observation_date"],
                        y=latest_index_points["indexed_price"],
                        mode="markers",
                        name="Latest price",
                        marker={
                            "symbol": "diamond",
                            "size": 10,
                            "color": [
                                line_colors.get(commodity, "#000000")
                                for commodity in latest_index_points["commodity"]
                            ],
                            "line": {"color": "white", "width": 1},
                        },
                        customdata=latest_index_points[
                            [
                                "commodity",
                                "latest_close_usd",
                                "quote_unit",
                                "as_of_date",
                                "source_label",
                            ]
                        ].to_numpy(),
                        hovertemplate=(
                            "<b>%{customdata[0]}</b><br>"
                            "%{customdata[3]}<br>"
                            "%{customdata[1]:.2f} %{customdata[2]}<br>"
                            "%{customdata[4]}<br>"
                            "Index %{y:.1f}<extra></extra>"
                        ),
                    )
                )
            st.plotly_chart(figure, width="stretch")
            if use_latest_quotes:
                st.caption(
                    "Monthly prices indexed to 100 at the start; latest markers "
                    "use Yahoo closes where available, with World Bank fallback."
                )
            else:
                st.caption(
                    "World Bank monthly prices indexed to 100 at the start. "
                    "Diamonds mark each series' latest observation in the selected range."
                )
            if unavailable:
                st.warning("No valid prices for: " + ", ".join(unavailable))
            missing_latest = [
                commodity
                for commodity in selected_commodities
                if commodity not in set(latest_index_points["commodity"])
            ]
            if missing_latest:
                st.warning(
                    "No monthly observation in the selected range for: "
                    + ", ".join(missing_latest)
                )
            with st.expander("Monthly observations"):
                st.dataframe(
                    chart_data[
                        [
                            "observation_date",
                            "commodity",
                            "price_usd",
                            "quote_unit",
                            "indexed_price",
                        ]
                    ].sort_values(["observation_date", "commodity"]),
                    width="stretch",
                    hide_index=True,
                )

    st.subheader("Latest available prices")
    st.caption(
        "Scheduled Yahoo futures closes, independent of the selected date range; "
        "World Bank monthly fallback where available."
    )
    latest_quotes = [
        latest_quotes_by_commodity[commodity]
        for commodity in comparison_quote_commodities
        if commodity in latest_quotes_by_commodity
    ]
    if latest_quotes:
        latest_quotes_frame = pd.DataFrame(latest_quotes).rename(
            columns={
                "commodity": "Commodity",
                "latest_close_usd": "Price",
                "quote_unit": "Unit",
                "as_of_date": "Date",
                "ticker": "Ticker",
                "contract": "Contract / series",
                "benchmark": "Benchmark",
                "source": "Source",
                "retrieved_at_utc": "Retrieved",
            }
        )
        st.dataframe(latest_quotes_frame, width="stretch", hide_index=True)
    if quote_errors:
        st.error(
            "Scheduled Yahoo latest-close data is unavailable or stale; World Bank "
            "fallback was used where available: "
            + "; ".join(quote_errors)
        )


def main() -> None:
    st.set_page_config(page_title="Commodity Prices", layout="wide")
    render_dashboard()


if __name__ == "__main__":
    main()
