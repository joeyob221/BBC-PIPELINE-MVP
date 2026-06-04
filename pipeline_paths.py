from __future__ import annotations

import json
from pathlib import Path

from ingest.common import sanitize_client_name


DEFAULT_CONFIG_PATH = Path("campaign_config.json")


def resolve_config_path(config_path: str | Path = DEFAULT_CONFIG_PATH) -> Path:
    path = Path(config_path)
    with open(path, "r", encoding="utf-8") as handle:
        raw_config = json.load(handle)
    config_ref = raw_config.get("config_ref")
    if config_ref:
        ref_path = Path(config_ref)
        if not ref_path.is_absolute():
            ref_path = (path.parent / ref_path).resolve()
        return ref_path
    return path


def load_config(config_path: str | Path = DEFAULT_CONFIG_PATH) -> dict:
    path = resolve_config_path(config_path)
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def campaign_slug(config: dict) -> str:
    slug_source = config.get("client_name") or config.get("campaign_title") or "campaign"
    return sanitize_client_name(slug_source)


def cycle_slug(config: dict) -> str:
    return f"{config['flight_start']}_to_{config['flight_end']}"


def run_output_dir(config: dict, output_root: str | Path = "outputs") -> Path:
    return Path(output_root) / campaign_slug(config) / cycle_slug(config)


def ensure_project_dirs() -> None:
    for folder in ("inputs", "outputs", "previous_cycles", "campaigns"):
        Path(folder).mkdir(parents=True, exist_ok=True)


def snapshot_config(config: dict, destination: Path) -> None:
    destination.write_text(json.dumps(config, indent=2), encoding="utf-8")


def list_run_directories(output_root: str | Path = "outputs") -> list[dict]:
    root = Path(output_root)
    if not root.exists():
        return []

    runs: list[dict] = []
    for campaign_dir in sorted(path for path in root.iterdir() if path.is_dir()):
        for cycle_dir in sorted(path for path in campaign_dir.iterdir() if path.is_dir()):
            campaign_data_path = cycle_dir / "campaign_data.json"
            config_snapshot_path = cycle_dir / "config_snapshot.json"
            report_files = sorted(path.name for path in cycle_dir.glob("*.pdf"))

            campaign_title = campaign_dir.name
            generated_at = ""
            if campaign_data_path.exists():
                try:
                    with open(campaign_data_path, "r", encoding="utf-8") as handle:
                        payload = json.load(handle)
                    campaign_title = payload.get("meta", {}).get("campaign_title", campaign_title)
                    generated_at = payload.get("meta", {}).get("generated_at", "")
                except Exception:
                    pass

            runs.append(
                {
                    "campaign_slug": campaign_dir.name,
                    "campaign_title": campaign_title,
                    "cycle": cycle_dir.name,
                    "path": cycle_dir,
                    "generated_at": generated_at,
                    "report_files": report_files,
                    "has_campaign_data": campaign_data_path.exists(),
                    "has_config_snapshot": config_snapshot_path.exists(),
                }
            )
    return runs
