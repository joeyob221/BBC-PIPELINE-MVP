from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ingest.common import extract_utm_source
from ingest.piano_csv_gz import _videos_by_clip, load


class PianoUtmParsingTests(unittest.TestCase):
    def test_extracts_utm_source_from_dollar_delimited_query(self) -> None:
        url = "https://www.bbc.com/storyworks/pfizer?utm_source=jungroup$utm_medium=social$utm_campaign=pfizer"
        self.assertEqual(extract_utm_source(url), "jungroup")

    def test_extracts_utm_source_from_ampersand_delimited_query(self) -> None:
        url = "https://www.bbc.com/storyworks/pfizer?utm_source=linkedin&utm_medium=cpc&utm_campaign=pfizer"
        self.assertEqual(extract_utm_source(url), "linkedin")

    def test_piano_loader_prefers_url_utm_over_source_field(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "piano.csv"
            pd.DataFrame(
                {
                    "Date": ["2026-01-21", "2026-01-22"],
                    "URL": [
                        "https://www.bbc.com/storyworks/pfizer?utm_source=jungroup$utm_medium=social",
                        "https://www.bbc.com/storyworks/pfizer?utm_source=linkedin$utm_medium=cpc",
                    ],
                    "Source": ["Direct traffic", "Organic Social Media"],
                    "Page views": [100, 50],
                    "Visitors": [80, 40],
                    "Visits": [85, 42],
                    "Time spent (pages)": [1000, 500],
                    "Country": ["Germany", "France"],
                    "Device - Type": ["Mobile Phone", "Desktop"],
                }
            ).to_csv(path, index=False)

            result = load(
                {
                    "flight_start": "2026-01-14",
                    "flight_end": "2026-04-09",
                    "inputs": {"piano_page": str(path)},
                    "_output_dir": tmpdir,
                }
            )

            self.assertEqual(result["traffic_sources"], [["Jun Group", 100], ["LinkedIn", 50]])

    def test_piano_loader_can_filter_to_exact_base_url_with_query_variants(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "piano.csv"
            pd.DataFrame(
                {
                    "Date": ["2026-02-19", "2026-02-20", "2026-02-21", "2026-02-22"],
                    "URL": [
                        "https://www.bbc.com/technology",
                        "https://www.bbc.com/technology?utm_source=linkedin$utm_medium=cpc",
                        "https://www.bbc.com/technology/artificial-intelligence",
                        "https://account.bbc.com/auth/identifier/signin?ptrt=https://www.bbc.com/technology",
                    ],
                    "Source": ["Direct traffic", "Direct traffic", "Direct traffic", "Direct traffic"],
                    "Page views": [100, 50, 25, 10],
                    "Visitors": [80, 40, 20, 8],
                    "Visits": [85, 42, 21, 8],
                    "Time spent (pages)": [1000, 500, 250, 100],
                    "Country": ["Germany", "France", "Spain", "Italy"],
                    "Device - Type": ["Mobile Phone", "Desktop", "Desktop", "Desktop"],
                }
            ).to_csv(path, index=False)

            result = load(
                {
                    "flight_start": "2026-02-02",
                    "flight_end": "2026-03-31",
                    "inputs": {"piano_page": str(path)},
                    "filters": {"piano_page_url_exact_base": "https://www.bbc.com/technology"},
                    "_output_dir": tmpdir,
                }
            )

            self.assertEqual(result["page_views"], 150)
            self.assertEqual(result["visitors"], 120)
            self.assertEqual(result["traffic_sources"], [["Organic / Direct", 100], ["LinkedIn", 50]])

    def test_video_rollup_prefers_content_id_over_fuzzy_title_merge(self) -> None:
        df = pd.DataFrame(
            {
                "AV Content - 1st level": [
                    "name=Meet MOFO: will.i.am's rapping AI toy~ptnrID=~pList=",
                    "name=Meet Morpho: will.i.am's rapping AI toy~ptnrID=~pList=",
                    "name=Meet MOFO: will.i.am's rapping AI toy~ptnrID=~pList=",
                ],
                "AV Content - Title": ["p0mw0sn4", "p0mw0sn4", "p0mw0sn4"],
                "AV - Playbacks": [183, 66, 10],
            }
        )

        result = _videos_by_clip(df, "AV Content - 1st level", "AV - Playbacks")

        self.assertEqual(result[0], ["Meet MOFO: will.i.am's rapping AI toy", 259])

    def test_piano_loader_uses_non_bounce_pageviews_for_dwell_time(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "piano.csv"
            pd.DataFrame(
                {
                    "Date": ["2026-05-18", "2026-05-19"],
                    "URL": [
                        "https://www.bbc.com/storyworks/procomer",
                        "https://www.bbc.com/storyworks/procomer?utm_source=linkedin$utm_medium=cpc",
                    ],
                    "Source": ["Direct traffic", "Direct traffic"],
                    "Page views": [100, 50],
                    "Visitors": [90, 45],
                    "Visits": [95, 46],
                    "Time spent (pages)": [1000, 550],
                    "Time spent (page) / page": [10, 11],
                    "Bounces": [90, 40],
                    "Country": ["Germany", "France"],
                    "Device - Type": ["Mobile Phone", "Desktop"],
                }
            ).to_csv(path, index=False)

            result = load(
                {
                    "flight_start": "2026-05-18",
                    "flight_end": "2026-05-19",
                    "inputs": {"piano_page": str(path)},
                    "_output_dir": tmpdir,
                }
            )

            self.assertEqual(result["avg_time_on_page_seconds"], 77.5)


if __name__ == "__main__":
    unittest.main()
