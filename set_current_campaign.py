from __future__ import annotations

import argparse
import json
from pathlib import Path


def set_current_campaign(config: str | Path, target: str | Path = "campaign_config.json") -> dict:
    config_path = Path(config)
    target_path = Path(target)
    if not config_path.exists():
        raise SystemExit(f"Config not found: {config_path}")

    target_payload = {"config_ref": str(config_path)}
    target_path.write_text(json.dumps(target_payload, indent=2), encoding="utf-8")
    return target_payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Point campaign_config.json at a campaign config file.")
    parser.add_argument("config", help="Path to the campaign config JSON to mark as current.")
    parser.add_argument("--target", default="campaign_config.json", help="Pointer file to update.")
    args = parser.parse_args()

    payload = set_current_campaign(args.config, args.target)
    print(f"Updated {args.target} -> {payload['config_ref']}")


if __name__ == "__main__":
    main()
