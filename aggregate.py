from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path

from ingest import ga, ga_traffic, ga_video, gam, linkedin, meta, piano_csv_gz, piano_xlsx, youtube
from ingest.common import ensure_dir, resolve_path, warn
from pipeline_paths import DEFAULT_CONFIG_PATH, ensure_project_dirs, load_config, run_output_dir, snapshot_config


def ordinal(value: int) -> str:
    if 10 <= value % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


def format_date_range(config: dict) -> str:
    start = datetime.fromisoformat(config["flight_start"]).date()
    end = datetime.fromisoformat(config["flight_end"]).date()
    return f"{ordinal(start.day)} {start.strftime('%B %Y')} to {ordinal(end.day)} {end.strftime('%B %Y')} | Markets: {config.get('markets', '')}"


def archive_previous_json(config: dict, cycle_output_dir: Path) -> None:
    output_path = cycle_output_dir / "campaign_data.json"
    if not output_path.exists():
        return
    archive_root = ensure_dir(Path("previous_cycles") / cycle_output_dir.parent.name)
    archive_path = archive_root / f"{cycle_output_dir.name}_campaign_data.json"
    if archive_path.exists():
        return
    archive_path.write_text(output_path.read_text(encoding="utf-8"), encoding="utf-8")


def merge_results(parts: list[dict]) -> dict:
    result: dict = {}
    for part in parts:
        for key, value in part.items():
            if key == "completion_quartiles" and isinstance(value, dict):
                result.setdefault(key, {"q25": 0, "q50": 0, "q75": 0, "full": 0})
                for quartile_key, quartile_value in value.items():
                    result[key][quartile_key] = int(result[key].get(quartile_key, 0)) + int(quartile_value)
            else:
                result[key] = value
    return result


def _merge_clip_lists(piano_list: list, ga_list: list) -> list:
    """Merge Piano and GA videos_by_clip lists by clip title (case-insensitive)."""
    merged: list[list] = []
    for rows in (piano_list, ga_list):
        for row in rows:
            if len(row) < 2:
                continue
            title, count = str(row[0]), int(row[1])
            match = None
            for existing in merged:
                if SequenceMatcher(None, title.lower(), str(existing[0]).lower()).ratio() >= 0.85:
                    match = existing
                    break
            if match is None:
                merged.append([title, count])
            else:
                match[1] = int(match[1]) + count
                if len(title) > len(str(match[0])):
                    match[0] = title
    merged.sort(key=lambda r: r[1], reverse=True)
    return merged


def build_campaign_data(config: dict, merged: dict) -> dict:
    social_total = int(
        merged.get("meta_impressions", 0)
        + merged.get("youtube_impressions", 0)
        + merged.get("linkedin_impressions", 0)
    )
    social_target = int(config.get("kpis", {}).get("social_impressions") or 0)
    social_pacing_pct = round((social_total / social_target) * 100, 1) if social_target else 0.0

    ga_mode = config.get("platforms", {}).get("ga_mode", "events_only")

    piano_page_views = int(merged.get("page_views", 0))
    ga_page_views = int(merged.get("ga_page_views", 0))
    piano_visitors = int(merged.get("visitors", 0))
    ga_users = int(merged.get("ga_users", 0))
    piano_visits = int(merged.get("visits", 0))
    ga_sessions = int(merged.get("ga_sessions", 0))

    if ga_mode == "combined":
        total_page_views = piano_page_views + ga_page_views
        total_visitors = piano_visitors + ga_users
        total_visits = piano_visits + ga_sessions
    elif ga_mode == "standalone":
        total_page_views = ga_page_views
        total_visitors = ga_users
        total_visits = ga_sessions
    else:
        total_page_views = piano_page_views
        total_visitors = piano_visitors
        total_visits = piano_visits

    piano_playbacks = int(merged.get("video_playbacks", 0))
    ga_playbacks = int(merged.get("ga_video_playbacks", 0))
    piano_full = int(merged.get("full_playbacks", 0))
    ga_full = int(merged.get("ga_full_playbacks", 0))
    piano_quartiles = merged.get("completion_quartiles", {}) or {}
    ga_quartiles = merged.get("ga_completion_quartiles", {}) or {}

    if ga_mode == "combined":
        total_playbacks = piano_playbacks + ga_playbacks
        total_full = piano_full + ga_full
        merged_quartiles = {
            "q25": int(piano_quartiles.get("q25", 0)) + int(ga_quartiles.get("q25", 0)),
            "q50": int(piano_quartiles.get("q50", 0)) + int(ga_quartiles.get("q50", 0)),
            "q75": int(piano_quartiles.get("q75", 0)) + int(ga_quartiles.get("q75", 0)),
            "full": int(piano_quartiles.get("full", 0)) + int(ga_quartiles.get("full", 0)),
        }
    elif ga_mode == "standalone":
        total_playbacks = ga_playbacks
        total_full = ga_full
        merged_quartiles = {k: int(ga_quartiles.get(k, 0)) for k in ("q25", "q50", "q75", "full")}
    else:
        total_playbacks = piano_playbacks
        total_full = piano_full
        merged_quartiles = {k: int(piano_quartiles.get(k, 0)) for k in ("q25", "q50", "q75", "full")}

    playbacks = total_playbacks
    full_playbacks = total_full
    completion_rate = round((full_playbacks / playbacks) * 100, 1) if playbacks else 0.0

    today = date.today()
    flight_start = datetime.fromisoformat(config["flight_start"]).date()
    flight_end = datetime.fromisoformat(config["flight_end"]).date()
    days_total = max((flight_end - flight_start).days, 1)
    days_elapsed = min(max((today - flight_start).days, 0), days_total)
    expected_pacing_pct = round((days_elapsed / days_total) * 100, 1) if days_total else 0.0

    return {
        "meta": {
            "campaign_title": config["campaign_title"],
            "subtitle": config.get("subtitle", ""),
            "client_name": config.get("client_name", ""),
            "date_range": format_date_range(config),
            "report_type": config.get("report_type", ""),
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "flight_start": config["flight_start"],
            "flight_end": config["flight_end"],
        },
        "content": {
            "page_views": int(total_page_views),
            "visitors": int(total_visitors),
            "visits": int(total_visits),
            "avg_time_on_page": f"{round(float(merged.get('avg_time_on_page_seconds', 0.0)), 1)}s",
            "video_playbacks": playbacks,
            "full_playbacks": full_playbacks,
            "completion_rate_pct": completion_rate,
            "completion_funnel": {
                "total": playbacks,
                **merged_quartiles,
            },
            "videos_by_clip": _merge_clip_lists(
                merged.get("videos_by_clip", []),
                merged.get("ga_videos_by_clip", []) if ga_mode in ("combined", "standalone") else [],
            ),
            "source_breakdown": {
                "piano_page_views": piano_page_views,
                "ga_page_views": ga_page_views,
                "piano_playbacks": piano_playbacks,
                "ga_playbacks": ga_playbacks,
                "ga_mode": ga_mode,
            },
        },
        "social": {
            "meta_total": int(merged.get("meta_impressions", 0)),
            "meta_video": int(merged.get("meta_video_impressions", 0)),
            "meta_traffic": int(merged.get("meta_traffic_impressions", 0)),
            "meta_spend": round(float(merged.get("meta_spend", 0.0)), 2),
            "meta_currency": merged.get("meta_currency", ""),
            "youtube_total": int(merged.get("youtube_impressions", 0)),
            "youtube_us": int(merged.get("youtube_us_impressions", 0)),
            "youtube_canada": int(merged.get("youtube_canada_impressions", 0)),
            "youtube_spend": round(float(merged.get("youtube_spend", 0.0)), 2),
            "youtube_currency": merged.get("youtube_currency", ""),
            "linkedin_total": int(merged.get("linkedin_impressions", 0)),
            "linkedin_clicks": int(merged.get("linkedin_clicks", 0)),
            "linkedin_ctr": round(float(merged.get("linkedin_ctr", 0.0)), 2),
            "linkedin_spend": round(float(merged.get("linkedin_spend", 0.0)), 2),
            "linkedin_currency": merged.get("linkedin_currency", ""),
            "grand_total": social_total,
            "kpi_target": social_target,
            "pacing_pct": social_pacing_pct,
            "expected_pacing_pct": expected_pacing_pct,
            "days_elapsed": days_elapsed,
            "days_total": days_total,
            "meta_by_country": merged.get("meta_by_country", []),
            "meta_video_funnel": merged.get("meta_video_funnel", {"plays": 0, "q25": 0, "q50": 0, "q75": 0, "full": 0}),
        },
        "audience": {
            "top_countries": merged.get("top_countries_by_views", []),
            "devices": merged.get("devices", []),
            "traffic_sources": merged.get("traffic_sources", []),
            "ga_tile_expansions": int(merged.get("ga_tile_expansions", 0)),
            "ga_scroll_depth_avg_pct": round(float(merged.get("ga_scroll_depth_avg_pct", 0.0)), 1),
            "ga_clicks_total": int(merged.get("ga_clicks_total", 0)),
        },
        "gam": {
            "total_impressions": int(merged.get("gam_impressions", 0)),
            "total_clicks": int(merged.get("gam_clicks", 0)),
            "by_line_item": merged.get("gam_by_line_item", []),
            "by_creative_type": merged.get("gam_by_creative_type", []),
            "top_creatives": merged.get("gam_top_creatives", []),
            "creatives_full": merged.get("gam_creatives_full", []),
            "unmapped_impressions": int(merged.get("gam_unmapped_impressions", 0)),
        },
    }


def run_sanity_checks(config: dict, merged: dict, campaign_data: dict) -> list[tuple[str, bool]]:
    checks: list[tuple[str, bool]] = []

    for key, path_str in config.get("inputs", {}).items():
        path = resolve_path(path_str)
        if path and not path.exists():
            warn(f"Input file missing for '{key}': {path}")

    social_pacing = float(campaign_data["social"]["pacing_pct"])
    expected_pacing = float(campaign_data["social"]["expected_pacing_pct"])
    if social_pacing < expected_pacing * 0.5:
        warn("Social pacing significantly under expected")
        checks.append(("Social pacing significantly under expected", False))
    else:
        checks.append(("Social pacing within expected range", True))

    if campaign_data["social"]["grand_total"] == 0:
        warn("No social data found - check input files")
        checks.append(("Social data present", False))
    else:
        checks.append(("Social data present", True))

    if campaign_data["content"]["page_views"] == 0:
        ga_mode = config.get("platforms", {}).get("ga_mode", "events_only")
        sources_expected = []
        if config.get("platforms", {}).get("piano_format"):
            sources_expected.append("Piano")
        if ga_mode in ("standalone", "combined"):
            sources_expected.append("GA")
        warn(f"No page view data - check {' and '.join(sources_expected) or 'input'} input")
        checks.append(("Page view data present", False))
    else:
        checks.append(("Page view data present", True))

    if int(merged.get("gam_impressions", 0)) > 50000000:
        warn("GAM impressions unusually high - verify Order ID filter")
        checks.append(("GAM impressions within expected range", False))
    else:
        checks.append(("GAM impressions within expected range", True))

    gam_total = int(campaign_data["gam"]["total_impressions"])
    gam_unmapped = int(campaign_data["gam"]["unmapped_impressions"])
    if gam_total > 0:
        unmapped_pct = (gam_unmapped / gam_total) * 100
        if unmapped_pct > 5.0:
            warn(f"GAM creative-type classifier: {unmapped_pct:.1f}% of impressions bucketed as 'Other'. A new creative size may need adding to SIZE_TO_BUCKET.")
            checks.append(("GAM creative-type coverage >= 95%", False))
        else:
            checks.append(("GAM creative-type coverage >= 95%", True))

    return checks


def print_summary(campaign_data: dict, checks: list[tuple[str, bool]]) -> None:
    rows = [
        ("Page Views", campaign_data["content"]["page_views"]),
        ("Visitors", campaign_data["content"]["visitors"]),
        ("Video Playbacks", campaign_data["content"]["video_playbacks"]),
        ("Full Playbacks", campaign_data["content"]["full_playbacks"]),
        ("Social Total", campaign_data["social"]["grand_total"]),
        ("Social KPI", campaign_data["social"]["kpi_target"]),
        ("Social Pacing %", campaign_data["social"]["pacing_pct"]),
        ("GAM Impressions", campaign_data["gam"]["total_impressions"]),
        ("GA Tile Expansions", campaign_data["audience"]["ga_tile_expansions"]),
    ]
    print("")
    print("Summary")
    print("-" * 52)
    for label, value in rows:
        print(f"{label:<24} {value}")
    print("-" * 52)
    for label, passed in checks:
        symbol = "✓" if passed else "⚠"
        print(f"{symbol} {label}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="Path to the campaign config JSON.")
    parser.add_argument("--output-root", default="outputs", help="Base output directory for all campaign runs.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ensure_project_dirs()
    config = load_config(args.config)
    persisted_config = dict(config)
    cycle_output_dir = ensure_dir(run_output_dir(config, args.output_root))
    archive_previous_json(config, cycle_output_dir)
    config["_output_dir"] = str(cycle_output_dir)
    config["_config_path"] = str(Path(args.config).resolve())
    snapshot_config(persisted_config, cycle_output_dir / "config_snapshot.json")

    parts: list[dict] = []
    piano_format = str(config.get("platforms", {}).get("piano_format", "")).lower()
    if piano_format == "csv.gz":
        parts.append(piano_csv_gz.load(config))
    else:
        parts.append(piano_xlsx.load(config))

    social_platforms = set(config.get("platforms", {}).get("social", []))
    if "meta" in social_platforms:
        parts.append(meta.load(config))
    if "youtube" in social_platforms:
        parts.append(youtube.load(config))
    if "linkedin" in social_platforms or config.get("platforms", {}).get("linkedin"):
        parts.append(linkedin.load(config))
    if config.get("platforms", {}).get("gam"):
        parts.append(gam.load(config))
    if config.get("platforms", {}).get("ga"):
        ga_mode = config.get("platforms", {}).get("ga_mode", "events_only")
        parts.append(ga.load(config))
        if ga_mode in ("standalone", "combined"):
            parts.append(ga_traffic.load(config))
            parts.append(ga_video.load(config))

    merged = merge_results(parts)
    campaign_data = build_campaign_data(config, merged)
    checks = run_sanity_checks(config, merged, campaign_data)

    output_path = cycle_output_dir / "campaign_data.json"
    output_path.write_text(json.dumps(campaign_data, indent=2), encoding="utf-8")
    print_summary(campaign_data, checks)
    print(f"Run Output Directory      {cycle_output_dir}")


if __name__ == "__main__":
    main()
