"""Compare forecast methods and zone-level weather without changing published forecasts."""
import csv
import json
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from .forecast import LOOKBACK, make_features, valid_hours
from .ingestion import connection

ROOT = Path('/opt/taximeter/archive')
WEATHER_FILE = ROOT / 'weather_multisite/nyc_five_sites_2025-01_06_utc.json'
OUT = ROOT / 'forecast_experiment'
FIRST = date(2025, 1, 1)
N_DAYS = 181
SERVICES = ['green', 'yellow']


def weather_days(payload):
    if payload['sites'] != ['Manhattan', 'Bronx', 'Brooklyn', 'Queens', 'Staten Island']:
        raise ValueError('Unexpected weather-site order')
    result = np.full((N_DAYS, 5, 3), np.nan, dtype=np.float32)
    tz = ZoneInfo('America/New_York')
    for site, item in enumerate(payload['responses']):
        hourly = item['hourly']
        fields = ('temperature_2m', 'precipitation', 'wind_speed_10m')
        if item.get('utc_offset_seconds') != 0 or any(len(hourly[f]) != len(hourly['time']) for f in fields):
            raise ValueError('Invalid weather response')
        grouped = {}
        for stamp, t, p, w in zip(hourly['time'], *(hourly[f] for f in fields)):
            local_day = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc).astimezone(tz).date()
            if FIRST <= local_day < FIRST + timedelta(days=N_DAYS):
                if any(v is None for v in (t, p, w)):
                    raise ValueError(f'Missing weather: {local_day}, site {site}')
                grouped.setdefault(local_day, []).append((t, p, w))
        for day in range(N_DAYS):
            date_key = FIRST + timedelta(days=day)
            records = np.array(grouped.get(date_key, []), dtype=np.float64)
            expected = 23 if date_key == date(2025, 3, 9) else 24
            if len(records) != expected:
                raise ValueError(f'Incomplete weather {date_key}, site {site}: {len(records)}')
            result[day, site] = (records[:, 0].mean(), records[:, 1].sum(), records[:, 2].mean())
    return result


def matrix(counts, days, zones, weather, sites, multi):
    x = make_features(counts, days, FIRST, zones, SERVICES, weather[:, 0, :])
    if multi:
        cells = len(zones) * len(SERVICES) * 24
        for i, day in enumerate(days):
            x[i*cells:(i+1)*cells, -3:] = np.repeat(weather[day-1, sites, :], len(SERVICES)*24, axis=0)
    return x


def regressor(loss):
    return HistGradientBoostingRegressor(loss=loss, max_iter=80, learning_rate=0.1,
                                         max_leaf_nodes=31, min_samples_leaf=40, random_state=42)


def write_csv(name, rows):
    if not rows:
        raise ValueError(f'Empty result: {name}')
    with (OUT / name).open('w', encoding='utf-8', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    started = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    payload = json.loads(WEATHER_FILE.read_text(encoding='utf-8'))
    weather = weather_days(payload)
    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT min(pickup_date_key),max(pickup_date_key) FROM mart.demand_hourly")
        if cur.fetchone() != (FIRST, date(2025, 6, 30)):
            raise ValueError('Warehouse must cover exactly Jan–June 2025')
        cur.execute("SELECT zone_id,borough FROM dwh.dim_zone WHERE zone_id BETWEEN 1 AND 263 ORDER BY zone_id")
        zone_rows = cur.fetchall()
        zones = [z for z, borough in zone_rows]
        site_index = {name: i for i, name in enumerate(payload['sites'])}
        sites = np.array([site_index.get(borough, 0) for _, borough in zone_rows])
        counts = np.zeros((N_DAYS, len(zones), len(SERVICES), 24), dtype=np.float32)
        zi = {z: i for i, z in enumerate(zones)}
        si = {s: i for i, s in enumerate(SERVICES)}
        cur.execute("SELECT pickup_date_key,pickup_hour_key,pickup_zone_id,service_id,sum(trip_count) FROM mart.demand_hourly WHERE pickup_zone_id BETWEEN 1 AND 263 GROUP BY 1,2,3,4")
        for d, hour, zone, service, n in cur:
            counts[(d-FIRST).days, zi[zone], si[service], hour] = n
        cur.execute("SELECT date_key, avg(temperature_c), sum(precipitation_mm), avg(wind_speed_kmh), count(*) FROM dwh.fact_weather_hour GROUP BY date_key ORDER BY date_key")
        existing = np.full((N_DAYS, 3), np.nan, dtype=np.float32)
        for d, t, p, w, hours in cur:
            if FIRST <= d < FIRST + timedelta(days=N_DAYS):
                existing[(d-FIRST).days] = (float(t), float(p), float(w))
        if not np.isfinite(existing).all():
            raise ValueError('Existing Manhattan weather is incomplete')
        delta = float(np.max(np.abs(weather[:, 0, :] - existing)))
        if delta > 0.001:
            raise ValueError(f'New Manhattan response does not match archived warehouse weather (max diff {delta})')
        weather[:, 0, :] = existing
    counts[(date(2025, 3, 9)-FIRST).days, :, :, 2] = np.nan
    train = np.arange(LOOKBACK, (date(2025, 6, 1)-FIRST).days)
    validation = np.arange((date(2025, 6, 1)-FIRST).days, (date(2025, 6, 17)-FIRST).days)
    final_train = np.arange(LOOKBACK, (date(2025, 6, 17)-FIRST).days)
    test = np.arange((date(2025, 6, 17)-FIRST).days, N_DAYS)
    cells = len(zones)*len(SERVICES)*24
    train_mask = valid_hours(train, FIRST, cells)
    validation_mask = valid_hours(validation, FIRST, cells)
    scores = []
    valid_predictions = {}
    best_name, best_score = None, float('inf')
    for use_multi in (False, True):
        print('Building', 'multi-site' if use_multi else 'single-site', 'training features', flush=True)
        x_train = matrix(counts, train, zones, weather, sites, use_multi)
        x_valid = matrix(counts, validation, zones, weather, sites, use_multi)
        y_train = counts[train].reshape(-1)
        y_valid = counts[validation].reshape(-1)
        for loss in ('squared_error', 'absolute_error'):
            model = regressor(loss)
            mark = time.monotonic()
            model.fit(x_train[train_mask], y_train[train_mask])
            predicted = np.maximum(0, model.predict(x_valid))
            mae = float(np.mean(np.abs(y_valid[validation_mask] - predicted[validation_mask])))
            name = ('multi' if use_multi else 'single') + '_' + loss
            valid_predictions[name] = predicted
            scores.append({'method': name, 'mae': mae, 'n': int(validation_mask.sum())})
            if mae < best_score:
                best_name, best_score = name, mae
            print('Validation', name, 'MAE', round(mae, 5), 'seconds', round(time.monotonic()-mark, 1), flush=True)
        del x_train, x_valid, y_train, y_valid
    x_valid = matrix(counts, validation, zones, weather, sites, False)
    y_valid = counts[validation].reshape(-1)
    for name, predict in [('baseline_mean', np.nanmean), ('baseline_median', np.nanmedian)]:
        pred = predict(x_valid[:, 6:10], axis=1)
        valid_predictions[name] = pred
        scores.append({'method': name, 'mae': float(np.mean(np.abs(y_valid[validation_mask] - pred[validation_mask]))), 'n': int(validation_mask.sum())})
    best_baseline = min((s for s in scores if s['method'].startswith('baseline_')), key=lambda x: x['mae'])['method']
    for fraction in (0.25, 0.5, 0.75):
        name = f'blend_model_{int(fraction*100)}'
        pred = (1-fraction)*valid_predictions['baseline_median'] + fraction*valid_predictions['single_squared_error']
        scores.append({'method': name, 'mae': float(np.mean(np.abs(y_valid[validation_mask] - pred[validation_mask]))), 'n': int(validation_mask.sum())})
    write_csv('validation.csv', scores)
    del x_valid, y_valid, valid_predictions

    predictions = {}
    final_mask = valid_hours(final_train, FIRST, cells)
    test_mask = valid_hours(test, FIRST, cells)
    actual = counts[test].reshape(-1)
    needed = {best_name, 'single_squared_error', 'multi_squared_error'}
    for use_multi in (False, True):
        losses = [loss for loss in ('squared_error', 'absolute_error')
                  if ('multi' if use_multi else 'single') + '_' + loss in needed]
        if not losses:
            continue
        x_train = matrix(counts, final_train, zones, weather, sites, use_multi)
        x_test = matrix(counts, test, zones, weather, sites, use_multi)
        if not use_multi:
            predictions['baseline_mean'] = np.nanmean(x_test[:, 6:10], axis=1)
            predictions['baseline_median'] = np.nanmedian(x_test[:, 6:10], axis=1)
        for loss in losses:
            name = ('multi' if use_multi else 'single') + '_' + loss
            model = regressor(loss)
            mark = time.monotonic()
            model.fit(x_train[final_mask], counts[final_train].reshape(-1)[final_mask])
            predictions[name] = np.maximum(0, model.predict(x_test))
            print('Test', name, 'MAE', round(float(np.mean(np.abs(actual[test_mask]-predictions[name][test_mask]))), 5),
                  'seconds', round(time.monotonic()-mark, 1), flush=True)
        del x_train, x_test
    for fraction in (0.25, 0.5, 0.75):
        predictions[f'blend_model_{int(fraction*100)}'] = (1-fraction)*predictions['baseline_median'] + fraction*predictions['single_squared_error']
    summaries = [{'method': name, 'mae': float(np.mean(np.abs(actual[test_mask]-pred[test_mask]))),
                  'n': int(test_mask.sum())} for name, pred in predictions.items()]
    write_csv('test_overall.csv', summaries)

    names = ['baseline_mean', best_baseline, 'single_squared_error', 'multi_squared_error', best_name]
    names = list(dict.fromkeys(names))
    errors = {name: np.abs(actual - predictions[name]).reshape(len(test), len(zones), len(SERVICES), 24) for name in names}
    zone_results, date_results = [], []
    for z, (zone_id, borough) in enumerate(zone_rows):
        for s, service in enumerate(SERVICES):
            row = {'zone_id': zone_id, 'borough': borough, 'service': service, 'hours': len(test)*24,
                   'mean_actual': float(counts[test, z, s, :].mean())}
            row.update({name: float(err[:, z, s, :].mean()) for name, err in errors.items()})
            zone_results.append(row)
    for i, day in enumerate(test):
        for s, service in enumerate(SERVICES):
            row = {'date': str(FIRST + timedelta(days=int(day))), 'service': service, 'hours': len(zones)*24}
            row.update({name: float(err[i, :, s, :].mean()) for name, err in errors.items()})
            date_results.append(row)
    write_csv('test_by_zone_service.csv', zone_results)
    write_csv('test_by_day_service.csv', date_results)
    (OUT / 'metadata.json').write_text(json.dumps({'validation': ['2025-06-01', '2025-06-16'],
        'test': ['2025-06-17', '2025-06-30'], 'training_through_validation': '2025-05-31',
        'training_through_test': '2025-06-16', 'selected_model': best_name,
        'selected_baseline': best_baseline, 'manhattan_max_diff': delta,
        'grid_points': [{'site': site, 'latitude': w['latitude'], 'longitude': w['longitude']} for site,w in zip(payload['sites'],payload['responses'])],
        'fallback_boroughs': ['EWR'], 'seconds': round(time.monotonic()-started, 1)}, indent=2), encoding='utf-8')
    print('Selected by validation:', best_name, best_baseline, 'elapsed seconds', round(time.monotonic()-started, 1), flush=True)


if __name__ == '__main__':
    main()
