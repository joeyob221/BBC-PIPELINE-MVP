from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from new_cycle import compute_next_window, compute_weekly_window, update_cycle_dates
from pipeline_paths import list_run_directories, load_config, resolve_config_path, run_output_dir
from set_current_campaign import set_current_campaign


class PipelinePathsTests(unittest.TestCase):
    def test_load_config_resolves_pointer_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            campaigns_dir = root / "campaigns"
            campaigns_dir.mkdir()
            campaign_path = campaigns_dir / "sample.json"
            pointer_path = root / "campaign_config.json"

            campaign_path.write_text(
                json.dumps(
                    {
                        "client_name": "Sample Client",
                        "flight_start": "2026-01-01",
                        "flight_end": "2026-01-14",
                    }
                ),
                encoding="utf-8",
            )
            pointer_path.write_text(json.dumps({"config_ref": "campaigns/sample.json"}), encoding="utf-8")

            resolved = resolve_config_path(pointer_path)
            config = load_config(pointer_path)

            self.assertEqual(resolved, campaign_path.resolve())
            self.assertEqual(config["client_name"], "Sample Client")

    def test_run_output_dir_uses_campaign_and_cycle(self) -> None:
        config = {
            "client_name": "Marriott Luxury Collection",
            "flight_start": "2026-03-31",
            "flight_end": "2026-04-13",
        }
        output_dir = run_output_dir(config)
        self.assertEqual(
            output_dir.as_posix(),
            "outputs/MarriottLuxuryCollection/2026-03-31_to_2026-04-13",
        )

    def test_list_run_directories_indexes_cycle_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "outputs"
            cycle_dir = root / "Lenovo" / "2026-03-11_to_2026-03-31"
            cycle_dir.mkdir(parents=True)

            (cycle_dir / "01_Lenovo_Content_Performance.pdf").write_text("pdf", encoding="utf-8")
            (cycle_dir / "campaign_data.json").write_text(
                json.dumps(
                    {
                        "meta": {
                            "campaign_title": "Lenovo x BBC Sport: Campaign Report",
                            "generated_at": "2026-04-14T22:27:00",
                        }
                    }
                ),
                encoding="utf-8",
            )
            (cycle_dir / "config_snapshot.json").write_text("{}", encoding="utf-8")

            runs = list_run_directories(root)

            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["campaign_slug"], "Lenovo")
            self.assertEqual(runs[0]["cycle"], "2026-03-11_to_2026-03-31")
            self.assertTrue(runs[0]["has_campaign_data"])
            self.assertTrue(runs[0]["has_config_snapshot"])
            self.assertEqual(runs[0]["report_files"], ["01_Lenovo_Content_Performance.pdf"])

    def test_compute_next_window_advances_by_inclusive_cycle_length(self) -> None:
        config = {
            "flight_start": "2026-03-31",
            "flight_end": "2026-04-13",
        }
        next_start, next_end = compute_next_window(config)
        self.assertEqual(next_start.isoformat(), "2026-04-14")
        self.assertEqual(next_end.isoformat(), "2026-04-27")

    def test_update_cycle_dates_returns_updated_copy(self) -> None:
        config = {
            "client_name": "Lenovo",
            "flight_start": "2026-03-11",
            "flight_end": "2026-03-31",
        }
        updated = update_cycle_dates(
            config,
            date.fromisoformat("2026-04-01"),
            date.fromisoformat("2026-04-21"),
        )
        self.assertEqual(updated["flight_start"], "2026-04-01")
        self.assertEqual(updated["flight_end"], "2026-04-21")
        self.assertEqual(config["flight_start"], "2026-03-11")

    def test_compute_weekly_window_advances_by_seven_days(self) -> None:
        config = {
            "flight_start": "2026-03-31",
            "flight_end": "2026-04-13",
        }
        next_start, next_end = compute_weekly_window(config)
        self.assertEqual(next_start.isoformat(), "2026-04-14")
        self.assertEqual(next_end.isoformat(), "2026-04-20")

    def test_set_current_campaign_writes_pointer_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            campaigns_dir = root / "campaigns"
            campaigns_dir.mkdir()
            campaign_path = campaigns_dir / "lenovo.json"
            target_path = root / "campaign_config.json"
            campaign_path.write_text("{}", encoding="utf-8")

            payload = set_current_campaign(campaign_path, target_path)

            written = json.loads(target_path.read_text(encoding="utf-8"))
            self.assertEqual(payload, {"config_ref": str(campaign_path)})
            self.assertEqual(written, payload)


if __name__ == "__main__":
    unittest.main()
