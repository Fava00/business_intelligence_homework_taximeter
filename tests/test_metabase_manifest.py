"""Verify an imported dashboard against the portable definition and live query results."""
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from metabase_dashboard import DEFAULT_MANIFEST, Metabase, settings


@unittest.skipUnless(os.environ.get('TAXIMETER_MANIFEST_TEST') == '1', 'requires an imported dashboard')
class ManifestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = Metabase(settings())
        cls.manifest = json.loads(DEFAULT_MANIFEST.read_text(encoding='utf-8'))
        cls.id = int(os.environ.get('TAXIMETER_DASHBOARD_ID', '2'))
        cls.dashboard = cls.api.call('GET', f'/api/dashboard/{cls.id}')

    def test_definition_and_queries(self):
        expected = self.manifest
        actual = self.dashboard
        self.assertEqual(actual['name'], expected['name'])
        self.assertEqual(len(actual['dashcards']), len(expected['cards']))
        self.assertEqual({p['id'] for p in actual['parameters']}, {p['id'] for p in expected['parameters']})
        by_name = {c['card']['name']: c for c in actual['dashcards'] if c.get('card_id')}
        source_names = {c['card']['name'] for c in expected['cards'] if c['original_card_id'] is not None}
        self.assertEqual(set(by_name), source_names)
        maps = self.api.call('GET', '/api/setting/custom-geojson')
        self.assertEqual(maps[expected['map']['id']], expected['map']['definition'])
        for item in expected['cards']:
            if item['original_card_id'] is None:
                continue
            card = by_name[item['card']['name']]
            self.assertEqual(card['card']['dataset_query']['stages'][0]['native'],
                             item['card']['dataset_query']['stages'][0]['native'])
            self.assertEqual({x['parameter_id'] for x in card['parameter_mappings']},
                             {x['parameter_id'] for x in item['parameter_mappings']})
        for name in ('Fuvarszám', 'Előrejelzés – időrendi teszt és MAE',
                     'Történeti teszt – tényleges és másnapra becsült kereslet',
                     'Magas becsült kereslet – 2025. július 1.',
                     'Előrejelzési hiba zónánként és szolgáltatásonként',
                     'Időjárási helyek összehasonlítása',
                     'Havi kereslet – kattints a hónapra',
                     'Időjárás és kereslet naponként, napszakonként'):
            card = by_name[name]
            result = self.api.call('POST', f"/api/dashboard/{self.id}/dashcard/{card['id']}/card/{card['card_id']}/query", {'parameters': []})
            self.assertEqual(result.get('status'), 'completed', result.get('error'))
            self.assertTrue(result['data']['rows'], name)


if __name__ == '__main__':
    unittest.main()
