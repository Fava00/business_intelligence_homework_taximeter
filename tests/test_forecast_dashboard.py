"""Opt-in checks for the local Metabase forecast cards and their filter mappings."""

import json
import os
import unittest
import urllib.request
from pathlib import Path


@unittest.skipUnless(os.environ.get('TAXIMETER_DASHBOARD_TEST') == '1', 'requires local Metabase')
class ForecastDashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        env = dict(line.strip().split('=', 1) for line in (root / '.env').read_text(encoding='utf-8').splitlines()
                   if '=' in line and not line.lstrip().startswith('#'))
        cls.base = os.environ.get('TAXIMETER_METABASE_URL', 'http://localhost:' + env.get('METABASE_PORT', '3002'))
        cls.session = None
        cls.session = cls.call('POST', '/api/session', {'username': env['METABASE_ADMIN_EMAIL'],
                                                        'password': env['METABASE_ADMIN_PASSWORD']})['id']
        cls.dashboard_id = int(os.environ.get('TAXIMETER_DASHBOARD_ID', '2'))
        cls.dashboard = cls.call('GET', f'/api/dashboard/{cls.dashboard_id}')
        names = {
            'Előrejelzés – időrendi teszt és MAE': 'evaluation',
            'Történeti teszt – tényleges és másnapra becsült kereslet': 'test',
            'Magas becsült kereslet – 2025. július 1.': 'forecast',
            'Előrejelzési hiba zónánként és szolgáltatásonként': 'breakdown',
            'Időjárási helyek összehasonlítása': 'weather',
            'Havi kereslet – kattints a hónapra': 'monthly',
            'Időjárás és kereslet naponként, napszakonként': 'dayparts',
        }
        cls.cards = {names[c['card']['name']]: c for c in cls.dashboard['dashcards']
                     if c.get('card') and c['card'].get('name') in names}

    @classmethod
    def call(cls, method, path, payload=None):
        headers = {'Content-Type': 'application/json'}
        if cls.session:
            headers['X-Metabase-Session'] = cls.session
        request = urllib.request.Request(cls.base + path, method=method, headers=headers,
                                         data=None if payload is None else json.dumps(payload).encode())
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.load(response)

    def query(self, card_key, params):
        card = self.cards[card_key]
        path = f"/api/dashboard/{self.dashboard_id}/dashcard/{card['id']}/card/{card['card_id']}/query"
        result = self.call('POST', path, {'parameters': params})
        self.assertEqual(result.get('status'), 'completed', result.get('error'))
        return result['data']['rows']

    def test_forecast_dates_are_independent_and_metrics_are_visible(self):
        self.assertTrue({'evaluation', 'test', 'forecast', 'breakdown', 'weather'}.issubset(self.cards))
        eval_rows = self.query('evaluation', [])
        self.assertEqual(len(eval_rows), 1)
        self.assertAlmostEqual(float(eval_rows[0][4]), 2.195, places=3)
        self.assertAlmostEqual(float(eval_rows[0][5]), 2.251, places=3)

        def date_param(key, value):
            return {'id': key, 'type': 'date/single', 'value': value}

        params = [date_param('start_date', '2025-01-01'), date_param('end_date', '2025-01-01'),
                  date_param('test_start_date', '2025-06-19'), date_param('test_end_date', '2025-06-19')]
        test_rows = self.query('test', params)
        self.assertEqual(len(test_rows), 24)
        self.assertTrue(all(str(row[0]).startswith('2025-06-19') for row in test_rows))
        forecast_rows = self.query('forecast', params)
        self.assertTrue(forecast_rows)
        self.assertTrue(all(str(row[0]).startswith('2025-07-01') for row in forecast_rows))
        self.assertTrue(all(row[6] == 'baseline' for row in forecast_rows))
        breakdown_rows = self.query('breakdown', params)
        self.assertTrue(breakdown_rows)
        self.assertTrue(all(row[6] == 24 for row in breakdown_rows))

        weather_rows = self.query('weather', [date_param('start_date', '2025-01-01'),
                                               date_param('end_date', '2025-01-01'),
                                               {'id': 'borough', 'type': 'string/=', 'value': 'Queens'}])
        totals = {}
        for method, _, n, _ in weather_rows:
            totals[method] = totals.get(method, 0) + n
        self.assertEqual(len(totals), 2)
        self.assertEqual(len(set(totals.values())), 1)
        self.assertGreater(next(iter(totals.values())), 0)

    def test_monthly_navigation_and_daypart_report_use_dashboard_data(self):
        months = self.query('monthly', [])
        self.assertEqual(len(months), 6)
        self.assertEqual(sum(row[2] for row in months), 22861477)
        self.assertEqual((months[-1][0][:10], months[-1][1][:10], months[-1][2]),
                         ('2025-06-01', '2025-06-30', 4027199))
        click = self.cards['monthly']['visualization_settings']['column_settings']['["name","honap"]']['click_behavior']
        self.assertEqual({key: value['source']['id'] for key, value in click['parameterMapping'].items()},
                         {'start_date': 'honap', 'end_date': 'honap_vege'})
        values = [('start_date','date/single','2025-06-19'), ('end_date','date/single','2025-06-19'),
                  ('borough','string/=','manhattan'), ('zone','string/=','161'), ('service','string/=','yellow')]
        dayparts = self.query('dayparts', [{'id': key, 'type': kind, 'value': value} for key, kind, value in values])
        self.assertEqual(sum(row[4] for row in dayparts), 5364)
        self.assertEqual(sum(row[3] for row in dayparts), 24)
        self.assertIn(('18–23 Este', 'Csapadékos', 5, 1533), [tuple(row[1:5]) for row in dayparts])


if __name__ == '__main__':
    unittest.main()
