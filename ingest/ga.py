from __future__ import annotations

import pandas as pd

from ingest.common import find_column_any, normalize_columns, resolve_path, safe_read_csv, to_numeric


def _event_name_matches(value: object, keywords: tuple[str, ...]) -> bool:
    text = str(value or "").lower().strip()
    return any(keyword in text for keyword in keywords)


def load(config: dict) -> dict:
    """Read the GA events export for scroll depth, clicks, tile expansions.

    This function is ALWAYS called when ga=true, regardless of ga_mode.
    Page view totals and video funnels come from ga_traffic.load / ga_video.load,
    not from here.
    """
    path = resolve_path(config.get("inputs", {}).get("ga"))
    df = normalize_columns(safe_read_csv(path)) if path else pd.DataFrame()
    empty = {
        "ga_tile_expansions": 0,
        "ga_scroll_depth_avg_pct": 0.0,
        "ga_clicks_total": 0,
    }
    if df.empty:
        return empty

    event_col = find_column_any(df.columns, ["event_name", "event name"])
    count_col = find_column_any(df.columns, ["event_count", "event count"])
    label_col = find_column_any(df.columns, ["event_label", "event label"])
    if not event_col:
        return empty

    counts = to_numeric(df[count_col]) if count_col else pd.Series([1] * len(df))
    df = df.copy()
    df["_count"] = counts

    tile_mask = df[event_col].apply(lambda v: _event_name_matches(v, ("tile_expand", "tile expand")))
    click_mask = df[event_col].apply(lambda v: _event_name_matches(v, ("click",)))
    scroll_mask = df[event_col].apply(lambda v: _event_name_matches(v, ("scroll",)))

    tile_expansions = int(df[tile_mask]["_count"].sum())
    clicks_total = int(df[click_mask]["_count"].sum())

    scroll_avg = 0.0
    if label_col is not None and scroll_mask.any():
        scroll_rows = df[scroll_mask].copy()
        scroll_rows["_pct"] = pd.to_numeric(
            scroll_rows[label_col].astype(str).str.extract(r"(\d+)")[0],
            errors="coerce",
        )
        weighted = (scroll_rows["_pct"] * scroll_rows["_count"]).sum()
        denom = scroll_rows["_count"].sum()
        if denom > 0:
            scroll_avg = round(float(weighted / denom), 1)

    return {
        "ga_tile_expansions": tile_expansions,
        "ga_scroll_depth_avg_pct": scroll_avg,
        "ga_clicks_total": clicks_total,
    }
