from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from set_current_campaign import set_current_campaign


def parse_iso_date(value: str) -> date:
    return datetime.fromisoformat(value).date()


def compute_next_window(config: dict) -> tuple[date, date]:
    current_start = parse_iso_date(config["flight_start"])
    current_end = parse_iso_date(config["flight_end"])
    inclusive_days = (current_end - current_start).days + 1
    next_start = current_end + timedelta(days=1)
    next_end = next_start + timedelta(days=inclusive_days - 1)
    return next_start, next_end


def compute_weekly_window(config: dict) -> tuple[date, date]:
    current_end = parse_iso_date(config["flight_end"])
    next_start = current_end + timedelta(days=1)
    next_end = next_start + timedelta(days=6)
    return next_start, next_end


def update_cycle_dates(config: dict, start: date, end: date) -> dict:
    updated = dict(config)
    updated["flight_start"] = start.isoformat()
    updated["flight_end"] = end.isoformat()
    return updated


def load_raw_config(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def main() -> None:
    parser = argparse.ArgumentParser(description="Advance or set the reporting window for a campaign config.")
    parser.add_argument("config", help="Campaign config JSON to update, e.g. campaigns/lenovo.json")
    parser.add_argument("--start", help="Explicit new flight start date in YYYY-MM-DD format.")
    parser.add_argument("--end", help="Explicit new flight end date in YYYY-MM-DD format.")
    parser.add_argument(
        "--advance",
        action="store_true",
        help="Advance the campaign window by the current inclusive cycle length. This is the default when no dates are passed.",
    )
    parser.add_argument(
        "--weekly",
        action="store_true",
        help="Advance the campaign window by exactly 7 days (next start plus 6 days).",
    )
    parser.add_argument(
        "--set-current",
        action="store_true",
        help="Also point campaign_config.json at this campaign after updating dates.",
    )
    parser.add_argument(
        "--target",
        default="campaign_config.json",
        help="Pointer file to update when --set-current is used.",
    )
    args = parser.parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        raise SystemExit(f"Config not found: {config_path}")

    raw_config = load_raw_config(config_path)

    if args.start or args.end:
        if not (args.start and args.end):
            raise SystemExit("Both --start and --end are required when setting explicit dates.")
        next_start = parse_iso_date(args.start)
        next_end = parse_iso_date(args.end)
    elif args.weekly:
        next_start, next_end = compute_weekly_window(raw_config)
    else:
        next_start, next_end = compute_next_window(raw_config)

    if next_end < next_start:
        raise SystemExit("The new flight_end cannot be earlier than flight_start.")

    updated_config = update_cycle_dates(raw_config, next_start, next_end)
    config_path.write_text(json.dumps(updated_config, indent=2), encoding="utf-8")

    print(f"Updated {config_path}")
    print(f"Old window: {raw_config['flight_start']} to {raw_config['flight_end']}")
    print(f"New window: {updated_config['flight_start']} to {updated_config['flight_end']}")

    if args.set_current:
        payload = set_current_campaign(config_path, args.target)
        print(f"Updated {args.target} -> {payload['config_ref']}")


if __name__ == "__main__":
    main()
