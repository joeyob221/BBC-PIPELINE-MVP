from __future__ import annotations

import pandas as pd

from ingest.common import find_column_any, normalize_columns, percentage_by_column, resolve_path, safe_read_csv, sum_by_column, to_numeric, weighted_average


def load(config: dict) -> dict:
    """Load GA pageviews export. Only called when ga_mode is 'standalone' or 'combined'."""
    path = resolve_path(config.get("inputs", {}).get("ga_pageviews"))
    df = normalize_columns(safe_read_csv(path)) if path else pd.DataFrame()
    empty = {
        "ga_page_views": 0,
        "ga_users": 0,
        "ga_sessions": 0,
        "ga_bounces": 0,
        "ga_avg_session_duration_seconds": 0.0,
        "ga_top_countries_by_views": [],
        "ga_devices": [],
        "ga_traffic_sources": [],
    }
    if df.empty:
        return empty

    page_views_col = find_column_any(df.columns, ["page_views", "pageviews", "page views"])
    users_col = find_column_any(df.columns, ["users", "unique_users"])
    sessions_col = find_column_any(df.columns, ["sessions"])
    bounces_col = find_column_any(df.columns, ["bounces"])
    duration_col = find_column_any(df.columns, ["average_session_duration_seconds", "avg_session_duration", "session_duration"])
    country_col = find_column_any(df.columns, ["country"])
    device_col = find_column_any(df.columns, ["device_category", "device"])
    source_col = find_column_any(df.columns, ["source_medium", "source", "traffic_source"])

    for col in [page_views_col, users_col, sessions_col, bounces_col, duration_col]:
        if col:
            df[col] = to_numeric(df[col])

    page_views = int(df[page_views_col].sum()) if page_views_col else 0
    users = int(df[users_col].sum()) if users_col else 0
    sessions = int(df[sessions_col].sum()) if sessions_col else 0
    bounces = int(df[bounces_col].sum()) if bounces_col else 0

    avg_duration = 0.0
    if duration_col and sessions_col:
        avg_duration = round(weighted_average(df, duration_col, sessions_col), 1)

    top_countries = sum_by_column(df, country_col, page_views_col, limit=10) if (country_col and page_views_col) else []
    devices = percentage_by_column(df, device_col, page_views_col) if (device_col and page_views_col) else []
    sources = sum_by_column(df, source_col, page_views_col) if (source_col and page_views_col) else []

    return {
        "ga_page_views": page_views,
        "ga_users": users,
        "ga_sessions": sessions,
        "ga_bounces": bounces,
        "ga_avg_session_duration_seconds": avg_duration,
        "ga_top_countries_by_views": top_countries,
        "ga_devices": devices,
        "ga_traffic_sources": sources,
    }
