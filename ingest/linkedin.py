from __future__ import annotations

from pathlib import Path

import pandas as pd

from ingest.common import (
    extract_currency_label,
    filter_by_flight,
    find_column_any,
    normalize_columns,
    resolve_path,
    safe_read_csv,
    safe_read_excel,
    to_numeric,
)

CSV_SUFFIXES = {".csv", ".tsv", ".txt"}


def _load_frame(path: Path | None, config: dict) -> pd.DataFrame:
    if not path:
        return pd.DataFrame()

    if path.suffix.lower() in CSV_SUFFIXES:
        df = safe_read_csv(path, sep="\t", encoding="utf-16", skiprows=5)
        if df.empty:
            df = safe_read_csv(path, skiprows=5)
    else:
        df = safe_read_excel(path, header="scan")

    df = normalize_columns(df)
    date_col = "Start Date (in UTC)" if "Start Date (in UTC)" in df.columns else ("Date" if "Date" in df.columns else None)
    if date_col:
        df = filter_by_flight(df, config["flight_start"], config["flight_end"], date_column=date_col)
    return df


def load(config: dict) -> dict:
    path = resolve_path(config.get("inputs", {}).get("linkedin"))
    df = _load_frame(path, config)
    output_dir = config.get("_output_dir")
    if output_dir:
        target = Path(output_dir) / "LinkedIn_cleaned.xlsx"
        with pd.ExcelWriter(target, engine="openpyxl") as writer:
            if df.empty:
                pd.DataFrame({"Notice": ["No data available for current flight window"]}).to_excel(
                    writer, sheet_name="LinkedIn", index=False
                )
            else:
                df.to_excel(writer, sheet_name="LinkedIn", index=False)
    if df.empty:
        return {
            "linkedin_impressions": 0,
            "linkedin_clicks": 0,
            "linkedin_ctr": 0.0,
            "linkedin_spend": 0.0,
            "linkedin_currency": "",
        }

    impression_col = find_column_any(df.columns, ["impressions"])
    click_col = find_column_any(df.columns, ["clicks"])
    spend_col = (
        find_column_any(df.columns, ["total spent"])
        or find_column_any(df.columns, ["amount spent"])
        or find_column_any(df.columns, ["spend"], excludes=["return on ad spend"])
        or find_column_any(df.columns, ["spent"], excludes=["return on ad spend"])
    )
    currency_col = find_column_any(df.columns, ["currency"])

    impressions = int(to_numeric(df[impression_col]).sum()) if impression_col else 0
    clicks = int(to_numeric(df[click_col]).sum()) if click_col else 0
    spend = round(float(to_numeric(df[spend_col]).sum()), 2) if spend_col else 0.0

    # Per Data Guide: always compute CTR as clicks/impressions, not from the export's CTR column.
    if impressions:
        ctr = round((clicks / impressions) * 100, 2)
    else:
        ctr = 0.0

    currency = extract_currency_label(spend_col)
    if not currency and currency_col and currency_col in df.columns and not df.empty:
        first_value = next((str(value).strip() for value in df[currency_col].tolist() if pd.notna(value) and str(value).strip()), "")
        currency = first_value

    return {
        "linkedin_impressions": impressions,
        "linkedin_clicks": clicks,
        "linkedin_ctr": ctr,
        "linkedin_spend": spend,
        "linkedin_currency": currency,
    }
