"""Test the Dagster historical graph without reloading the user's data."""

import unittest
from unittest.mock import patch

from dagster_project import _historical_preflight, historical_refresh


class HistoricalRefreshTest(unittest.TestCase):
    def test_preflight_rejects_incomplete_historical_data(self):
        with patch('dagster_project.ingestion.connection') as connection:
            cursor = connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
            cursor.fetchall.return_value = [('yellow', 5), ('green', 6), ('weather', 6)]
            with self.assertRaisesRegex(ValueError, 'all six complete'):
                _historical_preflight('2025-06-01')

    def run_job(self):
        return historical_refresh.execute_in_process(
            run_config={'ops': {'selected_historical_month': {'config': {'month': '2025-06-01'}}}},
            raise_on_error=False,
        )

    def test_dependency_order(self):
        events = []
        with patch('dagster_project._historical_preflight', side_effect=lambda month: events.append('preflight')), \
             patch('dagster_project.load', side_effect=lambda source, *args: events.append(source)), \
             patch('dagster_project._build_warehouse', side_effect=lambda *args: events.append('warehouse')), \
             patch('dagster_project.forecast.run_forecast', side_effect=lambda: events.append('forecast')):
            result = self.run_job()
        self.assertTrue(result.success)
        self.assertEqual(events[0], 'preflight')
        self.assertEqual(set(events[1:4]), {'yellow', 'green', 'weather'})
        self.assertEqual(events[4:], ['warehouse', 'forecast'])

    def test_load_failure_stops_warehouse_and_forecast(self):
        events = []

        def fail_load(source, *args):
            events.append(source)
            raise RuntimeError('simulated source failure')

        with patch('dagster_project._historical_preflight'), \
             patch('dagster_project.load', side_effect=fail_load), \
             patch('dagster_project._build_warehouse') as warehouse, \
             patch('dagster_project.forecast.run_forecast') as forecast:
            result = self.run_job()
        self.assertFalse(result.success)
        warehouse.assert_not_called()
        forecast.assert_not_called()


if __name__ == '__main__':
    unittest.main()
