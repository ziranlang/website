"""Use one set of feature indices for inventory depth counts and explorer filters."""

from collections import Counter
from functools import lru_cache
import json
import re
from hashlib import sha256
from html import escape
from urllib.parse import urlencode

from site_paths import SDK as ROOT
from coverage_validation import OUTCOMES, RUNTIME_REPOS, backends, corpus_counts
import coverage_profiles
import site_behavior as behavior

RELATED = {
    'html': ('handlers', 'web', 'rendering'),
    'sdk': ('sdk', 'platform', 'checkout'),
    'css': ('properties', 'rendering'),
    'three': ('rendering',),
    'react': ('accessibility', 'reader', 'workflows'),
    'mui': ('accessibility', 'reader', 'workflows'),
    'typescript': ('ts-corpus', 'diagnostics', 'declarations'),
    'javascript': ('async', 'throws', 'parse', 'modules', 'generated'),
}


SAMPLES = {
    'javascript': ('test262', 'interactions', 'random'),
    'typescript': ('typescript', 'invalid'),
    'html': ('html',),
    'css': ('css',),
}


@lru_cache(maxsize=1)
def samples():
    from site_conformance import LABELS, validate
    report = json.loads((behavior.SITE / 'assets/conformance.json').read_text())
    return {key: (LABELS[key], suite) for key, suite in validate(report).items()}


def related_checks(name):
    """Link original observations. Different profiles may check the same program."""
    rows = []

    def row(page, key, title, suite):
        counts = coverage_profiles.counts(suite)
        links = []
        for state, label in (('pass', 'passed'), ('fail', 'failing')):
            value = counts[label]
            fragment = 'observations' if page == 'behavior' else 'conformance-cases'
            target = f'/coverage/{page}?suite={key}&amp;state={state}#{fragment}'
            links.append(f'<a class="{state}-count" href="{target}">{value:,} {label}</a>')
        links.append(f'{counts["untested"]:,} untested')
        rows.append(f'<li><span>{escape(title)}</span><span>{" · ".join(links)}</span></li>')

    for key in RELATED.get(name, ()):
        profile = profiles()[key]
        row('behavior', key, profile['title'], profile)
    for key in SAMPLES.get(name, ()):
        title, sample = samples()[key]
        row('conformance', key, title, sample)
    if not rows:
        return ''
    note = ''
    label = 'profile' if len(rows) == 1 else 'profiles'
    summary = f'{len(rows)} {label}'
    if name == 'typescript':
        failed = [r for r in profiles()['diagnostics']['results'] if r['status'] == 'fail']
        groups = Counter(behavior.diagnostic_difference(r) for r in failed)
        if groups:
            summary = f'<span class="fail-count">{len(failed):,} mismatches</span>'
            links = ''.join(f'<li>{behavior.link("diagnostics", f"{groups[key]:,} · {label}", key)}</li>'
                            for key, label in behavior.DIFFERENCES.items() if groups[key])
            note = f'<ul>{links}</ul>'
    # A native details element keeps the disclosure keyboard operable without
    # script and collapses every row until the reader asks for it.
    return ('<details class="related-checks">'
            f'<summary>Related checks<span class="related-total">{summary}</span></summary>'
            f'<ul>{"".join(rows)}</ul>{note}</details>')


def link(name, text, **filters):
    query = escape(urlencode(filters))
    return f'<a href="/coverage/{name}?{query}#{name}-features">{escape(text)}</a>'


def count(name, number, label='', **filters):
    text = f'{number:,}{label}'
    return link(name, text, **filters) if number else text


GPU_APIS = {'webgpu': 'WebGPU', 'webgl': 'WebGL'}


def gpu_groups(features):
    groups = {key: {'title': f'{label} API entries', 'indices': []} for key, label in GPU_APIS.items()}
    for index, feature in enumerate(features):
        source, _, member = feature['id'].partition('/')
        if source != 'library':
            continue
        interface = member.partition('.')[0]
        if interface.startswith('GPU') or interface in ('NavigatorGPU', 'WGSLLanguageFeatures'):
            groups['webgpu']['indices'].append(index)
        elif interface.startswith(('WebGL', 'WEBGL_', 'ANGLE_', 'EXT_', 'KHR_', 'OES_', 'OVR_')):
            groups['webgl']['indices'].append(index)
    return {key: group for key, group in groups.items() if group['indices']}


def slug(part):
    return part.lower().replace(' ', '-')


def groups(name, suite, measured):
    groups = {}
    features = suite['features']

    def select(key, title, condition):
        indices = [i for i, feature in enumerate(features) if condition(feature)]
        if indices:
            groups[key] = {'title': title, 'indices': indices}

    if name in {'javascript', 'typescript'}:
        select('esnext', 'ESNext declarations', lambda f: f['category'] == 'library' and f['id'].startswith('library/'))
        select('dom', 'DOM declarations including console', lambda f: f['id'].startswith('library/') and '/lib.dom.d.ts#' in f['url'])
        select('ecma', 'ECMA-262 globals and built-ins', lambda f: f['category'] == 'ECMAScript')
    if name == 'lua':
        select('luajit', 'LuaJIT extensions', lambda f: f['category'] == 'LuaJIT')
        select('stdlib', 'Lua 5.1 library names', lambda f: f['category'] in {'library', 'Lua 5.1 registrations'})
    if name == 'kotlin':
        select('grammar', 'grammar rules', lambda f: f['id'].startswith('grammar/'))
        select('stdlib', 'standard library declarations', lambda f: not f['id'].startswith('grammar/'))
    if name == 'pascalscript':
        select('tokens', 'tokens', lambda f: not f['id'].startswith('stdlib-'))
        select('stdlib', 'standard library entries', lambda f: f['id'].startswith('stdlib-'))
    if name in {'go', 'rust'}:
        select('grammar', 'grammar productions', lambda f: f['category'] == 'grammar')
        select('stdlib', 'standard library entries', lambda f: f['category'] != 'grammar')
    if name == 'go-stdlib':
        select('external', 'third-party entries', lambda f: '.' in f['category'].partition('/')[0])
    if name == 'css':
        select('supports', 'properties checked by query in this inventory',
               lambda f: f['category'] == 'properties' and f['cases']
               and all(c.startswith(('supports-', 'query-')) for c in f['cases']))
    if name == 'html':
        select('handlers', 'handler declarations', lambda f: f['category'] == 'handlers'
               and f['cases'] and all(c.startswith('handler-content-') for c in f['cases']))
    if name == 'three':
        select('constants', 'constant exports', lambda f: f['category'] == 'Constants')
    if name == 'javascript':
        groups.update(gpu_groups(features))
        unresolved = {r['feature'] for r in suite['results'] if r['status'] == 'unresolved'}
        no_assertion = {r['feature'] for r in suite['results'] if str(r.get('expected')) == '0'}
        select('unresolved', 'without a reference result', lambda f: f['id'] in unresolved)
        select('zero', 'with zero reference assertions', lambda f: f['id'] in no_assertion)
        select('unsampled', 'unsampled files', lambda f: f['id'].startswith('test/') and f['category'] != 'Outside adapter'
               and f['status'] == 'untested' and f['id'] not in unresolved)
    elif any('part' in f for f in features):
        for part in dict.fromkeys(f['part'] for f in features):
            select(slug(part), part, lambda f: f['part'] == part)
    else:
        select('single', 'with one registered case', lambda f: len(f['cases']) == 1)
    if 'comparison' in measured:
        for key in ('regressed', 'recovered'):
            ids = set(measured['comparison'][key])
            select(key, f'with {key} cases', lambda f: ids.intersection(f['cases']))
    return groups


def depth(name, suite, measured):
    labels = [count(name, len(g['indices']), ' ' + g['title'], depth=key)
              for key,g in groups(name, suite, measured).items() if key not in ('regressed','recovered')]
    return '<p class="depth-links">' + ' · '.join(labels) + '</p>' if labels else ''


@lru_cache(maxsize=1)
def profiles():
    return behavior.load()


def overview(name, suite, measured):
    targets = ', '.join(escape(k) for k in suite['summary'].get('backends', {})) or 'No target breakdown'
    delta = behavior.change_text(measured.get('comparison'), lambda text,key: link(name, text, depth=key))
    label = 'Grammar changes' if name == 'go' else 'Changes'
    return f'<p>Targets · {targets}</p><p>{label} · {delta}</p>'


def record_comparison(name, data, suite, measured):
    old = data[name]
    baseline = data['measurements'][name]
    if baseline['generated_at'] == measured['generated_at']:
        if 'comparison' in baseline:
            measured['comparison'] = baseline['comparison']
        return
    if (old.get('inventory_version') == suite.get('inventory_version') and
            [s.get('sha256') for s in old['sources']] == [s.get('sha256') for s in suite['sources']]):
        measured['comparison'] = behavior.compare(old['results'], suite['results'], baseline['generated_at'])


def previous_run(name, suite, measured, git):
    """Seed a first comparison from the last distinct published measurement."""
    import json
    import coverage_shards
    from datetime import datetime
    file = f'site/coverage/{name}.html'
    marker = '<script type="application/json" id="snapshot-data">'
    for commit in git('log', '-n', '40', '--format=%H', '--diff-filter=AM', '--', file).splitlines():
        source = git('show', f'{commit}:{file}')
        if marker not in source:
            continue
        old = json.loads(source.split(marker, 1)[1].split('</script>', 1)[0])
        if name not in old.get('measurements', {}):
            continue
        stamp = old['measurements'][name]['generated_at']
        if datetime.fromisoformat(stamp) >= datetime.fromisoformat(measured['generated_at']):
            continue
        coverage_shards.restore_measurement(old, name, lambda path: git('show', f'{commit}:site/{path}').encode())
        record_comparison(name, old, suite, measured)
        return


def backend_table(suite, names, heading, label, count):
    totals = backends(suite)
    if not totals:
        return ''
    columns = [(state, field) for state, field in OUTCOMES
               if any(field in row for row in totals.values())]
    headers = ''.join(f'<th scope="col">{field.title()}</th>' for _, field in columns)
    rows = []
    for key, row in totals.items():
        cells = ''.join(f'<td>{count(suite["name"], row.get(field, 0), outcome=key + ":" + state)}</td>'
                        for state, field in columns)
        rows.append(f'<tr><th scope="row">{escape(names.get(key, key))}</th>{cells}</tr>')
    return (f'<h3>Execution backends</h3><div class="table-wrap"><table aria-label="{label} backend results">'
            f'<thead><tr><th scope="col">{heading}</th>{headers}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def provenance(suite, measured):
    if suite.get('previous_inventory'):
        return '<p>Inventory only. The saved run used an earlier upstream version and receives no credit.</p>'
    commit = measured['commit']
    inputs = measured.get('inputs', [])

    def changed(item):
        path = (ROOT / item['path']).resolve()
        if not path.is_relative_to(ROOT):
            return True
        return not path.is_file() or sha256(path.read_bytes()).hexdigest() != item['sha256']
    status = 'Saved run · current inputs unverified'
    if any(changed(item) for item in inputs):
        status = 'Stale run · source inputs changed'
    if measured.get('archived_toolchain'):
        status = 'Archived run · earlier toolchain · current checkout unverified'
    for name, rev in sorted(measured.get('runtime_revisions', {}).items()):
        if name not in RUNTIME_REPOS or not re.fullmatch('[a-f0-9]{40}', rev) or not measured.get('archived_toolchain'):
            raise ValueError('Invalid archived runtime metadata')
        repo = "ziran-compiler" if name == "compiler" else name
        status += f' · <a href="https://git.waozi.xyz/ziran/{repo}/commit/{rev}">{name} {rev[:12]}</a>'
    freeze = measured.get('freeze', {})
    artifacts = freeze.get('artifacts', {})
    measurement = suite.get('measurement', {})
    if bool(freeze) != bool(measurement):
        raise ValueError('Incomplete frozen evidence')
    if freeze:
        capture = measurement.get('capture')
        encoded = json.dumps(capture, separators=(',', ':'), ensure_ascii=False).encode()
        if (freeze != {k: v for k, v in measurement.items() if k != 'capture'}
                or capture != dict(suite=suite['name'], commit=commit, inputs=inputs)
                or sha256(encoded).hexdigest() != freeze['capture_sha256']
                or not freeze['artifacts_stable'] or not freeze['validated_before_and_after_freeze']
                or not all(re.fullmatch('[a-f0-9]{64}', v) for v in artifacts.values())):
            raise ValueError(f'Inconsistent frozen evidence for {suite["name"]}')
    tools = ' · '.join(f'{key.title()} <code>{artifacts[key][:12]}</code>' if key in artifacts
                       else f'{key.title()} hash unavailable' for key in ('compiler', 'runner'))
    description = ('These checks measure behavior. They do not show whether it comes from Ziran’s portable modules '
                   'or from older code in the runtime.')
    if suite['name'] == 'pdf':
        # A feature can have both dictionary and page probes. Count each passing
        # feature once, including in older reports that predate the split totals.
        passed = [f for f in suite['features'] if f['status'] == 'pass']
        pages = sum(any(not case.startswith('structure/') for case in f['cases']) for f in passed)
        description = (f'Page tests passed for {pages:,} features. Another {len(passed) - pages:,} '
                       'passed only PDF object structure checks. Those checks do not verify how a page renders.')
    scope = ''
    if suite['name'] == 'three' and measurement.get('webgl2'):
        browser = sum(set(row['backends']) == {'webgl2'} for row in suite['results'])
        scope = (f'<p>{browser:,} cases run only in a browser with WebGL2. '
                 'The remaining cases run in both the ZX interpreter and a native executable.</p>')
    if suite['name'] == 'javascript':
        eligible, excluded = corpus_counts(suite)
        total = eligible + excluded
        scope = (f'<p><strong>Test262 · {total:,} JavaScript files</strong><br>'
                 f'{excluded:,} of {total:,} that the test program cannot run · {eligible:,} eligible for comparison · '
                 f'{suite["sampling"]["selected"]:,} selected. All files and API entries count.</p>')
    if suite['name'] == 'typescript':
        scope = '<p>The <a href="/coverage/behavior">diagnostic chart</a> uses a separate saved run.</p>'
    return (f'<p><strong>{status}</strong> · {escape(measured["generated_at"][:10])} · '
            f'<code>{escape(commit[:12])}</code><br>{tools}</p>{scope}'
            f'<p>{description} '
            '<a href="/coverage/method">How to read the evidence</a></p>')
