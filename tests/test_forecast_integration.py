"""Integration checks for the persisted forecast and its holdout metrics."""
import unittest
from datetime import date
from dagster_project.ingestion import connection


class ForecastIntegrationTest(unittest.TestCase):
    def test_forecast_grid_metrics_and_validity(self):
        with connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM dwh.dim_zone WHERE zone_id BETWEEN 1 AND 263")
            per_day = cur.fetchone()[0] * 2 * 24
            cur.execute("""SELECT sample_type, count(*), min(forecast_date), max(forecast_date),
              count(*) FILTER (WHERE actual IS NULL),
              count(*) FILTER (WHERE model < 0 OR baseline < 0 OR model::text IN ('NaN','Infinity','-Infinity')
                               OR baseline::text IN ('NaN','Infinity','-Infinity'))
              FROM forecast.demand_hourly GROUP BY sample_type ORDER BY sample_type""")
            rows = {r[0]: r[1:] for r in cur.fetchall()}
            self.assertEqual(rows['test'], (14*per_day, date(2025,6,17), date(2025,6,30), 0, 0))
            self.assertEqual(rows['forecast'], (per_day, date(2025,7,1), date(2025,7,1), per_day, 0))
            cur.execute("""SELECT avg(abs(actual-baseline)), avg(abs(actual-model)), count(*)
              FROM forecast.demand_hourly WHERE sample_type='test'""")
            baseline, model, count = cur.fetchone()
            cur.execute('SELECT baseline_mae, model_mae, evaluated_rows FROM forecast.evaluation')
            recorded_baseline, recorded_model, recorded_count = cur.fetchone()
            self.assertAlmostEqual(baseline, recorded_baseline, places=4)
            self.assertAlmostEqual(model, recorded_model, places=4)
            self.assertEqual(count, recorded_count)
            cur.execute("""SELECT count(*) FROM (SELECT forecast_date,hour,zone_id,service_id,
                            count(*) n FROM forecast.demand_hourly GROUP BY 1,2,3,4 HAVING count(*)>1) d""")
            self.assertEqual(cur.fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
