"""Load the archived five-point weather dataset into separate analysis tables."""
import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .ingestion import connection

ARCHIVE = Path('/opt/taximeter/archive/weather_multisite/nyc_five_sites_2025-01_06_utc.json')
SITES = ('Manhattan', 'Bronx', 'Brooklyn', 'Queens', 'Staten Island')
FIELDS = ('temperature_2m', 'precipitation', 'wind_speed_10m')
FIRST = datetime(2025, 1, 1, tzinfo=timezone.utc)
HOURS = 182 * 24


def load_multisite_weather():
    raw = ARCHIVE.read_bytes()
    data = json.loads(raw)
    if tuple(data['sites']) != SITES or len(data['responses']) != len(SITES):
        raise ValueError('Expected five ordered weather sites')
    prepared = []
    for site, source in zip(SITES, data['responses']):
        hourly = source['hourly']
        if source.get('utc_offset_seconds') != 0 or len(hourly['time']) != HOURS:
            raise ValueError(f'Incorrect UTC coverage for {site}')
        if any(len(hourly[field]) != HOURS for field in FIELDS):
            raise ValueError(f'Incorrect weather array size for {site}')
        for i, values in enumerate(zip(hourly['time'], *(hourly[field] for field in FIELDS))):
            stamp, *measures = values
            when = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
            if when != FIRST + timedelta(hours=i) or any(value is None or not math.isfinite(float(value)) for value in measures):
                raise ValueError(f'Missing or unexpected hour for {site}: {stamp}')
            if float(measures[1]) < 0 or float(measures[2]) < 0:
                raise ValueError(f'Negative precipitation or wind for {site}: {stamp}')
            prepared.append((site, when, float(source['latitude']), float(source['longitude']), *map(float, measures)))
    digest = hashlib.sha256(raw).hexdigest()
    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended('taximeter:multisite_weather', 0))")
        cur.execute('SELECT count(*) FROM dwh.dim_zone WHERE zone_id BETWEEN 1 AND 263')
        if cur.fetchone()[0] != 263:
            raise ValueError('Build the zone dimension before loading multisite weather')
        cur.execute('CREATE SCHEMA IF NOT EXISTS analysis')
        cur.execute('''CREATE TABLE IF NOT EXISTS analysis.weather_site_hour (
          site text NOT NULL, weather_hour_utc timestamptz NOT NULL,
          grid_latitude double precision NOT NULL, grid_longitude double precision NOT NULL,
          temperature_c double precision NOT NULL, precipitation_mm double precision NOT NULL,
          wind_speed_kmh double precision NOT NULL, PRIMARY KEY(site, weather_hour_utc))''')
        cur.execute('''CREATE TABLE IF NOT EXISTS analysis.weather_site_source (
          archive_sha256 text NOT NULL, source_url text NOT NULL, loaded_at timestamptz NOT NULL DEFAULT now())''')
        cur.execute('TRUNCATE analysis.weather_site_hour, analysis.weather_site_source')
        with cur.copy('COPY analysis.weather_site_hour (site, weather_hour_utc, grid_latitude, grid_longitude, temperature_c, precipitation_mm, wind_speed_kmh) FROM STDIN') as copy:
            for row in prepared:
                copy.write_row(row)
        cur.execute('INSERT INTO analysis.weather_site_source (archive_sha256, source_url) VALUES (%s, %s)',
                    (digest, data['request_url']))
        cur.execute("""SELECT c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                       WHERE n.nspname='analysis' AND c.relname='zone_weather_site'""")
        relation = cur.fetchone()
        if relation and relation[0] == 'v':
            cur.execute('DROP VIEW analysis.zone_weather_site')
        elif relation and relation[0] != 'r':
            raise ValueError('Unexpected analysis.zone_weather_site relation type')
        cur.execute('''CREATE TABLE IF NOT EXISTS analysis.zone_weather_site (
          zone_id integer PRIMARY KEY, borough text NOT NULL, site text NOT NULL)''')
        cur.execute('TRUNCATE analysis.zone_weather_site')
        cur.execute('''INSERT INTO analysis.zone_weather_site (zone_id, borough, site)
          SELECT zone_id, borough,
            CASE WHEN borough IN ('Manhattan', 'Bronx', 'Brooklyn', 'Queens', 'Staten Island')
                 THEN borough ELSE 'Manhattan' END
          FROM dwh.dim_zone WHERE zone_id BETWEEN 1 AND 263''')
    return {'site_count': len(SITES), 'hourly_rows': len(prepared), 'sha256': digest}
