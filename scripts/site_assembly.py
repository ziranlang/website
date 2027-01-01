"""Mode-specific x86 inventory and reusable coverage reports for native APIs."""
from collections import Counter
from html import escape
import json
import re
from pathlib import Path

MODES = {'x86-64': 64, 'x86-32': 32, 'x86-16': 16}
TOTALS = {64: 4690, 32: 4169, 16: 4169}
REFERENCE = 'https://github.com/icedland/iced/blob/v1.21.0/src/UnitTests/Intel/Encoder/OpCodeInfos.txt'
STATES = ('pass', 'fail', 'untested')


def validate(suite):
    features, results = suite['features'], suite['results']
    observed = {row['id']: row['status'] for row in results}
    if not features or len({f['id'] for f in features}) != len(features) or len(observed) != len(results):
        raise ValueError('Empty inventory or duplicate feature or case ID')
    allowed = set(STATES) if suite.get('name') == FORMS else {'pass', 'fail'}
    if set(observed.values()) - allowed or set(observed) != {c for f in features for c in f['cases']}:
        raise ValueError('Invalid or missing case evidence')
    for feature in features:
        states = [observed[c] for c in feature['cases']]
        status = 'fail' if 'fail' in states else 'pass' if set(states) == {'pass'} else 'untested'
        if feature['status'] != status:
            raise ValueError(f'Unsupported result for {feature["id"]}')
    suite['categories'] = sorted({row['category'] for row in features})
    suite['summary'] = {'features': len(features)}


def group_rows(site, key, suite):
    """Count each group. A suite with parts gets one table body for each part, with its total first."""
    def row(title, features, kind='', scope='row', **filters):
        totals = Counter(f['status'] for f in features)
        cells = ''.join(f'<td data-label="{label}">{site.evidence_ui.count(key, totals[s], state=s, **filters)}</td>'
                        for s, label in zip(STATES, ('Passed', 'Failing', 'Untested')))
        return f'<tr{kind}><th scope="{scope}">{escape(title)}</th>{cells}</tr>'

    bodies = []
    for part in dict.fromkeys(f.get('part') for f in suite['features']):
        features = [f for f in suite['features'] if f.get('part') == part]
        filters = dict(depth=site.evidence_ui.slug(part)) if part else {}
        rows = [row(part, features, ' class="part"', 'rowgroup', **filters)] if part else []
        groups = sorted({f['category'] for f in features})
        if groups != [part]:
            rows += [row(group, [f for f in features if f['category'] == group], category=group, **filters)
                     for group in groups]
        bodies.append(f'<tbody>{"".join(rows)}</tbody>')
    return ''.join(bodies)


def report(site, catalog, key, suite, category, title, scope, reference, note, command, *, related=(), intro='',
           details='', aliases=()):
    validate(suite)
    counts = site.catalog_counts(key, suite)
    catalog[key] = site.catalog_card(key, title, counts, category=category, scope=scope,
        examples=site.examples_link(key),
        tag_anchor=site.reference_tag_anchor(key, reference, title), url='/coverage/' + key,
        link=lambda state, text: site.evidence_ui.link(key, text, state=state),
        blob=' '.join((key, title, category, scope, site.REFERENCE_TAGS[key])))
    links = ''.join(f'<a href="{escape(url)}">{escape(label)}</a>' for label, url in related)
    content = f'''<section><div class="suite-overview"><div><h1>{escape(title)}</h1>
      <p><strong>{counts[0]:,} / {sum(counts):,} passed</strong> · {escape(scope)} · {escape(suite['utc'])}</p>
      <p>{escape(note)}</p>{intro}
      <nav class="report-links"><a href="/coverage?category={category}">{category}</a>
      <a href="{escape(reference)}">{escape(site.REFERENCE_TAGS[key])} reference</a>{links}</nav></div>
      {site.coverage_ring(key, title, counts)}</div>
      <div class="table-wrap"><table class="inventory"><thead><tr><th scope="col">Group</th>
      <th scope="col">Passed</th><th scope="col">Failing</th><th scope="col">Untested</th></tr></thead>
      {group_rows(site, key, suite)}</table></div>
      {site.explorer(key, suite, {}, label=title, units='entries', aliases=aliases)}
      {details}<h2>Reproduce locally</h2><pre><code>{escape(command)}</code></pre></section>'''
    site.write_page(key, title + ' coverage', scope, content, {
        key: suite, 'measurements': {key: {}}, 'groups': site.evidence_ui.groups(key, suite, {})})
    return counts


def render(site, catalog, key, suite):
    bits = MODES[key]
    if suite['bits'] != bits or len(suite['features']) != TOTALS[bits]:
        raise ValueError(f'Incomplete x86 inventory for {bits}-bit mode')
    for row in suite['features']:
        if row['cases'] and row['cases'] != [row['id'] + '/' + s for s in ('AT&T', 'Intel')]:
            raise ValueError('Each tested form needs both syntaxes')
    note = ('Each entry counts one instruction form defined for this mode by iced-x86 1.21.0. '
            'A pass requires both AT&T and Intel syntax to produce the reference opcode and operands. '
            'For forms without a single decoded instruction, the emitted bytes must match the independent encoder. '
            'Each test samples one operand combination and checks the object without executing the instruction. '
            'A memory operand distinguishes direction when available. EVEX and MVEX cases specify the encoding explicitly. Unnamed KNC operations use the opcode suffix from iced.')
    if bits != 64:
        note += (f' Every source starts in .code{bits} mode inside an ELF64 object. A rejected mode directive '
                 'fails the build before the instruction is reached. This test does not measure ELF32 linking.')
    if not suite['results']:
        note += ' This mode has inventory data only. No assembly results have been recorded.'
    return report(site, catalog, key, suite, 'Assembly', f'x86 · {bits}-bit', 'Instruction encoding',
                  REFERENCE, note, 'uv run --no-project --with iced-x86==1.21.0 --with pyelftools==0.32 python -B tests/coverage/assembly/run.py')


EXECUTION = 'x86-zx'
FORMS = 'x86-zx-forms'
KEYS = (FORMS, EXECUTION, *MODES)
GNU = 'https://sourceware.org/binutils/docs/as/i386_002dVariations.html'
PROBES = Path(__file__).resolve().parents[2] / 'tests/coverage/assembly/probes.json'


def programs():
    for name, group, title, expected, att, intel, *streams in json.loads(PROBES.read_text()):
        console, = streams or [{'stdin': '', 'stdout': ''}]
        for syntax, body in [('AT&T', att), ('Intel', intel)]:
            prefix = '.intel_syntax noprefix\n' if syntax == 'Intel' else ''
            source = f'{prefix}.text\n.globl main\nmain:\n{body}\nret\n'
            yield name + '/' + syntax, source, expected, group, title, console


def execution_suite(observations, utc):
    features, results = {}, []
    for case, source, expected, group, title, console in programs():
        name = case.split('/')[0]
        row = features.setdefault(name, dict(id=name, name=title, category=group, url=GNU,
                                             status='pass', cases=[]))
        row['cases'].append(case)
        actual = observations[case]
        if (actual['reference'] != expected or actual['source'] != source or
                actual['stdin'] != console['stdin'] or actual['reference_output'] != console['stdout']):
            raise ValueError(f'Incorrect reference or stale program for {case}')
        backends = {}
        for key in ('zx', 'native'):
            if key not in actual:
                backends[key] = 'unresolved'
            elif actual[key] == expected and actual.get(key + '_output') == console['stdout']:
                backends[key] = 'pass'
            else:
                backends[key] = 'fail'
        passed = (actual.get('build') == actual.get('export') == 0 and
                  all(state == 'pass' for state in backends.values()))
        if not passed:
            row['status'] = 'fail'
        detail = ' · '.join(f'{label} {actual.get(stage, "not run")}' for stage, label in (
            ('reference', 'GNU'), ('build', 'ZX build'), ('zx', 'ZX run'),
            ('export', 'Native build'), ('native', 'Native run')))
        if any(console.values()) or actual.get('zx_output') or actual.get('native_output'):
            detail += ' · stdin ' + repr(actual['stdin'])
            for key in ('reference', 'zx', 'native'):
                if key + '_output' in actual:
                    detail += f" · {key} stdout {actual[key + '_output']!r}"
        results.append(dict(id=case, status='pass' if passed else 'fail', backends=backends,
                            detail=detail + '\n' + source))
    if observations.keys() != {item['id'] for item in results}:
        raise ValueError('Unexpected assembly observations')
    suite = dict(name=EXECUTION, features=list(features.values()), results=results, utc=utc, observations=observations)
    validate(suite)
    return suite


def render_execution(site, catalog, suite):
    if execution_suite(suite['observations'], suite['utc']) != suite:
        raise ValueError('Inconsistent assembly execution evidence')
    note = ('Each entry is one small Linux x86-64 main routine. Both GNU AT&T '
            'and Intel noprefix sources must assemble with GNU as and build to a saved ZX image. '
            'Running that image and its native export must match the system executable’s exit status '
            '(the low eight bits of main) and exact stdout for the same input. Build statuses must be zero. '
            'These samples measure only '
            'the listed programs. Other operands, instructions and backends remain unmeasured. '
            'The separate encoding inventories check object bytes without running instructions.')
    table = site.evidence_ui.backend_table(suite, {'zx': 'Saved ZX image', 'native': 'Native export'},
                                          'Cases by syntax', 'Assembly', site.evidence_ui.count)
    return report(site, catalog, EXECUTION, suite, 'Assembly', 'x86-64 → ZX examples', 'Selected programs · ZX and native',
                  GNU, note, 'python3 -B tests/coverage/assembly/execution.py',
                  related=(('Instruction execution', '/coverage/' + FORMS), ('64-bit encoding', '/coverage/x86-64')),
                  details=table)


def refresh(site, catalog):
    for key in MODES:
        render(site, catalog, key, site.read_snapshot(key)[key])
    render_execution(site, catalog, site.read_snapshot(EXECUTION)[EXECUTION])
    render_forms(site, catalog, site.read_snapshot(FORMS)[FORMS])


def target_detail(batch, index):
    # Each controlled output ends in putchar. Exclude the common frame and print code.
    chunk = batch['source'].split('call putchar\n')[index]
    intel = '.intel_syntax noprefix' in batch['source']
    if index == 0:
        chunk = chunk.split('mov rbp, rsp\n' if intel else 'movq %rsp, %rbp\n', 1)[1]
    setup, body = chunk.split(f'.Ltarget{index}:\n')
    instruction, tail = body.split(f'\n.Lafter{index}:\n')
    tail = tail.removesuffix('movzx edi, al\n' if intel else 'movzbl %al, %edi\n')
    tail = tail.replace('nop\n' * 128, '128 × nop\n')
    return ' → '.join([*setup.splitlines(), f'[{instruction}]', *tail.splitlines()])


def setup_rejected(batch, index):
    # Generated programs have one source line per expanded line, without macros.
    # Only attribute a setup failure when the diagnostic quotes that exact line.
    diagnostic = batch.get('diagnostic', '')
    match = re.match(r'expanded line ([0-9]+): ', diagnostic)
    if not match or batch.get('build') == 0:
        return False
    lines = batch['source'].splitlines()
    line = int(match[1])
    return (0 < line <= lines.index(f'.Ltarget{index}:') and
            diagnostic.endswith(': ' + lines[line - 1]))


def form_suite(inventory, checks, batches, targets, utc):
    """Keep source acceptance independent of the observed effect of a controlled instruction."""
    samples = {row['id']: row['detail'].split(' · ')[0] for row in inventory['results']}
    if (len(inventory['features']) != TOTALS[64] or checks.keys() != samples.keys() or
            len(checks) != 2 * TOTALS[64] or not targets.keys() <= checks.keys()):
        raise ValueError('Incomplete x86-64 lowering inventory')
    results, features = [], []
    used = set()
    for entry in inventory['features']:
        cases = [entry['id'] + '/' + syntax for syntax in ('AT&T', 'Intel')]
        paired = [[(key.split('/')[0], index, raw) for key, index, raw in targets.get(case, [])]
                  for case in cases]
        if entry['cases'] != cases or paired[0] != paired[1]:
            raise ValueError(f'Unpaired instruction evidence for {entry["id"]}')
        for start, _, _ in paired[0]:
            att, intel = (batches[f'{start}/{syntax}'] for syntax in ('AT&T', 'Intel'))
            if att['reference_output'] != intel['reference_output']:
                raise ValueError(f'Dialects disagree on GNU results for batch {start}')
        states = []
        for case in cases:
            diagnostic = checks[case]
            details = [f'Encoding sample: {samples[case]} · Lowering: {diagnostic or "accepted"}']
            examples = targets.get(case, [])
            row = dict(id=case, diagnostic=diagnostic, targets=examples, status='untested')
            if examples:
                outcomes = {'zx': 'pass', 'native': 'pass'}
                for key, index, raw in examples:
                    batch = batches[key]
                    if (key.split('/')[-1] != case.split('/')[-1] or (key, index) in used or
                            batch['reference'] != 0 or not 0 <= index < len(batch['reference_output'])):
                        raise ValueError(f'Invalid instruction position for {case}')
                    used.add((key, index))
                    source = target_detail(batch, index)
                    expected = ord(batch['reference_output'][index])
                    detail = f'{source} · GNU bytes {raw} · GNU result byte {expected}'
                    if batch.get('build') != 0:
                        detail += f' · ZX build {batch.get("build", "missing")}'
                        if batch.get('diagnostic'):
                            detail += ' · ' + batch['diagnostic']
                    if setup_rejected(batch, index):
                        details.append(detail + ' · Setup rejected before target · No ZX or native result')
                        for backend in outcomes:
                            if outcomes[backend] != 'fail':
                                outcomes[backend] = 'untested'
                        continue
                    for backend, build in [('zx', 'build'), ('native', 'export')]:
                        output = batch.get(backend + '_output', '')
                        value = ord(output[index]) if index < len(output) else None
                        if (batch.get(build) != 0 or batch.get(backend) != 0 or
                                len(output) != len(batch['reference_output']) or value != expected):
                            outcomes[backend] = 'fail'
                        detail += f' · {backend} {value if value is not None else "missing"}'
                    details.append(detail)
                status = ('fail' if 'fail' in outcomes.values() else
                          'untested' if 'untested' in outcomes.values() else 'pass')
                row.update(backends=outcomes, status=status)
            else:
                details.append('No execution test')
            row['detail'] = '\n'.join(details)
            results.append(row)
            states.append(row['status'])
        status = 'fail' if 'fail' in states else 'pass' if set(states) == {'pass'} else 'untested'
        features.append(dict(entry, status=status))
    if not used or len(used) != sum(len(b['reference_output']) for b in batches.values()):
        raise ValueError('Incomplete program output mapping')
    suite = dict(name=FORMS, utc=utc, features=features, results=results, batches=batches)
    validate(suite)
    return suite


def render_forms(site, catalog, suite):
    checks = {r['id']: r['diagnostic'] for r in suite['results']}
    targets = {r['id']: r['targets'] for r in suite['results'] if r['targets']}
    inventory = site.read_snapshot('x86-64')['x86-64']
    if form_suite(inventory, checks, suite['batches'], targets, suite['utc']) != suite:
        raise ValueError('Inconsistent x86-64 instruction evidence')
    accepted = sum(not error for error in checks.values())
    note = ('The denominator includes every 64-bit instruction form in iced-x86 1.21.0. '
            'For each controlled test, the GNU assembler identifies the target bytes and iced decodes the form. '
            'Both AT&T and Intel must produce the expected result byte on GNU, the saved ZX image and its native export. '
            'The brackets mark the tested instruction. Each result is the low byte of EAX after the shown steps. '
            'These tests sample specific inputs and effects, including '
            'both outcomes of conditional instructions. They do not verify every operand or processor state.')
    observations = sum(len(batch['reference_output']) for batch in suite['batches'].values())
    rejected = sum(batch['build'] != 0 for batch in suite['batches'].values())
    setup = sum(setup_rejected(batch, 0) for batch in suite['batches'].values())
    details = f'''<h2>Reading the results</h2><p>The {observations:,} GNU reference bytes across both syntaxes
        include repeated tests of the same form. Each form counts once. The ZX build failed for
        {rejected:,} of {len(suite['batches']):,} controlled programs. In {setup:,} programs the frontend
        rejected setup before reaching the target. These forms stay untested. A rejection of the target
        counts as a failure.</p><p>Vector tests compare every 64-bit chunk of the destination with the expected lanes.
        A result byte of 1 means every bit matched. Mask comparisons check the full mask register.
        In a separate GNU check, replacing each vector target with NOP must change its observed result.
        Floating-point tests use finite values with exactly representable results. They check operand
        order and preserved scalar lanes. They do not establish rounding or exception behavior for
        all inputs. Conversions include fractional inputs to distinguish rounding from truncation. In arithmetic tests that use
        SETC, SETO, SETZ, SETS and SETP together, bits 0 through 4 record carry, overflow, zero, sign
        and even parity respectively. For example, adding one to the largest signed byte produces
        10 (overflow and sign).</p><p>Rotate tests check the result byte, carry after a full turn,
        overflow for a single step and preserved flags for a masked count of zero. Bit tests include
        indices beyond the register width. For BSF and BSR with a zero input, the test reads only
        the zero flag because the destination is undefined.</p><h2>Frontend checks</h2><p>Ziran’s compiler accepted {accepted:,} and rejected
        {len(checks) - accepted:,} of {len(checks):,} encoding samples across both syntaxes. The explorer lists
        the exact source and diagnostic. The controlled programs can use different operands from the encoding
        samples. Acceptance alone never counts as execution. Forms without a controlled test stay untested,
        including those with rejected samples.</p>'''
    command = ('uv run --no-project --with iced-x86==1.21.0 --with pyelftools==0.32 '
               'python -B tests/coverage/assembly/forms.py --require-complete')
    return report(site, catalog, FORMS, suite, 'Assembly', 'x86-64 → ZX', 'Instruction execution',
                  REFERENCE, note, command, related=(('Program examples', '/coverage/' + EXECUTION),
                                                     ('Encoding', '/coverage/x86-64')), details=details)
