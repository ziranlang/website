"""Reconcile every saved catalog card with the evidence its Details action opens."""

from collections import Counter
from html import unescape
import json
import re
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import site_reports as site


RING = re.compile(r'<title\s+id="[\w-]+-diagram-title">[^<]*?'
                  r'([\d,]+)\s+passed,\s*([\d,]+)\s+failing,\s*([\d,]+)\s+untested')


def numbers(values):
    return tuple(int(value.replace(',', '')) for value in values)


def report_counts(name):
    # The document reports can put thousands of individual checks above the
    # inventory. Stop at the first summary ring without reading the JSON shards.
    with (site.SITE / 'coverage' / f'{name}.html').open() as page:
        tail = ''
        while chunk := page.read(32768):
            text = tail + chunk
            match = RING.search(text)
            if match:
                return numbers(match.groups())
            if 'id="snapshot-data"' in text:
                break
            tail = text[-512:]
    raise ValueError(f'{name} has no inventory ring')


def inline_counts(card):
    counts = Counter()
    names = set()
    for state, total, items in re.findall(
            r'<h3>(Passed|Failing|Untested) · [^<]+ · (\d+)</h3>\s*<ul>(.*?)</ul>', card, re.S):
        entries = re.findall(r'<code\s*>([^<]+)</code\s*>', items)
        if len(entries) != int(total) or len(set(entries)) != len(entries) or names.intersection(entries):
            raise ValueError('Inconsistent inline export list')
        names.update(entries)
        counts[state] += len(entries)
    return tuple(counts[key] for key in ('Passed', 'Failing', 'Untested'))


class CoverageCatalog(unittest.TestCase):
    def test_sqlite_counts_every_check_once_in_one_report(self):
        db = site.site_databases
        suite = site.read_snapshot('sqlite')['sqlite']
        sql = json.loads((db.DATA / 'sqlite/results.json').read_bytes())
        functions = json.loads((db.DATA / 'client.json').read_bytes())[db.SQLITE]['functions']
        parts = {part: [row for row in suite['features'] if row['part'] == part] for part in db.SQLITE_PARTS}
        self.assertEqual([row for part, rows in parts.items() if part != 'C API' for row in rows],
                         [row for part in parts for row in sql['features'] if row['part'] == part])
        self.assertEqual({row['id']: row['status'] for row in parts['C API']},
                         {name: row['status'] for name, row in functions.items()})
        self.assertEqual(len(suite['features']), len(sql['features']) + len(functions))
        self.assertEqual(len({row['id'] for row in suite['features']}), len(suite['features']))
        self.assertTrue({'highlight', 'rtreecheck', 'geopoly_area'} <= {row['name'] for row in parts['Extensions']})
        # A C function needs a build and at least one recorded call.
        for row in parts['C API']:
            if row['status'] == 'pass':
                self.assertGreater(len(row['cases']), 1, row['id'])
        page = unescape((site.SITE / 'coverage/sqlite.html').read_text())
        text = ' '.join(re.sub(r'<[^>]+>', ' ', page.split('id="snapshot-data"')[0]).split())
        for status, title in (('fail', 'Failing'), ('untested', 'Untested')):
            rows = [row for row in suite['features'] if row['status'] == status]
            if not rows:
                self.assertNotIn(f'{title} · ', text)
                continue
            self.assertIn(f'{title} · {len(rows)} ', text)
            listed = text.split(f'{title} · {len(rows)} ')[1]
            for row in rows:
                self.assertIn(row['name'], listed)
                self.assertIn(row['reason'], listed)
        for name in ('sqlite-c', 'sqlite-extensions'):
            self.assertNotIn(name, site.saved_cards())
            self.assertFalse((site.SITE / 'coverage' / (name + '.html')).exists())
            self.assertIn(f'id="{name}-features"', page)

    def test_sqlite_rejects_missing_evidence(self):
        db = site.site_databases
        data = json.loads((db.DATA / 'inventory.json').read_bytes())
        clients = json.loads((db.DATA / 'client.json').read_bytes())
        calls = json.loads((db.DATA / 'calls.json').read_bytes())
        build = db.client_suite(db.SQLITE, data[db.SQLITE], clients[db.SQLITE], 'https://sqlite.org/')
        complete = db.join_calls(db.SQLITE, build, db.execution_suite(data, clients, calls))
        for tests in calls['clients'][db.SQLITE].values():
            tests['calls'] = [name for name in tests['calls'] if name != 'sqlite3_bind_null']
        sql = db.sqlite()
        suite = db.sqlite_suite(sql, db.join_calls(db.SQLITE, build, db.execution_suite(data, clients, calls)))
        site.site_assembly.validate(suite)
        row = next(row for row in suite['features'] if row['id'] == 'sqlite3_bind_null')
        self.assertEqual((row['status'], row['cases']), ('untested', []))
        self.assertIn('It links, but no test program calls it.', ''.join(db.open_checks(suite)))
        failed = sql['features'][0]
        failed.update(status='fail', reason='The test broke this check.')
        suite = db.sqlite_suite(sql, complete)
        row = next(row for row in suite['features'] if row['id'] == failed['id'])
        self.assertEqual(row['status'], 'fail')
        self.assertIn('The test broke this check.', ''.join(db.open_checks(suite)))
        with self.assertRaisesRegex(ValueError, 'without extensions'):
            db.sqlite_suite(dict(sql, without_extensions={failed['id']: 'error'}), complete)

    def test_links_to_former_database_reports(self):
        script = """
            import { readFileSync } from "node:fs";
            const source = readFileSync(process.argv[1]).toString("base64");
            const worker = (await import(`data:text/javascript;base64,${source}`)).default;
            for (const path of process.argv.slice(2)) {
              const response = await worker.fetch(new Request("https://ziran.run" + path),
                { ASSETS: { fetch: () => new Response("page") } });
              console.log(response.status, response.headers.get("location"));
            }"""
        paths = {'/coverage/sqlite-c': '301 https://ziran.run/coverage/sqlite?depth=c-api',
                 '/coverage/sqlite-c.html?category=Parameters&state=pass':
                     '301 https://ziran.run/coverage/sqlite?category=Parameters&state=pass&depth=c-api',
                 '/coverage/sqlite-extensions/?state=fail': '301 https://ziran.run/coverage/sqlite?state=fail',
                 '/coverage/database-calls': '301 https://ziran.run/coverage?category=Databases',
                 '/coverage/database-calls.html?category=MariaDB&state=pass':
                     '301 https://ziran.run/coverage/mariadb?state=pass',
                 '/coverage/database-calls?category=SQLite': '301 https://ziran.run/coverage/sqlite?depth=c-api',
                 '/coverage/database-calls?category=constructor': '301 https://ziran.run/coverage?category=Databases',
                 '/coverage/sqlite': '200 null'}
        output = site.subprocess.check_output(
            ['node', '--input-type=module', '-e', script, site.SITE / '_worker.js', *paths], text=True)
        self.assertEqual(output.splitlines(), list(paths.values()))

    def test_visitors_see_no_internal_names_for_the_tests(self):
        pages = [site.SITE / 'coverage.html', *(site.SITE / 'coverage').glob('*.html')]
        for page in pages:
            text = page.read_text().split('id="snapshot-data"')[0]
            # Keep descriptions and search words, drop sources, commands and links.
            text = re.sub(r'<(code|pre)\b.*?</\1\s*>|(?:href|value)="[^"]*"|<li>\s*<a.*?</a\s*>', ' ', text, flags=re.S)
            text = ' '.join(text.split())
            with self.subTest(page=page.name):
                self.assertNotRegex(text, r'(?i)zx (?:native )?adapter|portable adapter|outside (?:the )?adapter'
                                          r'|build checks|(?:portable|the) guest\b|exercised on ZX|called on ZX')

    def test_database_reports_preserve_export_inventories(self):
        db = site.site_databases
        inventory = json.loads((db.DATA / 'inventory.json').read_bytes())
        clients = json.loads((db.DATA / 'client.json').read_bytes())
        examples = {'sqlite': ('sqlite3_bind_parameter_count', 'Parameters'),
                    'postgresql': ('PQgetvalue', 'Results and fields'),
                    'mysql': ('mysql_stmt_execute', 'Prepared statements'),
                    'mariadb': ('mariadb_rpl_fetch', 'Binary log'),
                    'duckdb': ('duckdb_from_timestamp', 'Date and time')}
        for key, (symbol, group) in examples.items():
            with self.subTest(key=key):
                suite = site.read_snapshot(key)[key]
                site.site_assembly.validate(suite)
                rows = {row['id']: row for row in suite['features']}
                source = key
                if key == 'sqlite':
                    source = db.SQLITE
                    rows = {name: row for name, row in rows.items() if row['part'] == 'C API'}
                self.assertCountEqual(rows, [name for name, _ in inventory[source]['functions']])
                self.assertEqual(rows[symbol]['category'], group)
                self.assertEqual({name: row['status'] for name, row in rows.items()},
                                 {name: case['status'] for name, case in clients[source]['functions'].items()})

    def test_database_functions_count_once(self):
        db = site.site_databases
        inventory = json.loads((db.DATA / 'inventory.json').read_bytes())
        clients = json.loads((db.DATA / 'client.json').read_bytes())
        calls = json.loads((db.DATA / 'calls.json').read_bytes())
        called = {row['id']: row['cases'] for row in db.execution_suite(inventory, clients, calls)['features']}
        self.assertNotIn('database-calls', site.saved_cards())
        self.assertFalse((site.SITE / 'coverage/database-calls.html').exists())
        for key in inventory:
            report = 'sqlite' if key == db.SQLITE else key
            page = (site.SITE / 'coverage' / (report + '.html')).read_text()
            page = ' '.join(unescape(re.sub(r'<[^>]+>', ' ', page)).split())
            rows = [row for row in site.read_snapshot(report)[report]['features']
                    if row.get('part', 'C API') == 'C API']
            self.assertEqual(len(rows), len({row['id'] for row in rows}))
            for row in rows:
                with self.subTest(database=key, function=row['id']):
                    cases = called[f"{key}/{row['id']}"]
                    if row['status'] == 'pass':
                        self.assertTrue(cases)
                        self.assertEqual(row['cases'], ['zx-' + row['id'], *cases])
                    else:
                        self.assertFalse(cases)
                        # Each open function is on the page with its cause.
                        self.assertIn(row['name'], page)
                        self.assertIn(row['reason'], page)

    def test_database_examples(self):
        cards = site.saved_cards()
        for key in site.site_databases.TAGS:
            with self.subTest(database=key):
                link = site.examples_link(key)
                self.assertTrue(link)
                self.assertIn(f'href="{link}"', cards[key])

    def test_database_calls_reject_stale_inputs(self):
        db = site.site_databases
        inventory = json.loads((db.DATA / 'inventory.json').read_bytes())
        clients = json.loads((db.DATA / 'client.json').read_bytes())
        calls = json.loads((db.DATA / 'calls.json').read_bytes())
        for path in ('modules/duckdb/tests/scalars.h', 'modules/libpq/conninfo.h',
                     'modules/sqlite/statement_provider.h', 'modules/sqlite/build-linux.py',
                     'modules/sqlite/session_provider.h', 'modules/sqlite/vtab.h',
                     'modules/duckdb/callback_provider.h', 'modules/duckdb/build-linux.py',
                     'modules/libpq/engine.c', 'modules/libpq/tests/server.py',
                     'modules/mysql/client/login.h', 'modules/mysql/client/wire.h', 'modules/mysql/host.c',
                     'modules/mysql/tests/mariadb.py', 'modules/mysql/tests/service.py'):
            with self.subTest(path=path):
                self.assertIn(path, calls['inputs'])
                with patch.dict(calls['inputs'], {path: 'stale'}), self.assertRaisesRegex(ValueError, 'client inputs'):
                    db.execution_suite(inventory, clients, calls)
        del calls['clients']['mysql']['modules/mysql/tests/client.c']
        with self.assertRaisesRegex(ValueError, 'execution fixtures'):
            db.execution_suite(inventory, clients, calls)

    def test_database_calls_require_runtime_evidence(self):
        db = site.site_databases
        inventory = json.loads((db.DATA / 'inventory.json').read_bytes())
        clients = json.loads((db.DATA / 'client.json').read_bytes())
        calls = json.loads((db.DATA / 'calls.json').read_bytes())
        suite = db.execution_suite(inventory, clients, calls)
        site.site_assembly.validate(suite)
        observed = {row['id'] for row in suite['features'] if row['status'] == 'pass'}
        linked = {f'{key}/{name}' for key, client in clients.items()
                  for name, row in client['functions'].items() if row['status'] == 'pass'}
        self.assertEqual(observed, linked, 'Add direct client calls for each new public function')
        # Reading a rejected or destroyed result does not show that a function works.
        for row in suite['features']:
            if row['cases']:
                self.assertTrue(any('/result_errors/' not in case for case in row['cases']), row['id'])
        self.assertEqual(len(suite['features']), sum(len(row['functions']) for row in inventory.values()))
        # Functions that cannot apply stay listed with their reason and earn no credit.
        excluded = {f'{key}/{name}': reason for key, rows in db.inventory.NOT_APPLICABLE.items()
                    for name, reason in rows.items()}
        self.assertEqual({row['id']: row['reason'] for row in suite['features'] if 'reason' in row}, excluded)
        self.assertFalse(observed & excluded.keys())
        # Dropping a runtime hit must leave the row untested even when it still links.
        for trace in (row['calls'] for row in calls['clients']['sqlite-c'].values()):
            if 'sqlite3_bind_null' in trace:
                trace.remove('sqlite3_bind_null')
        changed = db.execution_suite(inventory, clients, calls)
        row = next(row for row in changed['features'] if row['id'] == 'sqlite-c/sqlite3_bind_null')
        self.assertEqual((row['status'], row['cases']), ('untested', []))
        trace.append('sqlite3_nonexistent')
        with self.assertRaisesRegex(ValueError, 'Invalid execution evidence'):
            db.execution_suite(inventory, clients, calls)

    def test_refresh_reads_only_the_selected_reports(self):
        saved = site.saved_cards()
        names = ['x-charts', 'go', 'pdf', 'xlsx']
        with patch.object(site, 'read_snapshot', wraps=site.read_snapshot) as read, \
                patch.object(site, 'write_catalog') as write, patch.object(site.subprocess, 'run') as run:
            site.refresh_catalog(names)
        self.assertEqual([call.args[0] for call in read.call_args_list],
                         ['x-charts', 'go', 'go-stdlib', 'pdf', 'xlsx'])
        catalog, = write.call_args.args
        self.assertEqual(catalog.keys(), saved.keys())
        for key in saved.keys() - set(names):
            self.assertEqual(catalog[key], saved[key], key)
        for name in names:
            self.assertEqual(numbers(RING.search(catalog[name]).groups()), report_counts(name))
        self.assertEqual(run.call_args.args[0][2:], [site.SITE / 'coverage.html', *(
            site.SITE / 'coverage' / f'{name}.html' for name in names)])

    def test_go_library_refresh_updates_the_language(self):
        with patch.object(site, 'write_suite') as write, patch.object(site, 'format_catalog') as fmt:
            site.refresh_catalog(['go-stdlib'])
        write.assert_called_once()
        self.assertEqual(write.call_args.args[0], 'go')
        cards, pages = fmt.call_args.args
        self.assertEqual(pages, ['go-stdlib', 'go'])
        self.assertNotIn('go-stdlib', cards)
        self.assertEqual(cards['go'], site.saved_catalog(['go'])['go'])
        self.assertEqual(numbers(RING.search(cards['go']).groups()), report_counts('go'))

    def test_go_inventory_and_explorer(self):
        grammar = site.read_snapshot('go')['go']
        packages = site.read_snapshot('go-stdlib')
        libraries = packages['go-stdlib']
        standard = {s['name'] for s in libraries['sources'] if s['version'] == grammar['inventory_version']}
        api = [f for f in libraries['features'] if f['category'] in standard]
        outside = [i for i, f in enumerate(libraries['features']) if f['category'] not in standard]
        self.assertTrue(outside)
        self.assertEqual(packages['groups']['external']['indices'], outside)
        page = (site.SITE / 'coverage/go.html').read_text()
        data = json.loads(page.split('id="snapshot-data">')[1].split('</script>')[0])
        shown = site.coverage_shards.restore(data['go'])
        self.assertEqual(shown['features'], grammar['features'] + api)
        self.assertEqual(len({f['id'] for f in shown['features']}), len(shown['features']))
        cases = {case for f in shown['features'] for case in f['cases']}
        self.assertEqual(shown['results'], grammar['results'] + [r for r in libraries['results'] if r['id'] in cases])
        self.assertEqual(shown['summary']['backends'], site.validation.backends(shown))
        self.assertEqual(site.catalog_counts('go', shown), report_counts('go'))
        for group, entries in [('grammar', grammar['features']), ('stdlib', api)]:
            indices = data['groups'][group]['indices']
            self.assertEqual([shown['features'][i] for i in indices], entries)
            self.assertIn(f'/coverage/go?depth={group}#go-features', page)
        self.assertIn('/coverage/go-stdlib?depth=external#go-stdlib-features', page)
        self.assertNotIn('go-stdlib', site.saved_cards())
        for report in (site.SITE / 'coverage').glob('*.html'):
            with report.open() as stream:
                nav = stream.read(24000).split('</nav>')
            for block in nav:
                if 'class="section-nav"' in block:
                    self.assertNotIn('href="/coverage/go-stdlib"', block, report.name)
        libraries['inventory_version'] = 'different'
        with self.assertRaisesRegex(ValueError, 'versions differ'):
            site.coverage_go.combine(grammar, libraries)

    def test_refresh_includes_dependent_cards(self):
        saved = site.saved_cards()
        for key in (*site.COMPRESSION, 'react-dom'):
            saved[key] = 'outdated'
        with patch.object(site, 'saved_cards', return_value=saved), \
                patch.object(site.site_compatibility, 'export_reports', return_value=[('react-dom', 'React DOM', {})]), \
                patch.object(site, 'catalog_export_card', return_value='updated') as export:
            catalog = site.saved_catalog(['compression', 'react'])
        self.assertNotIn('compression', catalog)
        for key in site.COMPRESSION:
            self.assertIn(f'id="{key}-card"', catalog[key])
        self.assertEqual(catalog['react-dom'], 'updated')
        self.assertEqual(export.call_args.args[3]['name'], 'react')

    def test_gpu_cards(self):
        data = site.read_snapshot('javascript')
        suite = data['javascript']
        cards = site.gpu_cards(suite)
        groups = site.evidence_ui.groups('javascript', suite, data['measurements']['javascript'])
        explorer = site.explorer('javascript', suite, data['measurements']['javascript'])
        self.assertIn('Receiver-only', explorer)
        for key, pattern in [('webgpu', r'library/(GPU\w*|NavigatorGPU|WGSLLanguageFeatures)(?:\.|$)'),
                             ('webgl', r'library/(WebGL|(?:WEBGL|ANGLE|EXT|KHR|OES|OVR)_)')]:
            indices = [i for i, row in enumerate(suite['features']) if re.match(pattern, row['id'])]
            self.assertTrue(indices)
            self.assertEqual(groups[key]['indices'], indices)
            self.assertIn(f'value="{key}"', explorer)
            counts = Counter(suite['features'][i]['status'] for i in indices)
            self.assertEqual(numbers(RING.search(cards[key]).groups()),
                             tuple(counts[state] for state in ('pass', 'fail', 'untested')))
            for state in counts:
                self.assertIn(f'?depth={key}&amp;state={state}#javascript-features', cards[key])

    def test_details_match_all_cards(self):
        text = (site.SITE / 'coverage.html').read_text()
        cards = re.findall(r'<article\s+id="([\w-]+)-card"[^>]*class="standard-card catalog-card"(.*?)</article>',
                           text, re.S)
        expected = [key for group, (_, keys) in site.GROUPS.items() if group != 'gpu' for key in keys]
        javascript = (site.SITE / 'coverage/javascript.html').read_text()
        expected.extend(key for key in site.evidence_ui.GPU_APIS if f'value="{key}"' in javascript)
        self.assertCountEqual([key for key, _ in cards], expected)
        compression = site.read_snapshot('compression')['compression']['features']
        for key, card in cards:
            with self.subTest(card=key):
                ring, = RING.findall(card)
                counts = numbers(ring)
                legend, = re.findall(r'<ul\s+class="chart-key"[^>]*>(.*?)</ul>', card, re.S)
                values = re.findall(r'<strong\s*>\s*([\d,]+)\s*</strong\s*>', re.sub(r'</?a\b[^>]*>', '', legend))
                self.assertEqual(numbers(values), counts)
                if key == 'react-dom':
                    self.assertIn('popovertarget="react-dom-names"', card)
                    self.assertIn('id="react-dom-names"', card)
                    self.assertEqual(inline_counts(card), counts)
                    continue
                link, = re.findall(r'<a\s+[^>]*href="([^"]+)"[^>]*>\s*Details\s*</a\s*>', card)
                url = urlsplit(unescape(link))
                if key in site.evidence_ui.GPU_APIS:
                    self.assertEqual(url.geturl(), f'/coverage/javascript?depth={key}#javascript-features')
                    expected_card = site.gpu_cards(site.read_snapshot('javascript')['javascript'])[key]
                    self.assertEqual(numbers(RING.search(expected_card).groups()), counts)
                elif key in site.COMPRESSION:
                    category = site.COMPRESSION[key][0]
                    self.assertFalse(url.netloc or url.scheme)
                    self.assertEqual(url.path, '/coverage/compression')
                    self.assertEqual(parse_qs(url.query), {'category': [category], 'state': ['all']})
                    self.assertEqual(url.fragment, 'compression-features')
                    states = Counter(f['status'] for f in compression if f['category'] == category)
                    self.assertEqual(tuple(states[s] for s in ('pass', 'fail', 'untested')), counts)
                else:
                    self.assertEqual(url.geturl(), '/coverage/' + key)
                    self.assertEqual(report_counts(key), counts)


if __name__ == '__main__':
    unittest.main()
