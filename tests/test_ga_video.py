from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ingest.ga_video import _parse_label, load


FIXTURE_CSV = '''event_Date,event_timestamp,Week,Month,Year,device,country,city,event_name,event_label,event_count,int_event_label,value,Page_,engaged_session_event
20260413,1,15,April,2026,mobile,India,Pune,Video Progress,"""Hero"": 0%",10,,,https://example.com/,
20260413,2,15,April,2026,mobile,India,Pune,Video Progress,"""Hero"": 25%",7,,,https://example.com/,
20260413,3,15,April,2026,mobile,India,Pune,Video Progress,"""Hero"": 50%",5,,,https://example.com/,
20260413,4,15,April,2026,mobile,India,Pune,Video Progress,"""Hero"": 75%",3,,,https://example.com/,
20260413,5,15,April,2026,mobile,India,Pune,Video Progress,"""Hero"": 100%",2,,,https://example.com/,
20260413,6,15,April,2026,mobile,India,Pune,Video Progress,"""Caci Dance"": 0%",100,,,https://example.com/,
20260413,7,15,April,2026,mobile,India,Pune,Video Progress,"""Caci Dance"": 100%",15,,,https://example.com/,
20260413,8,15,April,2026,mobile,India,Pune,Click,"""Hero"": Play",999,,,https://example.com/,
'''


class ParseLabelTests(unittest.TestCase):
    def test_parses_standard_label(self) -> None:
        self.assertEqual(_parse_label('"Hero": 25%'), ("Hero", 25))

    def test_parses_without_quotes(self) -> None:
        self.assertEqual(_parse_label("Hero: 100%"), ("Hero", 100))

    def test_returns_none_for_unparseable(self) -> None:
        self.assertIsNone(_parse_label("Play/Pause: japans-cultivated-art"))
        self.assertIsNone(_parse_label(""))
        self.assertIsNone(_parse_label(None))


class GaVideoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "events.csv"
        self.path.write_text(FIXTURE_CSV, encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_only_video_progress_events_counted(self) -> None:
        result = load({"inputs": {"ga_video_events": str(self.path)}})
        self.assertEqual(result["ga_video_playbacks"], 110)

    def test_full_playbacks(self) -> None:
        result = load({"inputs": {"ga_video_events": str(self.path)}})
        self.assertEqual(result["ga_full_playbacks"], 17)

    def test_quartile_totals(self) -> None:
        result = load({"inputs": {"ga_video_events": str(self.path)}})
        q = result["ga_completion_quartiles"]
        self.assertEqual(q["q25"], 7)
        self.assertEqual(q["q50"], 5)
        self.assertEqual(q["q75"], 3)
        self.assertEqual(q["full"], 17)

    def test_videos_by_clip_sorted_by_playbacks_desc(self) -> None:
        result = load({"inputs": {"ga_video_events": str(self.path)}})
        clips = result["ga_videos_by_clip"]
        self.assertEqual(clips[0][0], "Caci Dance")
        self.assertEqual(clips[0][1], 100)
        self.assertEqual(clips[1][0], "Hero")
        self.assertEqual(clips[1][1], 10)

    def test_empty_or_missing_returns_zeroed(self) -> None:
        result = load({"inputs": {}})
        self.assertEqual(result["ga_video_playbacks"], 0)
        self.assertEqual(result["ga_completion_quartiles"], {"q25": 0, "q50": 0, "q75": 0, "full": 0})


if __name__ == "__main__":
    unittest.main()
