"""Focused checks for source parsing and transactional replacement."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dagster_project import ingestion


class SourceTests(unittest.TestCase):
    def test_month_range_and_weather_boundary(self):
        with self.assertRaises(ValueError):
            ingestion.month_bounds("2025-07-01")
        url, _ = ingestion.source_description("weather", "2025-03-01")
        self.assertIn("end_date=2025-04-01", url)
        self.assertIn("timezone=UTC", url)

    def test_weather_rejects_mismatched_hourly_arrays(self):
        data = {"utc_offset_seconds": 0, "hourly": {"time": ["2025-01-01T00:00"],
                "temperature_2m": [], "precipitation": [0], "wind_speed_10m": [1]}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "weather.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "inconsistent lengths"):
                ingestion.rows_for_source("weather", path, 0)

    def test_nonfinite_values_are_valid_json(self):
        self.assertEqual(json.loads(ingestion.json_dumps({"value": float("nan")})), {"value": "nan"})


@unittest.skipUnless(os.environ.get("TAXIMETER_INTEGRATION_TEST") == "1", "requires loaded zones and PostgreSQL")
class DatabaseTests(unittest.TestCase):
    def test_smaller_sample_cannot_replace_larger_partition(self):
        with ingestion.connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM raw.source_records WHERE source='green' AND partition_key='2025-01-01'")
            before = cur.fetchone()[0]
        self.assertGreater(before, 1, "load the January green sample before running this test")
        with self.assertRaisesRegex(ValueError, "Refusing to replace"):
            ingestion.load("green", "2025-01-01", row_limit=1)
        with ingestion.connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM raw.source_records WHERE source='green' AND partition_key='2025-01-01'")
            self.assertEqual(before, cur.fetchone()[0])

    def test_failed_replacement_preserves_previous_partition(self):
        def fingerprint():
            with ingestion.connection() as conn, conn.cursor() as cur:
                cur.execute("SELECT count(*), md5(string_agg(payload::text, ',' ORDER BY source_row)) "
                            "FROM raw.source_records WHERE source='zones' AND partition_key='all'")
                return cur.fetchone()

        before = fingerprint()
        self.assertGreater(before[0], 0, "load the zone job before running this test")

        def broken_rows():
            yield {"LocationID": "fake"}
            raise RuntimeError("simulated read failure")

        with patch.object(ingestion, "archive", return_value=(Path("unused"), "test")), \
             patch.object(ingestion, "rows_for_source", return_value=(2, broken_rows())):
            with self.assertRaisesRegex(RuntimeError, "simulated read failure"):
                ingestion.load("zones", "all")
        self.assertEqual(before, fingerprint())
        with ingestion.connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT status, error FROM raw.ingestion_runs WHERE source='zones' ORDER BY id DESC LIMIT 1")
            status, error = cur.fetchone()
        self.assertEqual(status, "failed")
        self.assertIn("simulated read failure", error)


if __name__ == "__main__":
    unittest.main()
