"""Integration checks for five-site coverage and zone assignments."""
import unittest
from datetime import datetime, timezone

from dagster_project.ingestion import connection


class MultisiteWeatherTest(unittest.TestCase):
    def test_weather_and_zone_coverage(self):
        with connection() as conn, conn.cursor() as cur:
            cur.execute('''SELECT site,count(*),min(weather_hour_utc),max(weather_hour_utc),
                                  count(*) FILTER (WHERE temperature_c IS NULL OR precipitation_mm IS NULL OR wind_speed_kmh IS NULL)
                           FROM analysis.weather_site_hour GROUP BY site ORDER BY site''')
            rows = cur.fetchall()
            self.assertEqual(len(rows), 5)
            for site, count, first, last, missing in rows:
                self.assertEqual((count, missing), (4368, 0), site)
                self.assertEqual(first, datetime(2025, 1, 1, tzinfo=timezone.utc))
                self.assertEqual(last, datetime(2025, 7, 1, 23, tzinfo=timezone.utc))
            cur.execute('SELECT count(*),count(DISTINCT zone_id) FROM analysis.zone_weather_site')
            self.assertEqual(cur.fetchone(), (263, 263))
            cur.execute("SELECT site FROM analysis.zone_weather_site WHERE borough='EWR'")
            self.assertEqual(cur.fetchone()[0], 'Manhattan')
            cur.execute('''SELECT count(*) FROM analysis.weather_site_hour s JOIN dwh.fact_weather_hour w
                           ON s.weather_hour_utc=w.weather_hour_utc
                           WHERE s.site='Manhattan' AND (abs(s.temperature_c-w.temperature_c)>0.001
                           OR abs(s.precipitation_mm-w.precipitation_mm)>0.001
                           OR abs(s.wind_speed_kmh-w.wind_speed_kmh)>0.001)''')
            self.assertEqual(cur.fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
