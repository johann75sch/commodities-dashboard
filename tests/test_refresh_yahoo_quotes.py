import unittest

from latest_futures import YAHOO_FUTURES
from refresh_yahoo_quotes import collect_latest_quotes


class CollectLatestQuotesTests(unittest.TestCase):
    def test_preserves_successful_quotes_when_some_fetches_fail(self) -> None:
        def fetch_quote(commodity: str) -> dict[str, object]:
            if commodity == "Gold":
                return {"commodity": commodity}
            raise ValueError("quote unavailable")

        quotes, errors = collect_latest_quotes(fetch_quote)

        self.assertEqual(quotes, {"Gold": {"commodity": "Gold"}})
        self.assertEqual(len(errors), len(YAHOO_FUTURES) - 1)

    def test_raises_when_no_quotes_can_be_fetched(self) -> None:
        def fetch_quote(commodity: str) -> dict[str, object]:
            raise ValueError(f"{commodity} unavailable")

        with self.assertRaisesRegex(RuntimeError, "Yahoo returned no completed"):
            collect_latest_quotes(fetch_quote)


if __name__ == "__main__":
    unittest.main()
