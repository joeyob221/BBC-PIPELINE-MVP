from __future__ import annotations

import re
from urllib.parse import unquote
from datetime import datetime
from pathlib import Path
from typing import Iterable

import pandas as pd


def warn(message: str) -> None:
    print(f"WARNING: {message}")


def resolve_path(path_str: str | None) -> Path | None:
    if not path_str:
        return None
    path = Path(path_str)
    if not path.is_absolute():
        path = Path.cwd() / path
    return path


def safe_read_csv(path: Path, **kwargs) -> pd.DataFrame:
    if not path.exists():
        warn(f"Missing file: {path}")
        return pd.DataFrame()
    base_kwargs = dict(kwargs)
    if "engine" not in base_kwargs:
        base_kwargs["engine"] = "python"
    if "sep" not in base_kwargs:
        base_kwargs["sep"] = None

    encodings: list[str | None]
    if "encoding" in base_kwargs:
        encodings = [base_kwargs.pop("encoding")]
    else:
        encodings = [None, "utf-8-sig", "utf-16", "utf-16le"]

    last_exc: Exception | None = None
    for encoding in encodings:
        try:
            read_kwargs = dict(base_kwargs)
            if encoding is not None:
                read_kwargs["encoding"] = encoding
            return pd.read_csv(path, **read_kwargs)
        except Exception as exc:
            last_exc = exc

    warn(f"Failed reading {path.name}: {last_exc}")
    return pd.DataFrame()


def _find_header_row(preview: pd.DataFrame) -> int:
    for index in range(min(10, len(preview))):
        values = [
            str(value).strip().lower()
            for value in preview.iloc[index].tolist()
            if pd.notna(value)
        ]
        joined = " | ".join(values)
        if "campaign name" in joined or "ad set name" in joined:
            return index
    return 0


def safe_read_excel(path: Path, sheet_name: int | str = 0, header: int | str | None = 0) -> pd.DataFrame:
    if not path.exists():
        warn(f"Missing file: {path}")
        return pd.DataFrame()
    try:
        if header == "scan":
            preview = pd.read_excel(path, sheet_name=sheet_name, header=None)
            header_row = _find_header_row(preview)
            return pd.read_excel(path, sheet_name=sheet_name, header=header_row)
        return pd.read_excel(path, sheet_name=sheet_name, header=header)
    except Exception as exc:
        warn(f"Failed reading {path.name}: {exc}")
        return pd.DataFrame()


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    cleaned = df.copy()
    cleaned.columns = [str(column).strip() for column in cleaned.columns]
    return cleaned


def find_column(columns: Iterable[str], includes: Iterable[str], excludes: Iterable[str] | None = None) -> str | None:
    include_terms = [term.lower() for term in includes]
    exclude_terms = [term.lower() for term in (excludes or [])]
    for column in columns:
        name = str(column).lower()
        if all(term in name for term in include_terms) and not any(term in name for term in exclude_terms):
            return str(column)
    return None


def find_column_any(columns: Iterable[str], terms: Iterable[str], excludes: Iterable[str] | None = None) -> str | None:
    term_list = [term.lower() for term in terms]
    exclude_terms = [term.lower() for term in (excludes or [])]
    for column in columns:
        name = str(column).lower()
        if any(term in name for term in term_list) and not any(term in name for term in exclude_terms):
            return str(column)
    return None


def to_numeric(series: pd.Series | None) -> pd.Series:
    if series is None:
        return pd.Series(dtype="float64")
    return pd.to_numeric(
        series.astype(str).str.replace(",", "", regex=False).str.replace("%", "", regex=False),
        errors="coerce",
    ).fillna(0)


def filter_by_flight(df: pd.DataFrame, flight_start: str, flight_end: str, date_column: str = "Date") -> pd.DataFrame:
    if df.empty or date_column not in df.columns:
        return df
    filtered = df.copy()
    filtered[date_column] = pd.to_datetime(filtered[date_column], errors="coerce").dt.date
    start = datetime.fromisoformat(flight_start).date()
    end = datetime.fromisoformat(flight_end).date()
    return filtered[(filtered[date_column] >= start) & (filtered[date_column] <= end)].copy()


def sum_by_column(df: pd.DataFrame, group_col: str, value_col: str, limit: int | None = None) -> list[list[object]]:
    if df.empty or group_col not in df.columns or value_col not in df.columns:
        return []
    grouped = df.groupby(group_col, dropna=False)[value_col].sum().sort_values(ascending=False)
    rows = [[str(index) if pd.notna(index) else "Unknown", int(value)] for index, value in grouped.items()]
    if limit is not None:
        rows = rows[:limit]
    return rows


def percentage_by_column(df: pd.DataFrame, group_col: str, value_col: str, limit: int | None = None) -> list[list[object]]:
    if df.empty or group_col not in df.columns or value_col not in df.columns:
        return []
    grouped = df.groupby(group_col, dropna=False)[value_col].sum()
    total = float(grouped.sum())
    if total <= 0:
        return []
    grouped = grouped.sort_values(ascending=False)
    rows = [
        [str(index) if pd.notna(index) else "Unknown", round((float(value) / total) * 100, 1)]
        for index, value in grouped.items()
    ]
    if limit is not None:
        rows = rows[:limit]
    return rows


def weighted_average(df: pd.DataFrame, value_col: str, weight_col: str) -> float:
    if df.empty or value_col not in df.columns or weight_col not in df.columns:
        return 0.0
    values = to_numeric(df[value_col])
    weights = to_numeric(df[weight_col])
    total_weight = float(weights.sum())
    if total_weight <= 0:
        return 0.0
    return float((values * weights).sum() / total_weight)


def engaged_time_per_page(
    df: pd.DataFrame,
    total_time_col: str | None,
    page_views_col: str | None,
    bounces_col: str | None = None,
    avg_time_col: str | None = None,
) -> float:
    if df.empty or not total_time_col or not page_views_col:
        return 0.0

    page_views = to_numeric(df[page_views_col])
    total_page_views = float(page_views.sum())
    if total_page_views <= 0:
        return 0.0

    total_time = to_numeric(df[total_time_col])
    if bounces_col and bounces_col in df.columns:
        bounces = to_numeric(df[bounces_col])
        engaged_page_views = float((page_views - bounces).clip(lower=0).sum())
        if engaged_page_views > 0:
            return float(total_time.sum() / engaged_page_views)

    if avg_time_col and avg_time_col in df.columns:
        return weighted_average(df, avg_time_col, page_views_col)

    return float(total_time.sum() / total_page_views)


def extract_currency_label(header_name: str | None) -> str:
    if not header_name:
        return ""
    header = header_name.lower()
    if "gbp" in header or "£" in header:
        return "GBP"
    if "usd" in header or "$" in header:
        return "USD"
    if "eur" in header or "€" in header:
        return "EUR"
    match = re.search(r"\(([a-z]{3})\)", header)
    if match:
        return match.group(1).upper()
    return ""


def sanitize_client_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "", name or "")
    return cleaned or "Campaign"


def ensure_output_dirs() -> None:
    for folder in ("inputs", "outputs", "previous_cycles"):
        Path(folder).mkdir(parents=True, exist_ok=True)


def ensure_dir(path: str | Path) -> Path:
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    return target


UTM_RULES: list[tuple[tuple[str, ...], str]] = [
    (("facebook", "fb", "meta"), "Meta"),
    (("instagram",), "Instagram"),
    (("linkedin",), "LinkedIn"),
    (("bbc-ros", "portal sites", "public service", "traffic-driver", "promo_module", "mpu", "leaderboard", "interscroller", "billboard", "halfpage"), "BBC Traffic Drivers"),
    (("taboola",), "Taboola"),
    (("jun_group", "jungroup", "jg_"), "Jun Group"),
    (("google", "youtube"), "YouTube"),
]


def categorize_utm_source(value: object) -> str:
    text = str(value or "").lower()
    for terms, label in UTM_RULES:
        if any(term in text for term in terms):
            return label
    return "Organic / Direct"


def extract_utm_source(url: object) -> str:
    text = str(url or "").strip()
    if not text:
        return ""
    query = text.split("?", 1)[1] if "?" in text else text
    normalized = query.replace("&", "$")
    for part in normalized.split("$"):
        key, sep, value = part.partition("=")
        if sep and key.strip().lower() == "utm_source":
            return unquote(value).strip()
    return ""


def normalize_url_base(url: object) -> str:
    text = str(url or "").strip()
    if not text:
        return ""
    return text.split("?", 1)[0].rstrip("/")


def filter_frame_by_exact_url_base(df: pd.DataFrame, url_col: str | None, exact_base: str | None) -> pd.DataFrame:
    if df.empty or not url_col or url_col not in df.columns or not exact_base:
        return df
    target = normalize_url_base(exact_base)
    if not target:
        return df
    working = df.copy()
    working["_url_base"] = working[url_col].apply(normalize_url_base)
    filtered = working[working["_url_base"] == target].copy()
    return filtered.drop(columns=["_url_base"])
