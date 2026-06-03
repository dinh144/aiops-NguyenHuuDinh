import unittest

from cost_model import estimate_tier_costs
from pipeline import StreamingFeatureExtractor


class StreamingFeatureExtractorTest(unittest.TestCase):
    def test_extracts_rolling_features_from_stream(self):
        extractor = StreamingFeatureExtractor(window_size=3)

        rows = [
            {"timestamp": "2024-01-01 00:00:00", "value": 10.0},
            {"timestamp": "2024-01-01 00:05:00", "value": 13.0},
            {"timestamp": "2024-01-01 00:10:00", "value": 16.0},
            {"timestamp": "2024-01-01 00:15:00", "value": 22.0},
        ]
        features = [extractor.update(row) for row in rows]

        self.assertEqual(features[-1]["window_count"], 3)
        self.assertAlmostEqual(features[-1]["rolling_mean"], 17.0)
        self.assertAlmostEqual(features[-1]["rate_of_change"], 6.0)
        self.assertGreater(features[-1]["rolling_std"], 0)
        self.assertEqual(features[-1]["hour_of_day"], 0)


class CostModelTest(unittest.TestCase):
    def test_estimates_cost_for_all_required_tiers(self):
        estimates = estimate_tier_costs()

        self.assertEqual({"Small", "Medium", "Large"}, set(estimates))
        self.assertGreater(estimates["Large"]["build_total_usd"], estimates["Small"]["build_total_usd"])
        self.assertGreater(estimates["Large"]["datadog_total_usd"], estimates["Medium"]["datadog_total_usd"])
        self.assertIn("recommendation", estimates["Small"])


if __name__ == "__main__":
    unittest.main()
