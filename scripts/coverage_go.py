"""Combine independent grammar and standard library measurements."""
from collections import Counter
from hashlib import sha256
import json
from html import escape

import coverage_evidence as evidence
from site_paths import SDK
import coverage_validation as validation


def combine(grammar, libraries):
    version = grammar['inventory_version']
    if version != libraries['inventory_version']:
        raise ValueError('Go grammar and standard library versions differ')
    # refresh.go pins standard packages to the toolchain and external modules
    # to their own releases. A stale standard package must never disappear.
    packages = {}
    for source in libraries['sources']:
        path = source['name']
        if '.' in path.partition('/')[0]:
            continue
        if source['version'] != version:
            raise ValueError(f'Go version mismatch for {path}')
        packages[path] = source
    for suite in (grammar, libraries):
        validation.validate_scores(suite)
    return merge(grammar, libraries, packages)


def kotlin(grammar):
    folder = SDK / 'tests/coverage/kotlin-stdlib'
    inventory = json.loads((folder / 'inventory.json').read_text())
    library, = json.loads((folder / 'report.json').read_text())['suites']
    if (library['name'] != 'kotlin-stdlib' or library['sources'] != inventory['sources']
            or library['sources'][0]['version'] != '2.2.0'):
        raise ValueError('Wrong kotlin-stdlib reference')
    rows = library['results']
    measurement = library.get('measurement', {})
    if rows:
        def digest(values):
            return sha256(json.dumps(values, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()

        probes = [[r['feature'], r['statement']] for r in rows]
        expected = [r['expected'] for r in rows]
        if (not all(measurement.get(k) is True for k in (
                'validated_before_and_after_freeze', 'imports_stable', 'artifacts_stable'))
                or digest(probes) != measurement['probes_sha256']
                or digest(expected) != measurement['artifacts']['reference'] or not all(expected)):
            raise ValueError('Invalid Kotlin standard library measurement')
    # Recompute all feature states from the observations, including the empty baseline.
    suite = dict(name='kotlin-stdlib', features=[], sources=library['sources'], results=rows,
                 summary=dict(library['summary'], case_pass_percent=round(
                     100 * library['summary']['passed'] / len(rows), 2) if rows else 0))
    validation.expand_inventory(suite)
    if [{k: v for k, v in f.items() if k != 'cases'} for f in suite['features']] != library['features']:
        raise ValueError('Inconsistent Kotlin library evidence')
    if rows:
        validation.validate_scores(suite)
    else:
        validation.validate_inventory(suite, inventory)
    validation.validate_scores(grammar)
    return dict(merge(grammar, suite, None), library_measurement=measurement)


def merge(grammar, libraries, packages):
    version = grammar['inventory_version']
    sources = libraries['sources'] if packages is None else list(packages.values())
    features = grammar['features'] + [f for f in libraries['features'] if packages is None or f['category'] in packages]
    ids = {f['id'] for f in features}
    results = grammar['results'] + [r for r in libraries['results'] if r['feature'] in ids]
    if len(ids) != len(features) or len({r['id'] for r in results}) != len(results):
        raise ValueError('Duplicate language feature or case')
    tested = sum(f['status'] != 'untested' for f in features)
    cases = Counter(r['status'] for r in results)
    summary = dict(features=len(features), tested_features=tested, untested_features=len(features)-tested,
                   tested_feature_percent=round(100 * tested / len(features), 2), cases=len(results),
                   passed=cases['pass'], failed=cases['fail'], unresolved=cases['unresolved'],
                   case_pass_percent=round(100 * cases['pass'] / len(results), 2),
                   inventory_complete=all(f['status'] == 'pass' for f in features),
                   backends=validation.backends({'results': results}))
    return dict(name=grammar['name'], inventory_version=version, features=features, results=results,
                summary=summary, sources=grammar['sources'] + sources,
                categories={**grammar['categories'], **{k: v for k, v in libraries['categories'].items()
                                                       if packages is None or k in packages}})


def breakdown(suite, grammar, libraries):
    rows = []
    for key, title, measured in [('grammar', 'Grammar', grammar), ('stdlib', 'Standard library', libraries)]:
        def is_grammar(feature):
            if suite['name'] == 'kotlin':
                return feature['id'].startswith('grammar/')
            return feature['category'] == 'grammar'
        entries = [f for f in suite['features'] if is_grammar(f) == (key == 'grammar')]
        passed = sum(f['status'] == 'pass' for f in entries)
        link = evidence.link(suite['name'], f'{title} · {passed:,} / {len(entries):,} passed', depth=key)
        rows.append(f'<li>{link} · {escape(measured["generated_at"][:10])}</li>')
    return '<ul class="depth-links">' + ''.join(rows) + '</ul>'
