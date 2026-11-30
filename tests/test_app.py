import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from app import (
    build_anchor_vs_reference_data,
    build_current_comparison_points,
    build_indexed_data,
    build_latest_comparison_points,
    build_latest_index_points,
    implied_basket_choices,
    load_latest_yahoo_quotes,
    latest_price_in_monthly_unit,
    latest_world_bank_price,
)


def sample_prices() -> pd.DataFrame:
    rows = []
    for commodity, prices, quote_unit in [
        ("A", [100, 150, 200], "unit A"),
        ("B", [200, 300, 500], "unit B"),
        ("C", [50, 100, 250], "unit C"),
    ]:
        for month, price in zip(
            pd.date_range("2020-01-01", periods=3, freq="MS"), prices
        ):
            rows.append(
                {
                    "commodity": commodity,
                    "benchmark_id": f"benchmark_{commodity}",
                    "observation_date": month,
                    "price_usd": price,
                    "quote_unit": quote_unit,
                }
            )
    return pd.DataFrame(rows)


class LatestYahooQuoteSnapshotTests(unittest.TestCase):
    def test_loads_fresh_quotes_and_uses_partial_snapshot_errors(self) -> None:
        snapshot = {
            "quotes": {
                "Gold": {
                    "latest_close_usd": 2000,
                    "quote_unit": "USD per troy ounce",
                    "as_of_date": "2024-01-01",
                    "source": "Yahoo Finance futures",
                    "retrieved_at_utc": "2024-01-01T12:00:00+00:00",
                },
                "Silver": {
                    "latest_close_usd": 25,
                    "quote_unit": "USD per troy ounce",
                    "as_of_date": "2023-12-29",
                    "source": "Yahoo Finance futures",
                    "retrieved_at_utc": "2023-12-30T12:00:00+00:00",
                },
            },
            "errors": {"WTI crude oil": "Yahoo temporarily unavailable"},
        }
        with tempfile.TemporaryDirectory() as directory:
            snapshot_path = Path(directory) / "latest_futures.json"
            snapshot_path.write_text(json.dumps(snapshot), encoding="utf-8")

            quotes, errors = load_latest_yahoo_quotes(
                str(snapshot_path), pd.Timestamp("2024-01-02T00:00:00Z")
            )

        self.assertIn("Gold", quotes)
        self.assertNotIn("Silver", quotes)
        self.assertTrue(any("WTI crude oil" in error for error in errors))
        self.assertTrue(any("Silver" in error for error in errors))

    def test_missing_snapshot_returns_world_bank_fallback_warning(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            quotes, errors = load_latest_yahoo_quotes(
                str(Path(directory) / "missing.json")
            )

        self.assertEqual(quotes, {})
        self.assertTrue(any("missing" in error for error in errors))


class AnchorVsReferenceDataTests(unittest.TestCase):
    def test_implied_basket_choices_exclude_compared_commodity(self) -> None:
        all_options, top_ten = implied_basket_choices(
            ["Brent crude oil", "Gold", "Silver", "Copper"],
            "Brent crude oil",
        )

        self.assertEqual(all_options, ["Gold", "Silver", "Copper"])
        self.assertEqual(top_ten, ["Copper", "Silver"])

    def test_single_reference_implies_anchor_price(self) -> None:
        chart, summary, unavailable = build_anchor_vs_reference_data(
            sample_prices(), "A", ["B"], "2020-01-01", "2020-03-01"
        )

        self.assertEqual(unavailable, [])
        self.assertEqual(summary.loc[0, "historical_median_A_index_per_reference_index"], 1)
        self.assertEqual(summary.loc[0, "actual_price_A"], 200)
        self.assertEqual(summary.loc[0, "reference_index"], 250)
        self.assertEqual(summary.loc[0, "implied_price_A"], 250)
        self.assertEqual(summary.loc[0, "reference_component_count"], 1)

        latest_actual = chart[
            (chart["line_type"] == "Actual A")
            & (chart["observation_date"] == pd.Timestamp("2020-03-01"))
        ]
        latest_implied = chart[
            (chart["line_type"] == "Reference-implied A")
            & (chart["observation_date"] == pd.Timestamp("2020-03-01"))
        ]
        self.assertEqual(latest_actual.iloc[0]["display_price"], 200)
        self.assertEqual(latest_implied.iloc[0]["display_price"], 250)
        self.assertEqual(latest_implied.iloc[0]["display_quote_unit"], "unit A")

    def test_basket_uses_equal_weighted_normalized_prices(self) -> None:
        _, summary, unavailable = build_anchor_vs_reference_data(
            sample_prices(), "A", ["B", "C"], "2020-01-01", "2020-03-01"
        )

        self.assertEqual(unavailable, [])
        self.assertAlmostEqual(
            summary.loc[0, "historical_median_A_index_per_reference_index"],
            6 / 7,
        )
        self.assertEqual(summary.loc[0, "reference_index"], 375)
        self.assertAlmostEqual(summary.loc[0, "implied_price_A"], 2250 / 7)
        self.assertEqual(summary.loc[0, "reference_component_count"], 2)

    def test_missing_component_observation_uses_available_members(self) -> None:
        data = sample_prices()
        missing_month = (
            (data["commodity"] == "C")
            & (data["observation_date"] == pd.Timestamp("2020-02-01"))
        )
        data = data.loc[~missing_month]

        chart, _, unavailable = build_anchor_vs_reference_data(
            data, "A", ["B", "C"], "2020-01-01", "2020-03-01"
        )
        implied_february = chart[
            (chart["line_type"] == "Reference-implied A")
            & (chart["observation_date"] == pd.Timestamp("2020-02-01"))
        ]

        self.assertEqual(unavailable, [])
        self.assertEqual(implied_february.iloc[0]["reference_index"], 150)
        self.assertEqual(implied_february.iloc[0]["reference_component_count"], 1)

    def test_no_overlapping_anchor_and_reference_dates_returns_empty(self) -> None:
        data = pd.DataFrame(
            [
                {
                    "commodity": "A",
                    "observation_date": pd.Timestamp("2020-01-01"),
                    "price_usd": 100,
                    "quote_unit": "unit A",
                },
                {
                    "commodity": "B",
                    "observation_date": pd.Timestamp("2020-02-01"),
                    "price_usd": 200,
                    "quote_unit": "unit B",
                },
            ]
        )

        chart, summary, _ = build_anchor_vs_reference_data(
            data, "A", ["B"], "2020-01-01", "2020-02-01"
        )

        self.assertTrue(chart.empty)
        self.assertTrue(summary.empty)

    def test_index_marker_uses_last_month_inside_selected_range(self) -> None:
        data = sample_prices()
        latest = latest_world_bank_price(data, "A")
        indexed, _ = build_indexed_data(
            data, ["A"], "2020-01-01", "2020-02-15"
        )
        markers = build_latest_index_points(indexed)

        self.assertEqual(latest["source"], "World Bank Pink Sheet")
        self.assertEqual(latest["as_of_date"], "2020-03-01")
        self.assertEqual(markers.loc[0, "observation_date"], pd.Timestamp("2020-02-01"))
        self.assertEqual(markers.loc[0, "indexed_price"], 150)

    def test_comparison_markers_use_monthly_data_within_selected_range(self) -> None:
        data = sample_prices()
        chart, _, _ = build_anchor_vs_reference_data(
            data, "A", ["B"], "2020-01-01", "2020-02-15"
        )
        markers = build_latest_comparison_points(chart, 1)

        actual = markers.loc[markers["marker_type"] == "actual"].iloc[0]
        implied = markers.loc[markers["marker_type"] == "implied"].iloc[0]
        self.assertEqual(actual["display_price"], 150)
        self.assertEqual(implied["display_price"], 150)
        self.assertEqual(actual["observation_date"], pd.Timestamp("2020-02-01"))
        self.assertEqual(implied["observation_date"], pd.Timestamp("2020-02-01"))
        self.assertEqual(actual["marker_detail"], "World Bank monthly")

    def test_latest_date_index_marker_uses_yahoo_quote(self) -> None:
        indexed, _ = build_indexed_data(
            sample_prices(), ["A"], "2020-01-01", "2020-03-01"
        )
        quote = {
            "latest_close_usd": 300,
            "quote_unit": "unit A",
            "as_of_date": "2020-04-01",
            "source": "Yahoo Finance futures",
        }

        marker = build_latest_index_points(indexed, {"A": quote}).iloc[0]

        self.assertEqual(marker["observation_date"], pd.Timestamp("2020-04-01"))
        self.assertEqual(marker["indexed_price"], 300)
        self.assertEqual(marker["source_label"], "Yahoo")

    def test_latest_date_comparison_markers_use_yahoo_quotes(self) -> None:
        data = sample_prices()
        _, summary, _ = build_anchor_vs_reference_data(
            data, "A", ["B"], "2020-01-01", "2020-03-01"
        )
        quotes = {
            "A": {
                "latest_close_usd": 300,
                "quote_unit": "unit A",
                "as_of_date": "2020-04-01",
                "source": "Yahoo Finance futures",
            },
            "B": {
                "latest_close_usd": 400,
                "quote_unit": "unit B",
                "as_of_date": "2020-04-01",
                "source": "Yahoo Finance futures",
            },
        }

        markers = build_current_comparison_points(
            data,
            "A",
            ["B"],
            "2020-01-01",
            "2020-03-01",
            summary,
            quotes,
        )

        actual = markers.loc[markers["marker_type"] == "actual"].iloc[0]
        implied = markers.loc[markers["marker_type"] == "implied"].iloc[0]
        self.assertEqual(actual["display_price"], 300)
        self.assertEqual(implied["display_price"], 200)
        self.assertEqual(actual["observation_date"], pd.Timestamp("2020-04-01"))
        self.assertEqual(actual["marker_detail"], "Yahoo")
        self.assertIn("Yahoo", implied["marker_detail"])

    def test_yahoo_copper_close_is_converted_to_metric_tonnes(self) -> None:
        converted = latest_price_in_monthly_unit(
            "Copper",
            {
                "latest_close_usd": 4,
                "source": "Yahoo Finance futures",
            },
        )

        self.assertAlmostEqual(converted, 4 * 2204.6226218488)


if __name__ == "__main__":
    unittest.main()
