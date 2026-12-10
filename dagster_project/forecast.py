"""Day-ahead zone/service forecasting using only previously observed demand."""
from datetime import date, timedelta
import time

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from .ingestion import connection

LOOKBACK = 28
TEST_DAYS = 14
LAGS = (1, 7, 14, 21, 28)


def make_features(counts, days, first_day, zones, services, weather=None):
    """Return rows ordered by day, zone, service, hour; future counts are unused."""
    indices = np.arange(len(zones) * len(services) * 24)
    zone_index, rem = divmod(indices, len(services) * 24)
    service_index, hour = divmod(rem, 24)
    chunks = []
    for day in days:
        current = first_day + timedelta(days=int(day))
        lagged = [counts[day - lag].reshape(-1) for lag in LAGS]
        yesterday_weather = weather[day-1] if weather is not None else [np.nan] * 3
        chunks.append(np.column_stack((np.asarray(zones)[zone_index], service_index, hour,
            np.full(len(indices), current.weekday()), np.full(len(indices), current.month),
            *lagged, np.nanmean(lagged[1:], axis=0),
            *(np.full(len(indices), value) for value in yesterday_weather))).astype(np.float32))
    return np.concatenate(chunks)


def valid_hours(days, first_day, cells_per_hour):
    pattern = np.ones((len(days), cells_per_hour // 24, 24), dtype=bool)
    for i, day in enumerate(days):
        if first_day + timedelta(days=int(day)) == date(2025, 3, 9):
            pattern[i, :, 2] = False
    return pattern.reshape(-1)


def weekly_baseline(features):
    """Median of the four preceding same-weekday hours, ignoring missing hours."""
    return np.nanmedian(features[:, 6:10], axis=1)


def run_forecast():
    started = time.monotonic()
    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended('taximeter:warehouse', 0))")
        cur.execute("""SELECT count(*) FROM (
          SELECT DISTINCT ON (source, partition_key) source, partition_key, source_rows, loaded_rows, rejected_rows, row_limit
          FROM raw.ingestion_runs WHERE source IN ('green', 'yellow') AND status='success'
          ORDER BY source, partition_key, id DESC
        ) r WHERE partition_key BETWEEN '2025-01-01' AND '2025-06-01'
          AND coalesce(row_limit, 0)=0 AND loaded_rows + rejected_rows = source_rows""")
        if cur.fetchone()[0] != 12:
            raise ValueError('Forecast requires all 12 complete January–June 2025 taxi partitions')
        cur.execute("""SELECT count(*) FROM dwh.fact_trip f JOIN (
          SELECT DISTINCT ON (source, partition_key) source, partition_key, id
          FROM raw.ingestion_runs WHERE source IN ('green', 'yellow') AND status='success'
          ORDER BY source, partition_key, id DESC
        ) r ON f.service_id=r.source AND f.source_partition=r.partition_key
        WHERE f.source_run_id <> r.id""")
        if cur.fetchone()[0]:
            raise ValueError('Warehouse does not match the latest source runs; rebuild it first')
        cur.execute("SELECT count(*) FROM (SELECT DISTINCT service_id, source_partition FROM dwh.fact_trip) partitions")
        if cur.fetchone()[0] != 12:
            raise ValueError('Warehouse must contain all twelve taxi partitions')
        cur.execute("SELECT min(pickup_date_key), max(pickup_date_key) FROM mart.demand_hourly")
        first, last = cur.fetchone()
        if first != date(2025, 1, 1) or last != date(2025, 6, 30):
            raise ValueError('Warehouse demand must cover January 1 through June 30, 2025')
        cur.execute("SELECT zone_id FROM dwh.dim_zone WHERE zone_id BETWEEN 1 AND 263 ORDER BY zone_id")
        zones = [r[0] for r in cur.fetchall()]
        services = ['green', 'yellow']
        day_count = (last - first).days + 1
        counts = np.zeros((day_count + 1, len(zones), len(services), 24), dtype=np.float32)
        zone_index = {z: i for i, z in enumerate(zones)}
        service_index = {s: i for i, s in enumerate(services)}
        cur.execute("SELECT pickup_date_key, pickup_hour_key, pickup_zone_id, service_id, sum(trip_count) FROM mart.demand_hourly WHERE pickup_zone_id BETWEEN 1 AND 263 GROUP BY 1,2,3,4")
        for d, hour, zone, service, value in cur:
            if zone in zone_index and service in service_index:
                counts[(d-first).days, zone_index[zone], service_index[service], hour] = value
        dst_day = (date(2025, 3, 9) - first).days
        counts[dst_day, :, :, 2] = np.nan
        weather = np.full((day_count, 3), np.nan, dtype=np.float32)
        cur.execute("""SELECT date_key, avg(temperature_c), sum(precipitation_mm), avg(wind_speed_kmh), count(*)
                       FROM dwh.fact_weather_hour GROUP BY date_key""")
        weather_days = 0
        for day, temp, rain, wind, hours in cur:
            index = (day - first).days
            if 0 <= index < day_count:
                expected_hours = 23 if day == date(2025, 3, 9) else 24
                if hours != expected_hours:
                    raise ValueError(f'Incomplete weather coverage for {day}: {hours} hours')
                weather_days += 1
                weather[index] = [float(v) if v is not None else np.nan for v in (temp, rain, wind)]
        if weather_days != day_count:
            raise ValueError('Warehouse weather does not cover every day in the training period')
        print(f'Forecast input: {day_count} days, {len(zones)} zones, {len(services)} services', flush=True)
        train_days = np.arange(LOOKBACK, day_count - TEST_DAYS)
        test_days = np.arange(day_count - TEST_DAYS, day_count)
        x_train = make_features(counts, train_days, first, zones, services, weather)
        y_train = counts[train_days].reshape(-1)
        mask = valid_hours(train_days, first, len(zones)*len(services)*24)
        model = HistGradientBoostingRegressor(max_iter=80, learning_rate=0.1, max_leaf_nodes=31,
                                               min_samples_leaf=40, random_state=42)
        print(f'Training holdout model on {int(mask.sum())} observations', flush=True)
        model.fit(x_train[mask], y_train[mask])
        del x_train, y_train, mask
        x_test = make_features(counts, test_days, first, zones, services, weather)
        actual = counts[test_days].reshape(-1)
        baseline = weekly_baseline(x_test)
        predicted = np.maximum(0, model.predict(x_test))
        mask = valid_hours(test_days, first, len(zones)*len(services)*24)
        baseline_mae = float(np.mean(np.abs(actual[mask] - baseline[mask])))
        model_mae = float(np.mean(np.abs(actual[mask] - predicted[mask])))
        print(f'Holdout MAE: baseline={baseline_mae:.3f}, model={model_mae:.3f}', flush=True)
        all_days = np.arange(LOOKBACK, day_count)
        x_all = make_features(counts, all_days, first, zones, services, weather)
        y_all = counts[all_days].reshape(-1)
        valid_all = valid_hours(all_days, first, len(zones)*len(services)*24)
        print(f'Training next-day model on {int(valid_all.sum())} observations', flush=True)
        model.fit(x_all[valid_all], y_all[valid_all])
        del x_all, y_all, valid_all
        x_future = make_features(counts, [day_count], first, zones, services, weather)
        future_baseline = weekly_baseline(x_future)
        future_model = np.maximum(0, model.predict(x_future))
        cur.execute('CREATE SCHEMA IF NOT EXISTS forecast')
        cur.execute('''CREATE TABLE IF NOT EXISTS forecast.demand_hourly (
          forecast_date date NOT NULL, hour integer NOT NULL, zone_id integer NOT NULL,
          service_id text NOT NULL, sample_type text NOT NULL, actual double precision,
          baseline double precision NOT NULL, model double precision NOT NULL,
          PRIMARY KEY (forecast_date, hour, zone_id, service_id))''')
        cur.execute('''CREATE TABLE IF NOT EXISTS forecast.evaluation (
          trained_through date NOT NULL, test_start date NOT NULL, test_end date NOT NULL,
          baseline_mae double precision NOT NULL, model_mae double precision NOT NULL,
          evaluated_rows bigint NOT NULL, generated_at timestamptz NOT NULL DEFAULT now())''')
        print('Writing forecast results transactionally', flush=True)
        cur.execute('TRUNCATE forecast.demand_hourly, forecast.evaluation')
        cells = len(zones)*len(services)*24
        with cur.copy('COPY forecast.demand_hourly (forecast_date, hour, zone_id, service_id, sample_type, actual, baseline, model) FROM STDIN') as copy:
            for i in np.flatnonzero(mask):
                day_idx, cell = divmod(int(i), cells)
                zi, rem = divmod(cell, len(services)*24)
                si, hour = divmod(rem, 24)
                copy.write_row((first + timedelta(days=int(test_days[day_idx])), hour, zones[zi], services[si], 'test', float(actual[i]), float(baseline[i]), float(predicted[i])))
            for cell in range(cells):
                zi, rem = divmod(cell, len(services)*24); si, hour = divmod(rem, 24)
                copy.write_row((last + timedelta(days=1), hour, zones[zi], services[si], 'forecast', None, float(future_baseline[cell]), float(future_model[cell])))
        cur.execute('INSERT INTO forecast.evaluation (trained_through,test_start,test_end,baseline_mae,model_mae,evaluated_rows,generated_at) VALUES (%s,%s,%s,%s,%s,%s,clock_timestamp())',
                    (first + timedelta(days=int(train_days[-1])), first+timedelta(days=int(test_days[0])), last, baseline_mae, model_mae, int(mask.sum())))
    return {'baseline_mae': baseline_mae, 'model_mae': model_mae, 'test_rows': int(mask.sum()),
            'forecast_date': str(last + timedelta(days=1)), 'seconds': round(time.monotonic()-started, 1)}
