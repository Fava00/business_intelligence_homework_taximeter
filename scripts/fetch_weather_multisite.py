"""Archive five NYC historical-weather responses for the 2025 experiment."""
import hashlib
import json
import os
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'data/archive/weather_multisite/nyc_five_sites_2025-01_06_utc.json'
SITES = [
    ('Manhattan', 40.7580, -73.9855), ('Bronx', 40.8448, -73.8648),
    ('Brooklyn', 40.6782, -73.9442), ('Queens', 40.7282, -73.7949),
    ('Staten Island', 40.5795, -74.1502),
]


def main():
    if OUTPUT.exists():
        print(f'Using existing archived response: {OUTPUT}')
    else:
        params = {'latitude': ','.join(str(x[1]) for x in SITES),
                  'longitude': ','.join(str(x[2]) for x in SITES),
                  'start_date': '2025-01-01', 'end_date': '2025-07-01',
                  'hourly': 'temperature_2m,precipitation,wind_speed_10m', 'timezone': 'UTC'}
        url = 'https://archive-api.open-meteo.com/v1/archive?' + urllib.parse.urlencode(params)
        with urllib.request.urlopen(url, timeout=120) as response:
            data = json.load(response)
        if not isinstance(data, list) or len(data) != len(SITES):
            raise ValueError('Expected one response for each requested site')
        for location in data:
            hourly = location['hourly']
            if location.get('utc_offset_seconds') != 0 or any(len(hourly[k]) != len(hourly['time'])
                    for k in ('temperature_2m', 'precipitation', 'wind_speed_10m')):
                raise ValueError('Weather response contains invalid hourly arrays or UTC offset')
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=OUTPUT.parent, delete=False) as out:
            temporary = Path(out.name)
            json.dump({'request_url': url, 'sites': [x[0] for x in SITES], 'responses': data}, out, separators=(',', ':'))
        os.replace(temporary, OUTPUT)
        print(f'Archived response: {OUTPUT}')
    print('SHA-256:', hashlib.sha256(OUTPUT.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
