"""Publish the database reports: one for SQLite, one for each client library and one for recorded calls."""
from collections import Counter
from hashlib import sha256
from html import escape
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
from urllib.parse import urlencode

import site_assembly
import site_evidence

from site_paths import SDK as ROOT
DATA = ROOT / 'tests/coverage/databases'

spec = spec_from_file_location('database_inventory', DATA / 'inventory.py')
inventory = module_from_spec(spec)
spec.loader.exec_module(inventory)
# The C API of SQLite is a part of the SQLite report. The other clients have a report each.
SQLITE = 'sqlite-c'
CLIENTS = [key for key in inventory.SOURCES if key != SQLITE]
TAGS = {'sqlite': 'SQLite 3.50.4', **{key: inventory.SOURCES[key][1] for key in CLIENTS},
        'database-calls': 'C client tests'}
# Each part with a few words for the page.
SQLITE_PARTS = {
    'Ziran API': 'Functions of the SQLite module for apps',
    'SQL': 'Statements, expressions, functions and pragmas',
    'Extensions': 'Full-text search, spatial indexes, polygons and other virtual tables',
    'C API': 'Functions of sqlite3.h',
}


def sqlite():
    report = DATA / 'sqlite/results.json'
    suite = json.loads(report.read_bytes())
    if suite['reference'] != TAGS['sqlite'] or not suite['inputs']:
        raise ValueError('Missing SQLite measurement inputs or unexpected reference')
    for path, digest in suite['inputs'].items():
        source = (ROOT / path).resolve()
        if not source.is_relative_to(ROOT) or not source.is_file() or sha256(source.read_bytes()).hexdigest() != digest:
            site_evidence.changed(str(report.relative_to(ROOT)), f'Rerun SQLite coverage after changes to {path}')
    return suite


def sqlite_suite(sql, build, execution):
    """Join the SQL checks with the C API. A C function passes when it links and a test program calls it."""
    features = list(sql['features'])
    results = list(sql['results'])
    if {row['part'] for row in features} != SQLITE_PARTS.keys() - {'C API'}:
        raise ValueError('Unexpected parts in the SQLite measurement')
    passed = {row['id'] for row in features if row['status'] == 'pass'}
    if not sql['without_extensions'] or not sql['without_extensions'].keys() <= passed:
        raise ValueError('Invalid comparison with a SQLite library without extensions')
    calls = {row['name']: row['cases'] for row in execution['features'] if row['id'].startswith(SQLITE + '/')}
    evidence = {row['id']: row for suite in (build, execution) for row in suite['results']}
    for row in build['features']:
        cases = [*row['cases'], *calls.pop(row['name'])]
        status, reason = row['status'], row.get('reason')
        if status == 'pass' and cases == row['cases']:
            cases, status, reason = [], 'untested', 'It links, but no test program calls it.'
        feature = dict(row, part='C API', cases=cases, status=status)
        if reason:
            feature['reason'] = reason
        features.append(feature)
        results.extend(evidence[case] for case in cases)
    if calls:
        raise ValueError('The SQLite calls and the C API list differ')
    return dict(sql, features=features, results=results, source_sha256=build['source_sha256'],
                utc=min(sql['utc'][:10], build['utc'], execution['utc']))


def open_checks(suite):
    """List every failing and every untested check with its cause."""
    evidence = {row['id']: row['detail'] for row in suite['results']}
    sections = []
    for status, title in (('fail', 'Failing'), ('untested', 'Untested')):
        reasons = {}
        for row in suite['features']:
            if row['status'] == status:
                # A failure without a known cause shows the message of its test.
                reason = row.get('reason') or evidence[row['cases'][0]].rpartition(' | ')[2]
                reasons.setdefault((row['part'] + ' · ' + row['category'], reason), []).append(row['name'])
        rows = ''.join(f'<tr><th scope="row">{escape(group)}</th><td data-label="Checks">'
                       f'{", ".join(f"<code>{escape(name)}</code>" for name in names)}</td>'
                       f'<td data-label="Cause">{escape(reason)}</td></tr>'
                       for (group, reason), names in reasons.items())
        if rows:
            total = sum(map(len, reasons.values()))
            sections.append(f'<h2 id="{title.lower()}">{title} · {total:,}</h2><div class="table-wrap">'
                            '<table class="inventory"><thead><tr><th scope="col">Group</th><th scope="col">Checks</th>'
                            f'<th scope="col">Cause</th></tr></thead><tbody>{rows}</tbody></table></div>')
    names = [row['name'] for row in suite['features'] if row['id'] in suite['without_extensions']]
    sections.append(f'<h2 id="library">Which SQLite library an app uses</h2>'
                    '<p>On Linux an app uses the SQLite library of the computer. That library can be older or built '
                    'without some extensions. The results on this page come from the library that Ziran’s SQLite '
                    'module builds.</p>'
                    f'<details><summary>{len(names)} checks fail with a library without the optional extensions'
                    f'</summary><p>{", ".join(f"<code>{escape(name)}</code>" for name in names)}</p></details>')
    return '\n      '.join(sections) + '\n      '


# Classify public entry points by use while keeping upstream export lists intact.
# A function has exactly one primary group, with specific matches first.
CLIENT_GROUPS = {
    'sqlite-c': ('sqlite3_', {
        'Parameters': r'bind_|clear_bindings|transfer_bindings',
        'Result columns': r'column_|data_count|table_column_metadata',
        'Statements and queries': r'prepare|stmt_|step|reset$|finalize|exec|next_stmt|expanded_sql|normalized_sql|sql$|complete|get_table|free_table|expired',
        'Values': r'value_',
        'SQL functions and collations': r'result_|aggregate_|create_(?:window_|function|collation)|collation_|context_|user_data|overload_|(?:get|set)_auxdata',
        'Virtual tables': r'vtab_|declare_vtab|create_module|drop_modules|rtree_',
        'Strings and keywords': r'str|keyword_|v?snprintf|v?mprintf',
        'Connections': r'open|close|db_|busy_|interrupt|is_interrupted|limit|(?:get|set)_clientdata|set_authorizer',
        'Transactions and changes': r'changes|total_changes|(?:set_)?last_insert|txn_|get_autocommit|preupdate_|wal_|(?:commit|rollback|update)_hook|unlock_notify',
        'Storage and backups': r'backup_|blob_|snapshot_|(?:de)?serialize|vfs_|uri_|file|(?:create|free)_filename|database_file|win32_',
        'Memory and locking': r'malloc|realloc|msize|free$|memory_|mutex_|release_memory|(?:hard|soft)_heap',
        'Diagnostics': r'err|extended_|log|profile|trace|status|system_errno|progress_',
        'Extensions': r'.*extension',
    }),
    'postgresql': ('PQ', {
        'Connections': r'conn|finish|status|reset|ping|setdb|user|pass|host|port|socket|db$|tty|options|transactionStatus|backendPID|serverVersion|protocolVersion|parameterStatus',
        'Cancellation': r'.*[Cc]ancel',
        'Transport security': r'.*(?:SSL|ssl|gss|GSS|Password)',
        'Pipelines': r'.*[Pp]ipeline',
        'COPY': r'(?:get|put)(?:Copy|line|nbytes)|endcopy',
        'Queries and statements': r'exec|send|prepare|describe|close|fn$|flush|consumeInput|isBusy|[is].*nonblocking|set.*Mode',
        'Results and fields': r'result|resStatus|cmd|clear|copyResult|makeEmpty|setResult|setvalue|get(?:Result|isnull|value|length)|n(?:fields|tuples|params)|f(?:format|mod|name|number|size|table|type)|paramtype|binaryTuples|oid|print|displayTuples',
        'Encoding and escaping': r'escape|unescape|mblen|dsplen|.*[Ee]ncoding',
        'Diagnostics and events': r'error|trace|untrace|notifies|set(?:Notice|Trace|Error)|.*Event',
    }),
    'mysql': ('mysql_', {
        'Prepared statements': r'stmt_|bind_param',
        'Results and fields': r'result_metadata|fetch_|field_|row_|num_|data_seek|free_result|store_result|use_result|more_results|next_result|eof|affected_rows|insert_id',
        'Transactions': r'autocommit|commit|rollback|savepoint|release_savepoint',
        'Queries': r'(?:real_|send_)?query|read_query_result|list_',
        'Encoding and escaping': r'(?:real_)?escape_|hex_string|.*character_set',
        'Connections': r'real_connect|init$|close|change_user|select_db|reset_connection|ping|options|get_option|get_ssl_cipher|ssl_|.*ssl_session|session_|set_server_option',
        'Diagnostics': r'err|warning_|sqlstate|debug|dump_debug|info$|stat$',
        'Plugins and replication': r'.*plugin|binlog_',
    }),
    'duckdb': ('duckdb_', {
        'Arrow': r'.*arrow',
        'Appenders': r'append|destroy_appender',
        'Functions and extensions': r'.*(?:function|replacement_scan)|(?:bind|init)_(?:get|set|add)_',
        'Prepared statements': r'prepare|destroy_prepare|execute_prepared|bind_|clear_bindings|nparams|param|extract_statements|destroy_extracted',
        'Vectors and chunks': r'.*(?:vector|data_chunk)|validity_|string_t_|string_is_',
        'Logical types': r'(?:(?:create|destroy|register)_)?(?:logical|list|array|map|union|enum|struct|decimal)_type|enum_|get_type_id|get_value_type',
        'Connections and configuration': r'open|connect|disconnect|close|.*(?:config|cache)|library_version',
        'Execution and profiling': r'.*(?:pending|task|profiling|execution)|interrupt|query_progress',
        'Queries and results': r'query|result_|destroy_result|column_|row_|rows_|fetch_|stream_|value_|nullmask_|table_description',
        'Date and time': r'(?:is_finite_|from_|to_|create_|get_)(?:date|time|interval)',
        'Numeric conversions': r'.*_to_(?:double|decimal|u?hugeint)|decimal_',
        'Values': r'create_|get_|destroy_value|is_null_value',
    }),
}


def client_group(key, name, export):
    # The documentation of MariaDB has groups of its own.
    if key not in CLIENT_GROUPS:
        return export
    prefix, groups = CLIENT_GROUPS[key]
    if not name.startswith(prefix) or export in ('Nonblocking API', 'Undocumented exports'):
        return export
    symbol = name[len(prefix):]
    return next((group for group, pattern in groups.items() if re.match(pattern, symbol)), 'General utilities')


def client_suite(key, row, client, url):
    names = {name for name, _ in row['functions']}
    if client['sha256'] != row['sha256'] or names != client['functions'].keys():
        raise ValueError(f'Stale client evidence for {key}')
    header = client['header']
    diagnostic = client['diagnostic']
    if diagnostic and diagnostic != f'client.c:1: cannot find included file {header}':
        raise ValueError(f'Unexpected header failure for {key}')
    includes = ', '.join(f'<{name}>' for name in client['headers'])
    features, results = [], []
    for name, export in row['functions']:
        group = client_group(key, name, export)
        case = client['functions'][name]
        status, reason = case['status'], case['reason']
        excluded = inventory.NOT_APPLICABLE.get(key, {}).get(name)
        if excluded or status == 'untested':
            if (status, reason) != ('untested', excluded):
                raise ValueError(f'Rerun client.py after changes to the exclusions for {name}')
            features.append(dict(id=name, name=name + '()', url=url, category=group, cases=[], status=status,
                                 reason=excluded))
            continue
        if (status != ('fail' if reason else 'pass') or
                bool(diagnostic) != (reason == 'missing-header')):
            raise ValueError(f'Inconsistent build result for {name}')
        case_id = 'zx-' + name
        features.append(dict(id=name, name=name + '()', url=url, category=group, cases=[case_id], status=status))
        detail = diagnostic or reason or f'An app that includes {includes} and uses {name}() compiles and links.'
        results.append(dict(id=case_id, status=status, detail=detail))
    return dict(features=features, results=results, utc=client['utc'], source_sha256=row['sha256'])


def execution_suite(data, clients, snapshot):
    if snapshot.get('inputs') != inventory.call_inputs(ROOT):
        raise ValueError('Rerun database calls.py after changes to client inputs')
    if data.keys() != snapshot['clients'].keys():
        raise ValueError('Missing database execution inventory')
    features, results = [], []
    for key, tests in snapshot['clients'].items():
        title, _, path, _ = inventory.SOURCES[key]
        supported = {name for name, entry in clients[key]['functions'].items() if entry['status'] == 'pass'}
        cases = {name: [] for name, _ in data[key]['functions']}
        module, fixtures = inventory.FIXTURES[key]
        expected = {f'modules/{module}/tests/{name}.c' for name in fixtures}
        if tests.keys() != expected:
            raise ValueError(f'Unexpected execution fixtures for {title}')
        for fixture, trace in tests.items():
            source = (ROOT / fixture).resolve()
            if (not source.is_relative_to(ROOT / 'modules') or not source.is_file() or
                    sha256(source.read_bytes()).hexdigest() != trace['sha256']):
                raise ValueError(f'Rerun database calls.py after changes to {fixture}')
            if not trace['calls'] or not set(trace['calls']) <= supported:
                raise ValueError(f'Invalid execution evidence for {fixture}')
            for name in trace['calls']:
                case = f'{key}/{source.stem}/{name}'
                cases[name].append(case)
                detail = f'The test program {fixture} called {name}() in a .zx app and finished without errors.'
                if trace['native']:
                    detail += (' The same program printed the same text with '
                               + ('the client built for this computer.' if module == 'mysql'
                                  else 'the original C library.'))
                if fixture == 'modules/duckdb/tests/result_errors.c':
                    detail = (f'The test program {fixture} checked {name}() in a .zx app for rejected, '
                              'interrupted or destroyed results. '
                              'The other DuckDB programs read successful queries.')
                results.append(dict(id=case, status='pass', detail=detail))
        owner, repo, rest = path.split('/', 2)
        url = f'https://github.com/{owner}/{repo}/blob/{rest}'
        for name, ids in cases.items():
            feature = dict(id=f'{key}/{name}', name=name + '()', url=url, category=title,
                           cases=ids, status='pass' if ids else 'untested')
            excluded = inventory.NOT_APPLICABLE.get(key, {})
            if name in excluded:
                feature['reason'] = excluded[name]
            features.append(feature)
    return dict(features=features, results=results, utc=snapshot['utc'])


def exclusions(keys):
    """List the functions that have nothing to run here, grouped by reason."""
    reasons = {}
    for key in keys:
        for name, reason in inventory.NOT_APPLICABLE.get(key, {}).items():
            reasons.setdefault((inventory.SOURCES[key][0], reason), []).append(name)
    if not reasons:
        return ''
    rows = ''.join(f'<tr><th scope="row">{escape(title)}</th><td data-label="Functions">'
                   f'{", ".join(f"<code>{escape(name)}</code>" for name in names)}</td>'
                   f'<td data-label="Reason">{escape(reason)}</td></tr>'
                   for (title, reason), names in reasons.items())
    return ('<h2>Untested because they cannot apply</h2><div class="table-wrap"><table class="inventory"><thead><tr>'
            '<th scope="col">Library</th><th scope="col">Functions</th><th scope="col">Reason</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>\n      ')


def publish_sqlite(site, catalog, suite):
    counts = Counter(row['part'] for row in suite['features'])
    parts = ''.join(f'<li><strong>{escape(part)}</strong> · {counts[part]:,} checks · {escape(text)}</li>'
                    for part, text in SQLITE_PARTS.items())
    site_assembly.report(site, catalog, 'sqlite', suite, 'Databases', 'SQLite',
        'SQL, full-text search, spatial indexes and the C API', suite['url'],
        'Each check counts once. The SQL checks run a statement from an app and compare its result. '
        'A C function passes when an app can link it and a test program calls it without errors. '
        'A pass covers the example shown with the check. Tested on Linux.',
        'python3 -B modules/sqlite/build-linux.py\npython3 -B tests/coverage/databases/sqlite/run.py\n'
        'python3 -B tests/coverage/databases/client.py\npython3 -B tests/coverage/databases/calls.py\n'
        'python3 -B website/scripts/site_databases.py',
        related=[('C example', 'https://git.waozi.xyz/ziran/sqlite/src/branch/master/tests/statement.c')],
        intro=f'<ul>{parts}</ul>', details=open_checks(suite),
        aliases=['sqlite-extensions-features', 'sqlite-c-features'])


def refresh(site, catalog):
    data = json.loads((DATA / 'inventory.json').read_bytes())
    clients = json.loads((DATA / 'client.json').read_bytes())
    if data.keys() != inventory.SOURCES.keys() or clients.keys() != data.keys():
        raise ValueError('Database inventory mismatch')
    # Verify all evidence before writing pages, so stale inputs cannot leave
    # new build scores alongside old client results.
    calls = json.loads((DATA / 'calls.json').read_bytes())
    execution = execution_suite(data, clients, calls)
    site_assembly.validate(execution)
    builds = []
    for key, (title, release, path, digest) in inventory.SOURCES.items():
        row = data[key]
        if row['sha256'] != digest:
            raise ValueError(f'Unexpected source for {key}')
        owner, repo, rest = path.split('/', 2)
        url = f'https://github.com/{owner}/{repo}/blob/{rest}'
        client = clients[key]
        if key == SQLITE:
            functions = client_suite(key, row, client, 'https://sqlite.org/c3ref/funclist.html')
            builds.append(('SQLite', '/coverage/sqlite'))
            publish_sqlite(site, catalog, sqlite_suite(sqlite(), functions, execution))
            continue
        suite = client_suite(key, row, client, url)
        note = (f'These checks show whether an app can include <{client["header"]}> and link each function in the '
                f'list of {release}. They do not run the functions or check their parameters. Tested on Linux.')
        if inventory.FIXTURES[key][0] == 'mysql':
            note += ' The functions belong to Ziran’s own client, not to a library of MySQL or MariaDB.'
        if client['diagnostic']:
            note += (f' The SDK could not find <{client["header"]}>. All {len(row["functions"])} entries fail '
                     'this shared prerequisite. Individual symbols remain untested.')
        builds.append((title, '/coverage/' + key))
        observed = sum(f['status'] == 'pass' for f in execution['features'] if f['category'] == title)
        query = urlencode({'category': title})
        related = [(f'{observed} of {len(row["functions"])} called by test programs',
                    f'/coverage/database-calls?{query}#database-calls-features')]
        site_assembly.report(site, catalog, key, suite, 'Databases', title, 'C functions that compile and link', url, note,
            'python3 tests/coverage/databases/inventory.py\npython3 tests/coverage/databases/client.py\n'
            'python3 -B modules/sqlite/build-linux.py\npython3 -B modules/duckdb/build-linux.py\n'
            'python3 -B modules/libpq/build-linux.py --server\npython3 -B modules/mysql/tests/download.py\n'
            'python3 -B tests/coverage/databases/calls.py\n'
            'python3 -B website/scripts/site_databases.py', related=related, details=exclusions([key]))

    site_assembly.report(site, catalog, 'database-calls', execution, 'Databases', 'Database client calls',
        'C functions called by test programs', 'https://git.waozi.xyz/ziran/ziran/src/branch/master/tests/coverage/databases',
        'SQLite programs use the library that Ziran’s SQLite module builds. '
        'One DuckDB program checks errors and cleanup. The others run queries. '
        'PostgreSQL programs use a private server with TLS and Kerberos. '
        'MySQL and MariaDB programs use Ziran’s own client and private servers with TLS. '
        'A pass means a test client directly called this function and exited successfully. '
        'Functions without a recorded call are untested here, including unavailable functions. '
        'The table below names the functions that cannot apply to this library or to Ziran, with the reason. '
        'See the report of each database for functions that do not link. Tested on Linux. '
        'These tests do not show full API or server compatibility.',
        'python3 -B modules/sqlite/build-linux.py\npython3 -B modules/duckdb/build-linux.py\n'
        'python3 -B modules/libpq/build-linux.py --server\npython3 -B modules/mysql/tests/download.py\n'
        'python3 -B tests/coverage/databases/client.py\npython3 -B tests/coverage/databases/calls.py\n'
        'python3 -B website/scripts/site_databases.py', related=builds, details=exclusions(inventory.SOURCES))


if __name__ == '__main__':
    import site_reports as site
    cards = site.saved_cards()
    refresh(site, cards)
    site.format_catalog(cards, list(TAGS))
