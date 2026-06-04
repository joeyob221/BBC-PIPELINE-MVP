from __future__ import annotations

import unittest

from ingest.common import categorize_utm_source


class UtmClassifierTests(unittest.TestCase):
    def test_meta_variants(self) -> None:
        self.assertEqual(categorize_utm_source("facebook_feed"), "Meta")
        self.assertEqual(categorize_utm_source("FB_promoted"), "Meta")
        self.assertEqual(categorize_utm_source("meta"), "Meta")

    def test_linkedin(self) -> None:
        self.assertEqual(categorize_utm_source("LinkedIn_Sponsored"), "LinkedIn")

    def test_bbc_ros_traffic_driver(self) -> None:
        self.assertEqual(categorize_utm_source("BBC-ROS"), "BBC Traffic Drivers")
        self.assertEqual(categorize_utm_source("Traffic-Driver-HalfPage"), "BBC Traffic Drivers")

    def test_youtube_mapped_via_google(self) -> None:
        self.assertEqual(categorize_utm_source("Google_YouTube_ROS"), "YouTube")

    def test_fallback_to_organic_direct(self) -> None:
        self.assertEqual(categorize_utm_source("somethingweirdanduncategorized"), "Organic / Direct")
        self.assertEqual(categorize_utm_source(None), "Organic / Direct")


if __name__ == "__main__":
    unittest.main()
