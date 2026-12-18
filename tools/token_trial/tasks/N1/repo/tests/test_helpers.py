"""Tests for analysis.helpers. Run from the repository root: python -m unittest discover -s tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis import helpers  # noqa: E402


class SummaryStatistics(unittest.TestCase):
    def test_expression_mean(self):
        self.assertAlmostEqual(helpers.expression_mean([1.0, 2.0, 6.0]), 3.0)

    def test_depth_median_even(self):
        self.assertAlmostEqual(helpers.depth_median([10, 40, 20, 30]), 25.0)

    def test_abundance_quantile(self):
        self.assertAlmostEqual(helpers.abundance_quantile([0.0, 10.0, 20.0, 30.0], 0.5), 15.0)

    def test_quality_zscores_constant(self):
        self.assertEqual(helpers.quality_zscores([30, 30, 30]), [0.0, 0.0, 0.0])

    def test_empty_mean_raises(self):
        with self.assertRaises(helpers.MeasurementError):
            helpers.methylation_mean([])


class Windows(unittest.TestCase):
    def test_signal_rolling_mean(self):
        self.assertEqual(helpers.signal_rolling_mean([2, 4, 6, 8], window=2), [3.0, 5.0, 7.0])

    def test_coverage_rolling_mean_every_full_window(self):
        # n values and a window of w give n - w + 1 means, the last window included
        self.assertEqual(helpers.coverage_rolling_mean([1, 2, 3, 4, 5], window=3), [2.0, 3.0, 4.0])

    def test_coverage_rolling_mean_window_equals_length(self):
        self.assertEqual(helpers.coverage_rolling_mean([4, 8], window=2), [6.0])


class Transforms(unittest.TestCase):
    def test_count_clip(self):
        self.assertEqual(helpers.count_clip([-1, 5, 2000], low=0.0, high=1000.0), [0.0, 5.0, 1000.0])

    def test_intensity_bin_counts_last_edge(self):
        self.assertEqual(helpers.intensity_bin_counts([0, 1, 2, 3], [0, 2, 3]), [2, 2])

    def test_ratio_cumulative_sum(self):
        self.assertEqual(helpers.ratio_cumulative_sum([0.5, 0.25, 0.25]), [0.5, 0.75, 1.0])

    def test_helper_lookup(self):
        self.assertIs(helpers.helper("gc", "median"), helpers.gc_median)


if __name__ == "__main__":
    unittest.main()
