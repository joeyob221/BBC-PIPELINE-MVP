from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ingest.ga_traffic import load


FIXTURE_CSV = """Page,country,device_category,source_medium,page_views,users,sessions,bounces,average_session_duration_seconds
https://example.com/,United Kingdom,mobile,google / organic,1000,800,900,200,45.0
https://example.com/,United States,desktop,direct / (none),500,400,450,100,60.0
https://example.com/,India,mobile,facebook / social,200,180,190,80,30.0
"""


class GaTrafficTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "pageviews.csv"
        self.path.write_text(FIXTURE_CSV, encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_totals_sum_correctly(self) -> None:
        result = load({"inputs": {"ga_pageviews": str(self.path)}})
        self.assertEqual(result["ga_page_views"], 1700)
        self.assertEqual(result["ga_users"], 1380)
        self.assertEqual(result["ga_sessions"], 1540)
        self.assertEqual(result["ga_bounces"], 380)

    def test_weighted_avg_session_duration(self) -> None:
        result = load({"inputs": {"ga_pageviews": str(self.path)}})
        self.assertAlmostEqual(result["ga_avg_session_duration_seconds"], 47.5, places=1)

    def test_top_countries_ranked_by_pageviews(self) -> None:
        result = load({"inputs": {"ga_pageviews": str(self.path)}})
        self.assertEqual(result["ga_top_countries_by_views"][0][0], "United Kingdom")
        self.assertEqual(result["ga_top_countries_by_views"][0][1], 1000)

    def test_empty_input_returns_zeroed(self) -> None:
        result = load({"inputs": {}})
        self.assertEqual(result["ga_page_views"], 0)
        self.assertEqual(result["ga_top_countries_by_views"], [])


if __name__ == "__main__":
    unittest.main()
