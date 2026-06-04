"""GA video progression and Piano quartiles are directionally compatible but not identical.

GA progression thresholds are cumulative and may include skip-tracking semantics,
while Piano quartiles are cumulative without skip. This module remaps GA events into
Piano-like buckets for roll-up reporting without attempting to mathematically
reconcile the methodology difference.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

import pandas as pd

from ingest.common import find_column_any, normalize_columns, resolve_path, safe_read_csv, to_numeric


VIDEO_EVENT_KEYWORDS = ("video progress", "audio progress")
LABEL_PATTERN = re.compile(r'["\u201c\u201d]?(.+?)["\u201c\u201d]?\s*:\s*(\d+)\s*%')


def _parse_label(value: object) -> tuple[str, int] | None:
    text = str(value or "")
    match = LABEL_PATTERN.search(text)
    if not match:
        return None
    clip = match.group(1).strip().strip('"')
    pct = int(match.group(2))
    return (clip, pct)


def _merge_clip_titles(clips: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    canonical: dict[str, dict[str, int]] = {}
    for title, buckets in clips.items():
        match_key = None
        for existing in canonical:
            if SequenceMatcher(None, title.lower(), existing.lower()).ratio() >= 0.85:
                match_key = existing
                break
        if match_key is None:
            canonical[title] = dict(buckets)
            continue
        for pct_key, count in buckets.items():
            canonical[match_key][pct_key] = canonical[match_key].get(pct_key, 0) + count
    return canonical


def load(config: dict) -> dict:
    """Remap GA video progression events into Piano-compatible quartile structure."""
    path = resolve_path(config.get("inputs", {}).get("ga_video_events"))
    df = normalize_columns(safe_read_csv(path)) if path else pd.DataFrame()
    empty = {
        "ga_video_playbacks": 0,
        "ga_full_playbacks": 0,
        "ga_completion_quartiles": {"q25": 0, "q50": 0, "q75": 0, "full": 0},
        "ga_videos_by_clip": [],
    }
    if df.empty:
        return empty

    event_col = find_column_any(df.columns, ["event_name", "event name"])
    label_col = find_column_any(df.columns, ["event_label", "event label"])
    count_col = find_column_any(df.columns, ["event_count", "event count"])
    if not (event_col and label_col):
        return empty

    counts = to_numeric(df[count_col]) if count_col else pd.Series([1] * len(df))
    df = df.copy()
    df["_count"] = counts

    mask = df[event_col].apply(
        lambda v: any(kw in str(v or "").lower() for kw in VIDEO_EVENT_KEYWORDS)
    )
    video_df = df[mask].copy()
    if video_df.empty:
        return empty

    parsed = video_df[label_col].apply(_parse_label)
    video_df["_clip"] = [p[0] if p else None for p in parsed]
    video_df["_pct"] = [p[1] if p else None for p in parsed]
    video_df = video_df.dropna(subset=["_clip", "_pct"])
    if video_df.empty:
        return empty

    video_df["_pct"] = video_df["_pct"].astype(int)

    grouped = video_df.groupby(["_clip", "_pct"])["_count"].sum()
    clips: dict[str, dict[str, int]] = {}
    for (clip, pct), count in grouped.items():
        bucket = clips.setdefault(clip, {"0": 0, "25": 0, "50": 0, "75": 0, "100": 0})
        if pct == 0:
            bucket["0"] += int(count)
        elif pct == 25:
            bucket["25"] += int(count)
        elif pct == 50:
            bucket["50"] += int(count)
        elif pct == 75:
            bucket["75"] += int(count)
        elif pct == 100:
            bucket["100"] += int(count)

    clips = _merge_clip_titles(clips)

    playbacks = sum(b["0"] for b in clips.values())
    q25_total = sum(b["25"] for b in clips.values())
    q50_total = sum(b["50"] for b in clips.values())
    q75_total = sum(b["75"] for b in clips.values())
    full_total = sum(b["100"] for b in clips.values())

    videos_by_clip = sorted(
        [[clip, int(buckets["0"])] for clip, buckets in clips.items()],
        key=lambda row: row[1],
        reverse=True,
    )

    return {
        "ga_video_playbacks": playbacks,
        "ga_full_playbacks": full_total,
        "ga_completion_quartiles": {
            "q25": q25_total,
            "q50": q50_total,
            "q75": q75_total,
            "full": full_total,
        },
        "ga_videos_by_clip": videos_by_clip,
    }
