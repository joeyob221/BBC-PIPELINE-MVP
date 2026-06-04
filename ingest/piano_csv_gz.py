from __future__ import annotations

import re
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

from ingest.common import categorize_utm_source as _categorize_source
from ingest.common import engaged_time_per_page, ensure_dir, extract_utm_source, filter_by_flight, filter_frame_by_exact_url_base, normalize_columns, percentage_by_column, resolve_path, safe_read_csv, sum_by_column, to_numeric


def _extract_clip_title(value: object) -> str:
    text = str(value or "")
    match = re.search(r"name=(.*?)~", text)
    return match.group(1).strip() if match else text.strip() or "Unknown Clip"


def _merge_titles(title_counts: list[tuple[str, int]]) -> list[list[object]]:
    merged: list[dict[str, object]] = []
    for raw_title, count in title_counts:
        title = raw_title.strip() or "Unknown Clip"
        matched = None
        for existing in merged:
            ratio = SequenceMatcher(None, title.lower(), str(existing["title"]).lower()).ratio()
            if ratio >= 0.85:
                matched = existing
                break
        if matched is None:
            merged.append({"title": title, "count": int(count)})
            continue
        matched["count"] = int(matched["count"]) + int(count)
        if len(title) > len(str(matched["title"])):
            matched["title"] = title
    merged.sort(key=lambda item: int(item["count"]), reverse=True)
    return [[str(item["title"]), int(item["count"])] for item in merged]


def _videos_by_clip(video_df: pd.DataFrame, clip_col: str | None, playbacks_col: str | None) -> list[list[object]]:
    if video_df.empty or not clip_col or not playbacks_col:
        return []

    working = video_df[[clip_col, playbacks_col]].copy()
    working["clip_title"] = working[clip_col].apply(_extract_clip_title)

    clip_id_col = "AV Content - Title" if "AV Content - Title" in video_df.columns else None
    if clip_id_col:
        working["clip_id"] = video_df[clip_id_col].astype(str).fillna("").str.strip()
        working["clip_key"] = working["clip_id"].where(working["clip_id"].ne(""), working["clip_title"])

        grouped = working.groupby("clip_key", dropna=False)[playbacks_col].sum().sort_values(ascending=False)
        rows: list[list[object]] = []
        for clip_key, count in grouped.items():
            title_rows = working[working["clip_key"] == clip_key]
            title_counts = title_rows["clip_title"].value_counts()
            display_title = str(title_counts.index[0]).strip() if not title_counts.empty else str(clip_key).strip()
            rows.append([display_title or "Unknown Clip", int(count)])
        return rows

    aggregated = working.groupby("clip_title")[playbacks_col].sum().sort_values(ascending=False).items()
    return _merge_titles([(title, int(count)) for title, count in aggregated])


def load(config: dict) -> dict:
    inputs = config.get("inputs", {})
    flight_start = config["flight_start"]
    flight_end = config["flight_end"]

    page_path = resolve_path(inputs.get("piano_page"))
    video_path = resolve_path(inputs.get("piano_video"))

    page_df = normalize_columns(safe_read_csv(page_path, compression="infer")) if page_path else pd.DataFrame()
    video_df = normalize_columns(safe_read_csv(video_path, compression="infer")) if video_path else pd.DataFrame()

    page_df = filter_by_flight(page_df, flight_start, flight_end)
    video_df = filter_by_flight(video_df, flight_start, flight_end)
    page_df = filter_frame_by_exact_url_base(
        page_df,
        "URL",
        config.get("filters", {}).get("piano_page_url_exact_base"),
    )

    if not page_df.empty:
        if "URL" in page_df.columns:
            utm_sources = page_df["URL"].apply(extract_utm_source)
            page_df["UTM_Category"] = utm_sources.apply(_categorize_source)
            if "Source" in page_df.columns:
                fallback_mask = utm_sources.eq("")
                page_df.loc[fallback_mask, "UTM_Category"] = page_df.loc[fallback_mask, "Source"].apply(_categorize_source)
        elif "Source" in page_df.columns:
            page_df["UTM_Category"] = page_df["Source"].apply(_categorize_source)
        else:
            page_df["UTM_Category"] = "Organic / Direct"

    page_views_col = "Page views" if "Page views" in page_df.columns else None
    visitors_col = "Visitors" if "Visitors" in page_df.columns else None
    visits_col = "Visits" if "Visits" in page_df.columns else None
    total_time_col = "Time spent (pages)" if "Time spent (pages)" in page_df.columns else None
    avg_time_col = "Time spent (page) / page" if "Time spent (page) / page" in page_df.columns else None
    bounces_col = "Bounces" if "Bounces" in page_df.columns else None
    country_col = "Country" if "Country" in page_df.columns else None
    device_col = "Device - Type" if "Device - Type" in page_df.columns else None

    for column in [page_views_col, visitors_col, visits_col, total_time_col, avg_time_col, bounces_col]:
        if column and not page_df.empty:
            page_df[column] = to_numeric(page_df[column])

    playbacks_col = "AV - Playbacks" if "AV - Playbacks" in video_df.columns else None
    full_col = "AV - Full playbacks" if "AV - Full playbacks" in video_df.columns else None
    q25_col = "AV - Quartile 1 plays" if "AV - Quartile 1 plays" in video_df.columns else None
    q50_col = "AV - Quartile 2 plays" if "AV - Quartile 2 plays" in video_df.columns else None
    q75_col = "AV - Quartile 3 plays" if "AV - Quartile 3 plays" in video_df.columns else None
    clip_col = "AV Content - 1st level" if "AV Content - 1st level" in video_df.columns else None

    for column in [playbacks_col, full_col, q25_col, q50_col, q75_col]:
        if column and not video_df.empty:
            video_df[column] = to_numeric(video_df[column])

    videos_by_clip: list[list[object]] = []
    if not video_df.empty and clip_col and playbacks_col:
        videos_by_clip = _videos_by_clip(video_df, clip_col, playbacks_col)

    output_dir = ensure_dir(config.get("_output_dir", "outputs"))
    output_specs = [
        (output_dir / "Piano_Data_cleaned.xlsx", {"Piano Data": page_df}),
        (output_dir / "Piano_Video_cleaned.xlsx", {"Piano Video": video_df}),
    ]
    for path, sheets in output_specs:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for sheet_name, frame in sheets.items():
                if frame.empty:
                    pd.DataFrame({"Notice": ["No data available for current flight window"]}).to_excel(
                        writer, sheet_name=sheet_name, index=False
                    )
                else:
                    frame.to_excel(writer, sheet_name=sheet_name, index=False)
            if config.get("lookup", []):
                pd.DataFrame(config.get("lookup", []), columns=["Content ID", "Title", "PID"]).to_excel(
                    writer, sheet_name="Lookup", index=False
                )

    return {
        "page_views": int(page_df[page_views_col].sum()) if page_views_col else 0,
        "visitors": int(page_df[visitors_col].sum()) if visitors_col else 0,
        "visits": int(page_df[visits_col].sum()) if visits_col else 0,
        "avg_time_on_page_seconds": round(
            engaged_time_per_page(page_df, total_time_col, page_views_col, bounces_col, avg_time_col), 1
        ),
        "video_playbacks": int(video_df[playbacks_col].sum()) if playbacks_col else 0,
        "full_playbacks": int(video_df[full_col].sum()) if full_col else 0,
        "completion_quartiles": {
            "q25": int(video_df[q25_col].sum()) if q25_col else 0,
            "q50": int(video_df[q50_col].sum()) if q50_col else 0,
            "q75": int(video_df[q75_col].sum()) if q75_col else 0,
            "full": int(video_df[full_col].sum()) if full_col else 0,
        },
        "videos_by_clip": videos_by_clip,
        "top_countries_by_views": sum_by_column(page_df, country_col, page_views_col, limit=10)
        if country_col and page_views_col
        else [],
        "devices": percentage_by_column(page_df, device_col, page_views_col)
        if device_col and page_views_col
        else [],
        "traffic_sources": sum_by_column(page_df, "UTM_Category", page_views_col) if page_views_col else [],
    }
