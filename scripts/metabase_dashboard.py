"""Export or recreate the Taximeter dashboard through the local Metabase API.

The manifest contains dashboard definitions, not database credentials or user data.
Import initializes a fresh local Metabase if necessary and requires a populated warehouse.
"""
import argparse
import copy
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / 'reports' / 'metabase_dashboard.json'


def settings():
    result = {}
    for line in (ROOT / '.env').read_text(encoding='utf-8').splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key, value = line.strip().split('=', 1)
            result[key] = value.strip('"\'')
    return {**result, **os.environ}


class Metabase:
    def __init__(self, config):
        self.config = config
        self.url = config.get('TAXIMETER_METABASE_URL', 'http://localhost:' + config.get('METABASE_PORT', '3002')).rstrip('/')
        parsed = urllib.parse.urlparse(self.url)
        if parsed.scheme != 'http' or parsed.hostname not in ('localhost', '127.0.0.1', '::1'):
            raise ValueError('Metabase URL must be a local HTTP address')
        self.session = None
        props = self.call('GET', '/api/session/properties')
        if not props.get('has-user-setup'):
            token = props.get('setup-token')
            if not token:
                raise ValueError('Fresh Metabase has no setup token')
            self.call('POST', '/api/setup', {'token': token,
                      'user': {'email': config['METABASE_ADMIN_EMAIL'], 'password': config['METABASE_ADMIN_PASSWORD'],
                               'first_name': 'Taximeter', 'last_name': 'Admin'},
                      'prefs': {'site_name': 'Taximeter', 'allow_tracking': False}})
        self.session = self.call('POST', '/api/session', {'username': config['METABASE_ADMIN_EMAIL'],
                                                           'password': config['METABASE_ADMIN_PASSWORD']})['id']

    def call(self, method, path, body=None):
        headers = {'Content-Type': 'application/json'}
        if self.session:
            headers['X-Metabase-Session'] = self.session
        req = urllib.request.Request(self.url + path, method=method, headers=headers,
                                     data=None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8'))
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                data = response.read()
                return json.loads(data) if data else None
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f'Metabase {method} {path}: HTTP {exc.code}: {exc.read().decode("utf-8", errors="replace")}') from exc


def export_dashboard(api, dashboard_id, output):
    dashboard = api.call('GET', f'/api/dashboard/{dashboard_id}')
    manifest = {'format_version': 1, 'metabase_version': '0.64.1', 'name': dashboard['name'],
                'description': dashboard['description'], 'parameters': dashboard['parameters'], 'cards': []}
    for dashcard in sorted(dashboard['dashcards'], key=lambda d: (d['row'], d['col'])):
        item = {key: copy.deepcopy(dashcard[key]) for key in
                ('row', 'col', 'size_x', 'size_y', 'parameter_mappings', 'visualization_settings')}
        item['original_card_id'] = dashcard['card_id']
        if dashcard['card_id'] is not None:
            card = api.call('GET', f"/api/card/{dashcard['card_id']}")
            item['card'] = {key: copy.deepcopy(card.get(key)) for key in
                            ('name', 'description', 'display', 'dataset_query', 'visualization_settings')}
        manifest['cards'].append(item)
    maps = api.call('GET', '/api/setting/custom-geojson')
    manifest['map'] = {'id': 'taxi_zones', 'definition': maps['taxi_zones']}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Exported {len(manifest["cards"])} dashboard elements to {output}')


def import_dashboard(api, manifest):
    if manifest.get('format_version') != 1:
        raise ValueError('Unsupported manifest version')
    dbs = api.call('GET', '/api/database')['data']
    matches = [d for d in dbs if d['name'] == 'Taximeter warehouse' and d['engine'] == 'postgres']
    if len(matches) > 1:
        raise ValueError('Multiple Metabase warehouse connections exist; resolve the ambiguity first')
    if not matches:
        connection = {'name': 'Taximeter warehouse', 'engine': 'postgres',
                      'details': {'host': 'postgres', 'port': 5432, 'dbname': 'taximeter',
                                  'user': api.config.get('POSTGRES_USER', 'taximeter'),
                                  'password': api.config['POSTGRES_PASSWORD'], 'ssl': False}}
        matches = [api.call('POST', '/api/database', connection)]
    db_id = matches[0]['id']
    collections = [c for c in api.call('GET', '/api/collection') if c['name'] == 'Taximeter' and not c.get('archived')]
    if len(collections) > 1:
        raise ValueError('Multiple Taximeter collections exist; resolve the ambiguity first')
    collection = collections[0] if collections else api.call('POST', '/api/collection', {'name': 'Taximeter', 'color': '#509ee3'})
    items = api.call('GET', f'/api/collection/{collection["id"]}/items?models=dashboard')['data']
    if any(i['name'] == manifest['name'] and not i.get('archived') for i in items):
        raise ValueError('The Taximeter dashboard already exists in the collection; existing dashboards are never overwritten')

    maps = api.call('GET', '/api/setting/custom-geojson') or {}
    key, definition = manifest['map']['id'], manifest['map']['definition']
    if key in maps and maps[key] != definition:
        raise ValueError('A different taxi_zones map exists; refusing to overwrite it')
    if key not in maps:
        maps[key] = definition
        api.call('PUT', '/api/setting/custom-geojson', {'value': maps})

    dashboard = api.call('POST', '/api/dashboard', {'name': manifest['name'], 'description': manifest['description'],
                                                     'collection_id': collection['id'], 'parameters': manifest['parameters']})
    dashcards = []
    for index, item in enumerate(manifest['cards'], 1):
        old_id = item['original_card_id']
        card_id = None
        if old_id is not None:
            card = copy.deepcopy(item['card'])
            card['dataset_query']['database'] = db_id
            card['collection_id'] = collection['id']
            card_id = api.call('POST', '/api/card', card)['id']
        mappings = copy.deepcopy(item['parameter_mappings'])
        for mapping in mappings:
            if mapping.get('card_id') == old_id:
                mapping['card_id'] = card_id
        dashcards.append({'id': -index, 'card_id': card_id, 'row': item['row'], 'col': item['col'],
                          'size_x': item['size_x'], 'size_y': item['size_y'],
                          'parameter_mappings': mappings, 'visualization_settings': item['visualization_settings']})
        print(f'Created element {index}/{len(manifest["cards"])}', flush=True)
    api.call('PUT', f'/api/dashboard/{dashboard["id"]}', {'dashcards': dashcards, 'parameters': manifest['parameters']})
    print(f'Created dashboard: {api.url}/dashboard/{dashboard["id"]}')
    return dashboard['id']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('export', 'import'))
    parser.add_argument('--dashboard-id', type=int, default=2)
    parser.add_argument('--manifest', type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()
    api = Metabase(settings())
    if args.action == 'export':
        export_dashboard(api, args.dashboard_id, args.manifest)
    else:
        import_dashboard(api, json.loads(args.manifest.read_text(encoding='utf-8')))


if __name__ == '__main__':
    try:
        main()
    except (KeyError, OSError, ValueError, RuntimeError) as error:
        print(f'Error: {error}', file=sys.stderr)
        raise SystemExit(1)
