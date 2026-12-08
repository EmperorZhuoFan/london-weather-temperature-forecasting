from datetime import date, timedelta
import unittest

import pandas as pd

from backend.src.api import WeatherPredictor


class RecentTemperatureTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2019-01-01", "2020-12-31", freq="D")
        self.predictor = WeatherPredictor.__new__(WeatherPredictor)
        self.predictor.history = pd.DataFrame(
            {
                "date": dates,
                "mean_temp": [day.month * 10 + day.day for day in dates],
            }
        )
        self.predictor.daily_climatology = self.predictor.history.groupby(
            self.predictor.history["date"].dt.strftime("%m-%d")
        )["mean_temp"].mean()

    def test_future_lags_use_matching_calendar_day_averages(self):
        target = date(2021, 7, 22)
        recent = self.predictor._recent_temperatures(target, pd.Series(dtype=float))

        first_day = target - timedelta(days=30)
        last_day = target - timedelta(days=1)
        self.assertEqual(len(recent), 30)
        self.assertEqual(
            recent.iloc[0],
            self.predictor.daily_climatology.loc[first_day.strftime("%m-%d")],
        )
        self.assertEqual(
            recent.iloc[-1],
            self.predictor.daily_climatology.loc[last_day.strftime("%m-%d")],
        )

    def test_dates_within_dataset_keep_observed_temperature_lags(self):
        target = date(2020, 7, 22)
        history = self.predictor.history.loc[
            self.predictor.history["date"] < pd.Timestamp(target), "mean_temp"
        ]

        recent = self.predictor._recent_temperatures(target, history)

        pd.testing.assert_series_equal(
            recent, history.tail(30).reset_index(drop=True)
        )


if __name__ == "__main__":
    unittest.main()
