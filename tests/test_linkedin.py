from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ingest.linkedin import load


class LinkedInTests(unittest.TestCase):
    def test_ctr_is_computed_not_averaged(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "linkedin.xlsx"
            pd.DataFrame({
                "Ad Set": ["A", "B"],
                "Impressions": [10000, 10000],
                "Clicks": [100, 300],
                "CTR (GBP)": [1.0, 3.0],
                "Spend (GBP)": [50.0, 75.0],
            }).to_excel(path, index=False)

            result = load({"inputs": {"linkedin": str(path)}})
            self.assertEqual(result["linkedin_ctr"], 2.0)
            self.assertEqual(result["linkedin_impressions"], 20000)
            self.assertEqual(result["linkedin_clicks"], 400)


if __name__ == "__main__":
    unittest.main()
