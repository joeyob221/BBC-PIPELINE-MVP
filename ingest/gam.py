from __future__ import annotations

import csv
import re
from pathlib import Path

import pandas as pd

from ingest.common import find_column_any, normalize_columns, resolve_path, safe_read_csv, to_numeric


SIZE_TO_BUCKET = {
    "300x250": "MPU",
    "300x251": "MPU",
    "300x252": "MPU",
    "300x600": "HPU",
    "728x90": "Leaderboard",
    "970x250": "Billboard",
    "1024x400": "Image Scroller",
    "10x10": "Promo Module",
    "640x360": "Pre-Roll Video",
    "480x360": "Pre-Roll Video",
    "480x361": "Pre-Roll Video",
    "320x600": "Interscroller",
    "320x50": "Mobile Banner",
    "300x50": "Mobile Banner",
}

SIZE_REGEX = re.compile(r"(?<!\d)(\d{2,4}x\d{2,4})(?!\d)")


def _classify_creative(creative_name: object) -> tuple[str, str]:
    """Return (size, bucket). Both are 'Other' when no recognised size token is present."""
    text = str(creative_name or "")
    match = SIZE_REGEX.search(text)
    if not match:
        return ("Other", "Other")
    size = match.group(1)
    bucket = SIZE_TO_BUCKET.get(size, "Other")
    return (size, bucket)


def _load_gam_frame(path) -> pd.DataFrame:
    if not path or not path.exists():
        return pd.DataFrame()

    header_row = 0
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle)
            for index, row in enumerate(reader):
                lowered = [str(cell).strip().lower() for cell in row]
                if "line item" in lowered and "creative" in lowered and any("impressions" in cell for cell in lowered):
                    header_row = index
                    break
    except Exception:
        return pd.DataFrame()

    return normalize_columns(safe_read_csv(path, skiprows=header_row))


def _write_creatives_csv(
    path: Path,
    df: pd.DataFrame,
    creative_col: str,
    impression_col: str,
    click_col: str | None,
    line_item_col: str | None,
) -> None:
    columns_out = [creative_col]
    if line_item_col:
        columns_out.append(line_item_col)
    columns_out.extend(["_size", "_bucket", impression_col])
    if click_col:
        columns_out.append(click_col)
    rename_map = {
        creative_col: "creative",
        "_size": "size",
        "_bucket": "type",
        impression_col: "impressions",
    }
    if line_item_col:
        rename_map[line_item_col] = "line_item"
    if click_col:
        rename_map[click_col] = "clicks"
    df[columns_out].rename(columns=rename_map).to_csv(path, index=False)


def load(config: dict) -> dict:
    path = resolve_path(config.get("inputs", {}).get("gam"))
    df = _load_gam_frame(path)
    empty_result = {
        "gam_impressions": 0,
        "gam_clicks": 0,
        "gam_by_line_item": [],
        "gam_by_creative_type": [],
        "gam_top_creatives": [],
        "gam_creatives_full": [],
        "gam_unmapped_impressions": 0,
    }
    if df.empty:
        return empty_result

    line_item_col = find_column_any(df.columns, ["line item"])
    creative_col = find_column_any(df.columns, ["creative"])
    impression_col = find_column_any(df.columns, ["impressions"])
    click_col = find_column_any(df.columns, ["clicks"])

    if not (creative_col and impression_col):
        return empty_result

    df[impression_col] = to_numeric(df[impression_col])
    if click_col:
        df[click_col] = to_numeric(df[click_col])

    classified = df[creative_col].apply(_classify_creative)
    df["_size"] = [pair[0] for pair in classified]
    df["_bucket"] = [pair[1] for pair in classified]

    total_impressions = int(df[impression_col].sum())
    total_clicks = int(df[click_col].sum()) if click_col else 0
    unmapped_impressions = int(df[df["_bucket"] == "Other"][impression_col].sum())

    by_line_item: list[list] = []
    if line_item_col:
        grouped = df.groupby(line_item_col)[impression_col].sum().sort_values(ascending=False)
        by_line_item = [[str(name), int(value)] for name, value in grouped.items()]

    agg_dict = {impression_col: "sum"}
    if click_col:
        agg_dict[click_col] = "sum"
    bucket_group = df.groupby("_bucket").agg(agg_dict).reset_index()
    by_creative_type: list[list] = []
    for _, row in bucket_group.iterrows():
        impressions = int(row[impression_col])
        clicks = int(row[click_col]) if click_col else 0
        ctr_pct = round((clicks / impressions) * 100, 2) if impressions else 0.0
        by_creative_type.append([str(row["_bucket"]), impressions, clicks, ctr_pct])
    by_creative_type.sort(key=lambda r: (r[0] == "Other", -r[1]))

    creatives_full: list[list] = []
    creative_agg = {impression_col: "sum"}
    if click_col:
        creative_agg[click_col] = "sum"
    full_group = df.groupby([creative_col, "_size", "_bucket"]).agg(creative_agg).reset_index()
    full_group = full_group.sort_values(impression_col, ascending=False)
    for _, row in full_group.iterrows():
        impressions = int(row[impression_col])
        clicks = int(row[click_col]) if click_col else 0
        ctr_pct = round((clicks / impressions) * 100, 2) if impressions else 0.0
        line_item_value = ""
        creatives_full.append([
            str(row[creative_col]),
            line_item_value,
            str(row["_bucket"]),
            str(row["_size"]),
            impressions,
            clicks,
            ctr_pct,
        ])

    top_creatives = [[row[0], row[4], row[6]] for row in creatives_full[:5]]

    output_dir = config.get("_output_dir")
    if output_dir:
        _write_creatives_csv(Path(output_dir) / "gam_creatives.csv", df, creative_col, impression_col, click_col, line_item_col)

    return {
        "gam_impressions": total_impressions,
        "gam_clicks": total_clicks,
        "gam_by_line_item": by_line_item,
        "gam_by_creative_type": by_creative_type,
        "gam_top_creatives": top_creatives,
        "gam_creatives_full": creatives_full,
        "gam_unmapped_impressions": unmapped_impressions,
    }
