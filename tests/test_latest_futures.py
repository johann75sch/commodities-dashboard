import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from latest_futures import parse_yahoo_latest_close


class YahooLatestCloseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.exchange_timezone = ZoneInfo("America/Chicago")
        self.session_start = datetime(
            2026, 1, 5, 8, 30, tzinfo=self.exchange_timezone
        )
        self.session_end = datetime(
            2026, 1, 5, 13, 20, tzinfo=self.exchange_timezone
        )
        self.payload = {
            "chart": {
                "error": None,
                "result": [
                    {
                        "meta": {
                            "symbol": "ZC=F",
                            "instrumentType": "FUTURE",
                            "currency": "USX",
                            "exchangeTimezoneName": "America/Chicago",
                            "shortName": "Corn Futures",
                            "currentTradingPeriod": {
                                "regular": {
                                    "start": self.session_start.timestamp(),
                                    "end": self.session_end.timestamp(),
                                }
                            },
                        },
                        "timestamp": [
                            datetime(
                                2026, 1, 2, 8, 30, tzinfo=self.exchange_timezone
                            ).timestamp(),
                            datetime(
                                2026, 1, 5, 8, 30, tzinfo=self.exchange_timezone
                            ).timestamp(),
                        ],
                        "indicators": {
                            "quote": [{"close": [450.0, 462.75]}]
                        },
                    }
                ],
            }
        }

    def test_selects_last_completed_close_and_converts_cents_to_usd(self) -> None:
        quote = parse_yahoo_latest_close(
            "Corn",
            self.payload,
            now=datetime(2026, 1, 5, 11, 0, tzinfo=self.exchange_timezone),
        )

        self.assertEqual(quote["as_of_date"], "2026-01-02")
        self.assertEqual(quote["latest_close_usd"], 4.5)
        self.assertEqual(quote["quote_unit"], "USD per bushel")

    def test_includes_current_session_close_after_market_close(self) -> None:
        quote = parse_yahoo_latest_close(
            "Corn",
            self.payload,
            now=datetime(2026, 1, 5, 15, 0, tzinfo=self.exchange_timezone),
        )

        self.assertEqual(quote["as_of_date"], "2026-01-05")
        self.assertEqual(quote["latest_close_usd"], 4.6275)

    def test_rejects_unexpected_currency(self) -> None:
        self.payload["chart"]["result"][0]["meta"]["currency"] = "USD"

        with self.assertRaisesRegex(ValueError, "expected 'USX'"):
            parse_yahoo_latest_close(
                "Corn",
                self.payload,
                now=datetime(2026, 1, 5, 11, 0, tzinfo=self.exchange_timezone),
            )

    def test_rejects_unmapped_commodity(self) -> None:
        with self.assertRaisesRegex(ValueError, "No Yahoo Finance futures mapping"):
            parse_yahoo_latest_close("Rubber (RSS3)", self.payload)


if __name__ == "__main__":
    unittest.main()
