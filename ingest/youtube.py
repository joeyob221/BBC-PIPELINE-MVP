from __future__ import annotations

import pandas as pd

from ingest.common import extract_currency_label, find_column_any, normalize_columns, resolve_path, safe_read_excel, to_numeric


def _load_youtube_frame(path: str | None) -> pd.DataFrame:
    if not path:
        return pd.DataFrame()
    file_path = resolve_path(path)
    if not file_path:
        return pd.DataFrame()

    preview = safe_read_excel(file_path, header=None)
    if preview.empty:
        return pd.DataFrame()

    header_row = 0
    for index in range(min(10, len(preview))):
        row_values = [str(value).strip().lower() for value in preview.iloc[index].tolist() if pd.notna(value)]
        joined = " | ".join(row_values)
        if "campaign status" in joined and "campaign" in joined:
            header_row = index
            break

    return normalize_columns(safe_read_excel(file_path, header=header_row))


def _read_export(path_key: str, config: dict) -> dict:
    path = config.get("inputs", {}).get(path_key)
    df = _load_youtube_frame(path)
    if df.empty:
        return {"impressions": 0, "cost": 0.0, "currency": "", "views": 0, "q25": 0, "q50": 0, "q75": 0, "q100": 0}

    status_col = find_column_any(df.columns, ["campaign status"])
    if status_col:
        df = df[~df[status_col].astype(str).str.startswith("Total:", na=False)].copy()

    impression_col = find_column_any(df.columns, ["impressions", "impr."])
    cost_col = find_column_any(df.columns, ["cost"])
    view_col = find_column_any(df.columns, ["trueview views", "views"])
    q25_col = find_column_any(df.columns, ["25% viewed", "video played to 25%"])
    q50_col = find_column_any(df.columns, ["50% viewed", "video played to 50%"])
    q75_col = find_column_any(df.columns, ["75% viewed", "video played to 75%"])
    q100_col = find_column_any(df.columns, ["100% viewed", "video played to 100%"])

    return {
        "impressions": int(to_numeric(df[impression_col]).sum()) if impression_col else 0,
        "cost": round(float(to_numeric(df[cost_col]).sum()), 2) if cost_col else 0.0,
        "currency": extract_currency_label(cost_col),
        "views": int(to_numeric(df[view_col]).sum()) if view_col else 0,
        "q25": int((to_numeric(df[q25_col]) * to_numeric(df[impression_col])).sum()) if q25_col and impression_col else 0,
        "q50": int((to_numeric(df[q50_col]) * to_numeric(df[impression_col])).sum()) if q50_col and impression_col else 0,
        "q75": int((to_numeric(df[q75_col]) * to_numeric(df[impression_col])).sum()) if q75_col and impression_col else 0,
        "q100": int((to_numeric(df[q100_col]) * to_numeric(df[impression_col])).sum()) if q100_col and impression_col else 0,
    }


def load(config: dict) -> dict:
    us = _read_export("youtube_us", config)
    canada = _read_export("youtube_canada", config)
    return {
        "youtube_impressions": int(us["impressions"] + canada["impressions"]),
        "youtube_us_impressions": int(us["impressions"]),
        "youtube_canada_impressions": int(canada["impressions"]),
        "youtube_spend": round(float(us["cost"] + canada["cost"]), 2),
        "youtube_currency": us["currency"] or canada["currency"],
        "youtube_views": int(us["views"] + canada["views"]),
        "youtube_video_funnel": {
            "views": int(us["views"] + canada["views"]),
            "q25": int(us["q25"] + canada["q25"]),
            "q50": int(us["q50"] + canada["q50"]),
            "q75": int(us["q75"] + canada["q75"]),
            "full": int(us["q100"] + canada["q100"]),
        },
    }
