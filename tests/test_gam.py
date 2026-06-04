from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ingest.gam import SIZE_TO_BUCKET, _classify_creative, load


def _write_gam_fixture(path: Path) -> None:
    """Write a GAM-export-shaped CSV with the 10-line metadata preamble real exports have."""
    preamble = [
        "Report name,Test",
        "Report type,Historical",
        "Report result ID,1",
        "Report currency,USD",
        "Publisher network,Test",
        "User,test@test.com",
        "Date/Time generated,1 Jan 2026",
        "Date range,01-Jan-2026 - 07-Jan-2026",
        "Time zone,Europe/London",
        "Filters,Order ID = 1",
        "",
    ]
    rows = [
        "Device category,Device,Line Item,Order,Creative,Ad server impressions,Ad server clicks,Ad server CTR",
        "Desktop,Desktop,LI-A,ORD-1,Test_Creative_300x250_v1,1000,10,0.01",
        "Desktop,Desktop,LI-A,ORD-1,Test_Creative_300x600_v1,500,5,0.01",
        "Desktop,Desktop,LI-B,ORD-1,Test_Creative_728x90_v1,2000,15,0.0075",
        "Desktop,Desktop,LI-B,ORD-1,Test_Creative_10x10_v1,300,3,0.01",
        "Mobile,Mobile,LI-C,ORD-1,Test_Creative_320x50_v1,800,2,0.0025",
        "Desktop,Desktop,LI-D,ORD-1,Test_Creative_NoSizeToken,100,0,0.0",
        "Desktop,Desktop,LI-D,ORD-1,Test_Creative_999x888_unmapped,50,0,0.0",
    ]
    path.write_text("\n".join(preamble + rows), encoding="utf-8")


class ClassifierTests(unittest.TestCase):
    def test_every_mapped_size_resolves_to_its_bucket(self) -> None:
        for size, bucket in SIZE_TO_BUCKET.items():
            with self.subTest(size=size):
                sample = f"US_Campaign_Creative_{size}_v1"
                got_size, got_bucket = _classify_creative(sample)
                self.assertEqual(got_size, size)
                self.assertEqual(got_bucket, bucket)

    def test_unmapped_size_falls_back_to_other(self) -> None:
        size, bucket = _classify_creative("US_Campaign_Creative_999x888_v1")
        self.assertEqual(size, "999x888")
        self.assertEqual(bucket, "Other")

    def test_no_size_token_falls_back_to_other(self) -> None:
        size, bucket = _classify_creative("Business Decision Makers")
        self.assertEqual(size, "Other")
        self.assertEqual(bucket, "Other")

    def test_empty_or_none_creative_handled(self) -> None:
        self.assertEqual(_classify_creative(None), ("Other", "Other"))
        self.assertEqual(_classify_creative(""), ("Other", "Other"))


class LoadInvariantTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmpdir = self.tmp.name
        self.fixture = Path(self.tmpdir) / "gam.csv"
        _write_gam_fixture(self.fixture)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run_load(self) -> tuple[dict, str]:
        config = {"inputs": {"gam": str(self.fixture)}, "_output_dir": self.tmpdir}
        return load(config), self.tmpdir

    def test_bucket_impressions_sum_matches_total(self) -> None:
        result, _ = self._run_load()
        bucket_sum = sum(row[1] for row in result["gam_by_creative_type"])
        self.assertEqual(bucket_sum, result["gam_impressions"])

    def test_creatives_full_impressions_sum_matches_total(self) -> None:
        result, _ = self._run_load()
        full_sum = sum(row[4] for row in result["gam_creatives_full"])
        self.assertEqual(full_sum, result["gam_impressions"])

    def test_top_creatives_are_first_five_of_full(self) -> None:
        result, _ = self._run_load()
        expected_names = [row[0] for row in result["gam_creatives_full"][:5]]
        actual_names = [row[0] for row in result["gam_top_creatives"]]
        self.assertEqual(actual_names, expected_names)

    def test_other_bucket_appears_at_end(self) -> None:
        result, _ = self._run_load()
        buckets = [row[0] for row in result["gam_by_creative_type"]]
        if "Other" in buckets:
            self.assertEqual(buckets[-1], "Other")

    def test_unmapped_impressions_equals_other_bucket(self) -> None:
        result, _ = self._run_load()
        other_bucket_impressions = sum(row[1] for row in result["gam_by_creative_type"] if row[0] == "Other")
        self.assertEqual(result["gam_unmapped_impressions"], other_bucket_impressions)

    def test_sidecar_csv_written(self) -> None:
        result, tmpdir = self._run_load()
        csv_path = Path(tmpdir) / "gam_creatives.csv"
        self.assertTrue(csv_path.exists())
        written = pd.read_csv(csv_path)
        self.assertIn("size", written.columns)
        self.assertIn("type", written.columns)
        self.assertIn("impressions", written.columns)

    def test_empty_input_returns_zeroed_structures(self) -> None:
        config = {"inputs": {}}
        result = load(config)
        self.assertEqual(result["gam_impressions"], 0)
        self.assertEqual(result["gam_by_creative_type"], [])
        self.assertEqual(result["gam_creatives_full"], [])


if __name__ == "__main__":
    unittest.main()
