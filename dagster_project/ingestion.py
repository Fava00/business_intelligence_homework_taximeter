"""Archive source files and atomically replace a raw source partition."""

from __future__ import annotations

import base64
import calendar
import csv
import hashlib
import json
import math
import os
import tempfile
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode

import psycopg
import pyarrow.parquet as parquet
import requests
from psycopg.types.json import Jsonb

TLC_BASE = "https://d37ci6vzurychx.cloudfront.net"
WEATHER_BASE = "https://archive-api.open-meteo.com/v1/archive"
WEATHER_LATITUDE = 40.7580
WEATHER_LONGITUDE = -73.9855
WEATHER_FIELDS = ("temperature_2m", "precipitation", "wind_speed_10m")
BATCH_SIZE = 10_000


def connection():
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "postgres"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "taximeter"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


def initialize():
    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended('taximeter:raw:init', 0))")
        cur.execute("CREATE SCHEMA IF NOT EXISTS raw")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS raw.ingestion_runs (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                source text NOT NULL, partition_key text NOT NULL,
                started_at timestamptz NOT NULL DEFAULT now(),
                finished_at timestamptz, status text NOT NULL,
                source_url text, archive_path text, sha256 text,
                source_rows bigint, loaded_rows bigint, rejected_rows bigint,
                row_limit bigint, error text
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS raw.source_records (
                source text NOT NULL, partition_key text NOT NULL,
                source_row bigint NOT NULL, payload jsonb NOT NULL,
                PRIMARY KEY (source, partition_key, source_row)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS raw.rejected_records (
                run_id bigint NOT NULL REFERENCES raw.ingestion_runs(id),
                source_row bigint NOT NULL, error text NOT NULL,
                PRIMARY KEY (run_id, source_row)
            )
        """)


def normalize(value):
    """Convert Arrow/CSV values to valid JSON while preserving non-finite values."""
    if isinstance(value, dict):
        return {str(key): normalize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalize(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return {"base64": base64.b64encode(value).decode("ascii")}
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def json_dumps(value):
    return json.dumps(normalize(value), allow_nan=False, ensure_ascii=True)


def archive(url: str, relative_path: str):
    root = Path(os.environ.get("TAXIMETER_ARCHIVE_DIR", "data/archive"))
    destination = root / relative_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".part", delete=False) as handle:
            temporary = Path(handle.name)
        try:
            with requests.get(url, stream=True, timeout=(15, 120)) as response:
                response.raise_for_status()
                with temporary.open("wb") as output:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            output.write(chunk)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
    digest = hashlib.sha256()
    with destination.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return destination, digest.hexdigest()


def month_bounds(partition_key: str):
    first = date.fromisoformat(partition_key)
    if first.day != 1 or not date(2025, 1, 1) <= first <= date(2025, 6, 1):
        raise ValueError("Expected a first-of-month partition from January to June 2025")
    last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
    return first, last


def source_description(source: str, partition_key: str):
    if source == "zones":
        if partition_key != "all":
            raise ValueError("Zones use the 'all' partition")
        return f"{TLC_BASE}/misc/taxi_zone_lookup.csv", "zones/taxi_zone_lookup.csv"
    first, last = month_bounds(partition_key)
    month = first.strftime("%Y-%m")
    if source in ("yellow", "green"):
        filename = f"{source}_tripdata_{month}.parquet"
        return f"{TLC_BASE}/trip-data/{filename}", f"trips/{source}/{filename}"
    if source == "weather":
        params = {
            "latitude": WEATHER_LATITUDE,
            "longitude": WEATHER_LONGITUDE,
            "start_date": first.isoformat(),
            "end_date": (last + timedelta(days=1)).isoformat(),
            "hourly": ",".join(WEATHER_FIELDS),
            "timezone": "UTC",
        }
        return f"{WEATHER_BASE}?{urlencode(params)}", f"weather/nyc_midtown_{month}_utc.json"
    raise ValueError(f"Unknown source: {source}")


def rows_for_source(source: str, path: Path, row_limit: int):
    if source in ("yellow", "green"):
        file = parquet.ParquetFile(path)
        total = file.metadata.num_rows

        def trip_rows():
            emitted = 0
            for batch in file.iter_batches(batch_size=BATCH_SIZE):
                for row in batch.to_pylist():
                    if row_limit and emitted >= row_limit:
                        return
                    yield row
                    emitted += 1

        return total, trip_rows()
    if source == "zones":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            required = {"LocationID", "Borough", "Zone", "service_zone"}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError("Zone lookup CSV is missing expected columns")
            rows = list(reader)
        return len(rows), iter(rows)
    with path.open(encoding="utf-8") as stream:
        weather = json.load(stream)
    hourly = weather["hourly"]
    times = hourly["time"]
    if any(len(hourly[field]) != len(times) for field in WEATHER_FIELDS):
        raise ValueError("Weather hourly arrays have inconsistent lengths")
    if weather.get("utc_offset_seconds") != 0:
        raise ValueError("Weather response must use UTC")
    rows = (
        {
            "time_utc": timestamp + "+00:00",
            "latitude": weather["latitude"],
            "longitude": weather["longitude"],
            **{field: hourly[field][index] for field in WEATHER_FIELDS},
        }
        for index, timestamp in enumerate(times)
    )
    return len(times), rows


def load(source: str, partition_key: str, row_limit: int = 0):
    if row_limit < 0:
        raise ValueError("row_limit must be zero or positive")
    initialize()
    url, relative_path = source_description(source, partition_key)
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO raw.ingestion_runs (source, partition_key, status, source_url, row_limit) "
            "VALUES (%s, %s, 'running', %s, %s) RETURNING id",
            (source, partition_key, url, row_limit),
        )
        run_id = cur.fetchone()[0]
    try:
        path, digest = archive(url, relative_path)
        total, rows = rows_for_source(source, path, row_limit)
        loaded = rejected = 0
        with connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock_shared(hashtextextended('taximeter:warehouse', 0))")
            cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"{source}:{partition_key}",))
            if row_limit and source in ("yellow", "green"):
                cur.execute("SELECT count(*) FROM raw.source_records WHERE source = %s AND partition_key = %s", (source, partition_key))
                if cur.fetchone()[0] > row_limit:
                    raise ValueError("Refusing to replace a larger partition with a smaller development sample")
            cur.execute("DELETE FROM raw.source_records WHERE source = %s AND partition_key = %s", (source, partition_key))
            with cur.copy("COPY raw.source_records (source, partition_key, source_row, payload) FROM STDIN") as copy:
                failures = []
                for index, row in enumerate(rows):
                    try:
                        payload = json_dumps(row)
                    except (TypeError, ValueError, OverflowError) as exc:
                        failures.append((run_id, index, str(exc)))
                        rejected += 1
                        continue
                    copy.write_row((source, partition_key, index, Jsonb(json.loads(payload))))
                    loaded += 1
            if failures:
                cur.executemany("INSERT INTO raw.rejected_records (run_id, source_row, error) VALUES (%s, %s, %s)", failures)
            expected = min(total, row_limit) if row_limit and source in ("yellow", "green") else total
            if loaded + rejected != expected:
                raise ValueError(f"Row count mismatch: expected {expected}, processed {loaded + rejected}")
            cur.execute("""
                UPDATE raw.ingestion_runs SET status = 'success', finished_at = clock_timestamp(),
                  archive_path = %s, sha256 = %s, source_rows = %s,
                  loaded_rows = %s, rejected_rows = %s WHERE id = %s
            """, (relative_path, digest, total, loaded, rejected, run_id))
        return {"run_id": run_id, "source_rows": total, "loaded_rows": loaded,
                "rejected_rows": rejected, "archive_path": relative_path, "sha256": digest}
    except Exception as exc:
        with connection() as conn, conn.cursor() as cur:
            cur.execute("UPDATE raw.ingestion_runs SET status = 'failed', finished_at = clock_timestamp(), error = %s WHERE id = %s", (str(exc)[:4000], run_id))
        raise
