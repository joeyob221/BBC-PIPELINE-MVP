from __future__ import annotations

from pathlib import Path

import pandas as pd

from ingest.common import extract_currency_label, find_column_any, normalize_columns, resolve_path, safe_read_excel, to_numeric


def _load_frame(path_key: str, config: dict) -> pd.DataFrame:
    path = resolve_path(config.get("inputs", {}).get(path_key))
    return normalize_columns(safe_read_excel(path, header="scan")) if path else pd.DataFrame()


def _frame_metrics(df: pd.DataFrame) -> dict:
    if df.empty:
        return {
            "impressions": 0,
            "spend": 0.0,
            "currency": "",
            "country_rows": [],
            "plays": 0,
            "q25": 0,
            "q50": 0,
            "q75": 0,
            "full": 0,
        }

    impression_col = find_column_any(df.columns, ["impressions"])
    spend_col = find_column_any(df.columns, ["amount spent", "spend"])
    country_col = find_column_any(df.columns, ["country"])
    plays_col = find_column_any(df.columns, ["video plays"], excludes=["3-second", "3 second", "3s"])
    q25_col = find_column_any(df.columns, ["25%"])
    q50_col = find_column_any(df.columns, ["50%"])
    q75_col = find_column_any(df.columns, ["75%"])
    full_col = find_column_any(df.columns, ["completed", "100%"])

    impressions = int(to_numeric(df[impression_col]).sum()) if impression_col else 0
    spend = float(to_numeric(df[spend_col]).sum()) if spend_col else 0.0
    country_rows = []
    if impression_col and country_col:
        working = df[[country_col, impression_col]].copy()
        working[impression_col] = to_numeric(working[impression_col])
        grouped = working.groupby(country_col)[impression_col].sum().sort_values(ascending=False)
        country_rows = [[str(country), int(value)] for country, value in grouped.items()]

    return {
        "impressions": impressions,
        "spend": round(spend, 2),
        "currency": extract_currency_label(spend_col),
        "country_rows": country_rows,
        "plays": int(to_numeric(df[plays_col]).sum()) if plays_col else 0,
        "q25": int(to_numeric(df[q25_col]).sum()) if q25_col else 0,
        "q50": int(to_numeric(df[q50_col]).sum()) if q50_col else 0,
        "q75": int(to_numeric(df[q75_col]).sum()) if q75_col else 0,
        "full": int(to_numeric(df[full_col]).sum()) if full_col else 0,
    }


def _merge_country_rows(video_rows: list[list[object]], traffic_rows: list[list[object]]) -> list[list[object]]:
    merged: dict[str, int] = {}
    for rows in (video_rows, traffic_rows):
        for country, value in rows:
            merged[str(country)] = merged.get(str(country), 0) + int(value)
    return [[country, value] for country, value in sorted(merged.items(), key=lambda item: item[1], reverse=True)]


def load(config: dict) -> dict:
    combined_path = config.get("inputs", {}).get("meta_combined")
    if combined_path:
        combined_df = _load_frame("meta_combined", config)
        combined_metrics = _frame_metrics(combined_df)
        output_dir = config.get("_output_dir")
        if output_dir:
            target = Path(output_dir) / "Meta_cleaned.xlsx"
            with pd.ExcelWriter(target, engine="openpyxl") as writer:
                if combined_df.empty:
                    pd.DataFrame({"Notice": ["No data available for current flight window"]}).to_excel(
                        writer, sheet_name="Meta Combined", index=False
                    )
                else:
                    combined_df.to_excel(writer, sheet_name="Meta Combined", index=False)
        return {
            "meta_impressions": int(combined_metrics["impressions"]),
            "meta_video_impressions": int(combined_metrics["impressions"]),
            "meta_traffic_impressions": 0,
            "meta_spend": round(float(combined_metrics["spend"]), 2),
            "meta_currency": combined_metrics["currency"],
            "meta_by_country": combined_metrics["country_rows"],
            "meta_video_funnel": {
                "plays": int(combined_metrics["plays"]),
                "q25": int(combined_metrics["q25"]),
                "q50": int(combined_metrics["q50"]),
                "q75": int(combined_metrics["q75"]),
                "full": int(combined_metrics["full"]),
            },
        }

    video_df = _load_frame("meta_video", config)
    traffic_df = _load_frame("meta_traffic", config)
    video_metrics = _frame_metrics(video_df)
    traffic_metrics = _frame_metrics(traffic_df)
    output_dir = config.get("_output_dir")
    if output_dir:
        target = Path(output_dir) / "Meta_cleaned.xlsx"
        with pd.ExcelWriter(target, engine="openpyxl") as writer:
            if video_df.empty:
                pd.DataFrame({"Notice": ["No video data available for current flight window"]}).to_excel(
                    writer, sheet_name="Meta Video", index=False
                )
            else:
                video_df.to_excel(writer, sheet_name="Meta Video", index=False)
            if traffic_df.empty:
                pd.DataFrame({"Notice": ["No traffic data available for current flight window"]}).to_excel(
                    writer, sheet_name="Meta Traffic", index=False
                )
            else:
                traffic_df.to_excel(writer, sheet_name="Meta Traffic", index=False)
    currency = video_metrics["currency"] or traffic_metrics["currency"]

    return {
        "meta_impressions": int(video_metrics["impressions"] + traffic_metrics["impressions"]),
        "meta_video_impressions": int(video_metrics["impressions"]),
        "meta_traffic_impressions": int(traffic_metrics["impressions"]),
        "meta_spend": round(float(video_metrics["spend"] + traffic_metrics["spend"]), 2),
        "meta_currency": currency,
        "meta_by_country": _merge_country_rows(video_metrics["country_rows"], traffic_metrics["country_rows"]),
        "meta_video_funnel": {
            "plays": int(video_metrics["plays"]),
            "q25": int(video_metrics["q25"]),
            "q50": int(video_metrics["q50"]),
            "q75": int(video_metrics["q75"]),
            "full": int(video_metrics["full"]),
        },
    }
