"""Regression check for numeric and text zone filters on the local dashboard."""

import json
import os
import subprocess
import unittest
import urllib.error
import urllib.request
from pathlib import Path


@unittest.skipUnless(os.environ.get('TAXIMETER_DASHBOARD_TEST') == '1', 'requires the local Metabase dashboard')
class DashboardFilterTest(unittest.TestCase):
    def test_all_cards_accept_numeric_and_string_zone_ids(self):
        root = Path(__file__).resolve().parents[1]
        env = dict(line.strip().split('=', 1) for line in (root / '.env').read_text(encoding='utf-8').splitlines()
                   if '=' in line and not line.lstrip().startswith('#'))
        base = 'http://localhost:' + env.get('METABASE_PORT', '3002')

        def call(method, path, payload=None, session=None):
            data = None if payload is None else json.dumps(payload).encode()
            headers = {'Content-Type': 'application/json'}
            if session:
                headers['X-Metabase-Session'] = session
            req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=120) as response:
                return json.load(response)

        session = call('POST', '/api/session', {'username': env['METABASE_ADMIN_EMAIL'],
                                               'password': env['METABASE_ADMIN_PASSWORD']})['id']
        dashboard_id = int(os.environ.get('TAXIMETER_DASHBOARD_ID', '2'))
        dashboard = call('GET', f'/api/dashboard/{dashboard_id}', session=session)
        cards = [card for card in dashboard['dashcards'] if card['card_id'] is not None]
        self.assertGreaterEqual(len(cards), 9)
        values = [('start_date', 'date/single', '2025-01-01'),
                  ('end_date', 'date/single', '2025-01-01'),
                  ('borough', 'string/=', 'Manhattan'), ('service', 'string/=', 'green')]

        sql = ("SELECT coalesce(sum(m.trip_count),0) FROM mart.demand_hourly m "
               "JOIN dwh.dim_zone z ON z.zone_id=m.pickup_zone_id "
               "WHERE m.pickup_date_key = DATE '2025-01-01' AND z.borough='Manhattan' "
               "AND m.service_id='green' AND m.pickup_zone_id=75")
        expected = int(subprocess.check_output(
            ['docker', 'compose', 'exec', '-T', 'postgres', 'psql', '-U', env.get('POSTGRES_USER', 'taximeter'),
             '-d', 'taximeter', '-tA', '-c', sql], cwd=root, text=True).strip())

        for card in cards:
            path = f"/api/dashboard/{dashboard_id}/dashcard/{card['id']}/card/{card['card_id']}/query"
            rows = []
            for zone in (75, '75'):
                params = [{'id': key, 'type': kind, 'value': value} for key, kind, value in values]
                params.append({'id': 'zone', 'type': 'string/=', 'value': zone})
                result = call('POST', path, {'parameters': params}, session)
                self.assertEqual(result.get('status'), 'completed', f"Card {card['card_id']}: {result.get('error')}")
                rows.append(result['data']['rows'])
            self.assertEqual(rows[0], rows[1], f"Card {card['card_id']} differs by zone value type")
            if card['card']['name'] == 'Fuvarszám':
                self.assertEqual(rows[0][0][0], expected)
                lowercase = [{'id': key, 'type': kind, 'value': 'manhattan' if key == 'borough' else value}
                             for key, kind, value in values]
                lowercase.append({'id': 'zone', 'type': 'string/=', 'value': '75'})
                result = call('POST', path, {'parameters': lowercase}, session)
                self.assertEqual(result.get('status'), 'completed', result.get('error'))
                self.assertEqual(result['data']['rows'][0][0], expected)
            if card['card']['name'] == 'Kereslet kerületenként':
                result = call('POST', path, {'parameters': []}, session)
                self.assertEqual(result.get('status'), 'completed', result.get('error'))
                self.assertEqual({row[0] for row in result['data']['rows']},
                                 {'Bronx', 'Brooklyn', 'Manhattan', 'Queens', 'Staten Island'})


if __name__ == '__main__':
    unittest.main()
