from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ingest.ga import load


FIXTURE_CSV = '''event_Date,event_timestamp,Week,Month,Year,device,country,city,event_name,event_label,event_count,int_event_label,value,Page_,engaged_session_event
20260413,1,15,April,2026,mobile,India,Pune,Click,"""Hero"": Play",1,,,https://example.com/,
20260413,2,15,April,2026,mobile,India,Pune,Video Progress,"""Hero"": 0%",1,,,https://example.com/,
20260413,3,15,April,2026,mobile,India,Pune,Video Progress,"""Hero"": 25%",1,,,https://example.com/,
20260413,4,15,April,2026,desktop,UK,London,Scroll depth,"50%",1,,,https://example.com/,
20260413,5,15,April,2026,desktop,UK,London,Scroll depth,"75%",1,,,https://example.com/,
20260413,6,15,April,2026,desktop,UK,London,Scroll depth,"100%",1,,,https://example.com/,
20260413,7,15,April,2026,mobile,India,Pune,Click,"EXPLORE MORE",1,,,https://example.com/,
20260413,8,15,April,2026,mobile,India,Pune,Time on page,"30s",1,,,https://example.com/,
20260413,9,15,April,2026,mobile,India,Pune,tile_expand,"card-1",1,,,https://example.com/,
20260413,10,15,April,2026,mobile,India,Pune,tile_expand,"card-2",1,,,https://example.com/,
'''


class GaEventsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "events.csv"
        self.path.write_text(FIXTURE_CSV, encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_counts_tile_expansions(self) -> None:
        result = load({"inputs": {"ga": str(self.path)}})
        self.assertEqual(result["ga_tile_expansions"], 2)

    def test_counts_all_clicks(self) -> None:
        result = load({"inputs": {"ga": str(self.path)}})
        self.assertEqual(result["ga_clicks_total"], 2)

    def test_scroll_depth_weighted_average(self) -> None:
        result = load({"inputs": {"ga": str(self.path)}})
        self.assertAlmostEqual(result["ga_scroll_depth_avg_pct"], 75.0)

    def test_missing_file_returns_zeroed(self) -> None:
        result = load({"inputs": {}})
        self.assertEqual(result["ga_tile_expansions"], 0)
        self.assertEqual(result["ga_scroll_depth_avg_pct"], 0.0)
        self.assertEqual(result["ga_clicks_total"], 0)


if __name__ == "__main__":
    unittest.main()
