"""Refresh and store the latest completed Yahoo futures closes."""

import json
import sys
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from latest_futures import YAHOO_FUTURES, fetch_latest_yahoo_close


OUTPUT_PATH = Path(__file__).resolve().parent / "data" / "latest_futures.json"


def collect_latest_quotes(
    fetch_quote: Callable[[str], dict[str, object]] = fetch_latest_yahoo_close,
) -> tuple[dict[str, object], dict[str, str]]:
    quotes = {}
    errors = {}
    for commodity in YAHOO_FUTURES:
        try:
            quotes[commodity] = fetch_quote(commodity)
        except (OSError, ValueError) as error:
            errors[commodity] = str(error)

    if not quotes:
        raise RuntimeError(
            "Yahoo returned no completed futures closes: "
            + "; ".join(f"{name}: {error}" for name, error in errors.items())
        )

    return quotes, errors


def write_snapshot(
    quotes: dict[str, object],
    errors: dict[str, str],
    output_path: Path = OUTPUT_PATH,
) -> None:
    snapshot = {
        "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "quotes": quotes,
        "errors": errors,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(snapshot, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(output_path)


def main() -> int:
    quotes, errors = collect_latest_quotes()
    write_snapshot(quotes, errors)
    print(f"Stored {len(quotes)} Yahoo futures closes in {OUTPUT_PATH}.")
    for commodity, error in errors.items():
        print(f"Yahoo refresh failed for {commodity}: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
