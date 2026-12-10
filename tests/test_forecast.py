"""Checks for day-ahead feature construction and daylight-saving handling."""
import unittest
from datetime import date

import numpy as np
from dagster_project.forecast import make_features, valid_hours, weekly_baseline
from sklearn.ensemble import HistGradientBoostingRegressor


class ForecastFeaturesTest(unittest.TestCase):
    def test_features_use_only_previous_days_including_four_week_baseline(self):
        counts = np.zeros((40, 1, 2, 24), dtype=np.float32)
        for day in range(40):
            counts[day] = day
        features = make_features(counts, [35], date(2025, 1, 1), [75], ['green', 'yellow'])
        np.testing.assert_allclose(features[0, 5:10], [34, 28, 21, 14, 7])
        self.assertEqual(features[0, 6:10].mean(), 17.5)
        self.assertEqual(weekly_baseline(features)[0], 17.5)
        counts[35:] = 100000
        np.testing.assert_array_equal(features, make_features(counts, [35], date(2025, 1, 1), [75], ['green', 'yellow']))

    def test_regressor_accepts_the_feature_matrix(self):
        counts = np.ones((40, 2, 2, 24), dtype=np.float32)
        counts[:, 1] = 3
        days = np.arange(28, 35)
        features = make_features(counts, days, date(2025, 1, 1), [1, 2], ['green', 'yellow'])
        model = HistGradientBoostingRegressor(max_iter=4, min_samples_leaf=4, random_state=42)
        model.fit(features, counts[days].reshape(-1))
        result = model.predict(make_features(counts, [35], date(2025, 1, 1), [1, 2], ['green', 'yellow']))
        self.assertTrue(np.isfinite(result).all())
        self.assertEqual(result.shape, (96,))

    def test_weather_comes_from_previous_day(self):
        counts = np.zeros((40, 1, 2, 24), dtype=np.float32)
        weather = np.repeat(np.arange(40, dtype=np.float32)[:, None], 3, axis=1)
        features = make_features(counts, [35], date(2025, 1, 1), [75], ['green', 'yellow'], weather)
        np.testing.assert_array_equal(features[0, -3:], [34, 34, 34])
        weather[35:] = 500
        np.testing.assert_array_equal(features, make_features(counts, [35], date(2025, 1, 1), [75], ['green', 'yellow'], weather))

    def test_missing_weekly_lag_is_not_treated_as_zero(self):
        counts = np.ones((40, 1, 2, 24), dtype=np.float32) * 8
        counts[28, :, :, 2] = np.nan
        features = make_features(counts, [35], date(2025, 1, 1), [75], ['green', 'yellow'])
        self.assertTrue(np.isnan(features[2, 6]))
        self.assertEqual(features[2, 10], 8)
        self.assertEqual(weekly_baseline(features)[2], 8)

    def test_baseline_uses_median_to_reduce_outlier_impact(self):
        features = np.zeros((1, 14), dtype=np.float32)
        features[0, 6:10] = [10, 11, 12, 100]
        self.assertEqual(weekly_baseline(features)[0], 11.5)

    def test_spring_forward_hour_is_excluded(self):
        mask = valid_hours([0], date(2025, 3, 9), 48).reshape(2, 24)
        self.assertFalse(mask[:, 2].any())
        self.assertEqual(mask.sum(), 46)


if __name__ == '__main__':
    unittest.main()
