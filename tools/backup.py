#!/usr/bin/env python3
"""Nightly backup of the Trekker database (Supabase).

  SB_KEY=<secret key> python3 tools/backup.py OUT.json.gz     save every table below
  python3 tools/backup.py --show FILE.json.gz                  what is inside (tables, row counts)
  python3 tools/backup.py --check FILE.json.gz                 restore test: fails if a table is missing or empty
  python3 tools/backup.py --export FILE.json.gz DIR            one JSON file per table (to put data back)

2026-12-12: the backup used to save only the "docs" table. Places (places), the review list and approvals
(review_rows), the waitlist, trend links and app events moved to their own tables, so they are saved too.
Every table is counted on the server first and the backup fails (exit 2, red run, e-mail) when a table can't be
read or comes back short, after still writing what it could read. The workflow encrypts the file before it is
stored, because private rows include user and business details.
"""
import gzip, json, os, sys, urllib.request, urllib.error, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cfg = json.load(open(os.path.join(ROOT, 'tools', 'sb-config.json')))

# table -> (columns in order, order by).  Must be readable by the secret key (role service_role).
TABLES = {
    'docs':        ('path,coll,data,updated_at', 'path'),
    'places':      ('*', 'id'),
    'review_rows': ('*', 'k,id'),
    'waitlist':    ('*', 'id'),
    'trend_links': ('*', 'id'),
    'events':      ('*', 'id'),
}
# a restore test fails if these come back below this many rows (guards against an empty or broken backup)
MIN_ROWS = {'docs': 1, 'places': 1000, 'review_rows': 100}


def tables_of(d):
    t = dict(d.get('tables') or {})
    if 'docs' not in t and 'rows' in d: t['docs'] = d['rows']   # backups made before 2026-12-12
    return t


if sys.argv[1:2] in (['--show'], ['--check'], ['--export']):
    d = json.load(gzip.open(sys.argv[2]))
    t = tables_of(d)
    print('saved at', d['saved_at'], '| full' if d['full'] else '| public rows only')
    for name, rows in t.items():
        want = (d.get('counts') or {}).get(name)
        print(f"  {name:<12} {len(rows):>7} rows" + (f"  (server had {want})" if want is not None else ''))
    for name, err in (d.get('errors') or {}).items(): print(f"  {name:<12} NOT SAVED: {err}")
    if sys.argv[1] == '--show' and 'docs' in t:
        for r in t['docs']: print(f"    docs/{r['path']:<36} {len(json.dumps(r['data'])) // 1024:>6} KB  {r['updated_at']}")
    if sys.argv[1] == '--check':
        bad = [f'{n}: {e}' for n, e in (d.get('errors') or {}).items()]
        bad += [f'{n} missing' for n in TABLES if d['full'] and n not in t and n not in (d.get('errors') or {})]
        bad += [f'{n} has {len(t.get(n, []))} rows, expected at least {m}' for n, m in MIN_ROWS.items() if d['full'] and len(t.get(n, [])) < m]
        bad += [f'{n} has {len(t[n])} rows but the server had {c}' for n, c in (d.get('counts') or {}).items() if n in t and len(t[n]) < c]
        if bad: sys.exit('restore check FAILED:\n  ' + '\n  '.join(bad))
        print('restore check OK')
    if sys.argv[1] == '--export':
        os.makedirs(sys.argv[3], exist_ok=True)
        for name, rows in t.items():
            with open(os.path.join(sys.argv[3], name + '.json'), 'w', encoding='utf8') as f: json.dump(rows, f, ensure_ascii=False)
        print('exported to', sys.argv[3])
    sys.exit()

out = sys.argv[1]
key = os.environ.get('SB_KEY') or cfg['key']
full = bool(os.environ.get('SB_KEY'))
H = {'apikey': key, 'Accept': 'application/json'}
if key.startswith('eyJ'): H['Authorization'] = 'Bearer ' + key   # old-style service_role key


def get(url, extra=None):
    req = urllib.request.Request(url, headers={**H, **(extra or {})})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r), r.headers.get('Content-Range', '')


def read_table(name, cols, order):
    _, cr = get(f"{cfg['url']}/rest/v1/{name}?select={cols}&limit=1", {'Prefer': 'count=exact'})
    total = int(cr.rsplit('/', 1)[1]) if '/' in cr and cr.rsplit('/', 1)[1].isdigit() else None
    rows, step = [], 1000
    while True:
        page, _ = get(f"{cfg['url']}/rest/v1/{name}?select={cols}&order={order}&limit={step}&offset={len(rows)}")
        rows += page
        if len(page) < step: break
    return rows, total


tables, counts, errors = {}, {}, {}
for name, (cols, order) in TABLES.items():
    if not full and name != 'docs' and name != 'places': continue   # without the secret key only public tables can be read
    try:
        rows, total = read_table(name, cols, order)
        tables[name] = rows
        if total is not None: counts[name] = total
        print(f'backup: {name:<12} {len(rows):>7} rows' + (f' (server {total})' if total is not None else ''))
    except urllib.error.HTTPError as e:
        errors[name] = f'Supabase said {e.code}: ' + e.read()[:200].decode('utf8', 'replace')
        print(f'backup: {name:<12} FAILED {errors[name]}')
    except Exception as e:
        errors[name] = repr(e)[:200]
        print(f'backup: {name:<12} FAILED {errors[name]}')

docs = tables.get('docs', [])
if full and docs and not any(not r['path'].startswith('pub/') for r in docs):
    errors['docs'] = 'the secret key only returned public rows, check SB_KEY'
doc = {'saved_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'full': full,
       'rows': docs, 'tables': tables, 'counts': counts, 'errors': errors}
if tables:
    with gzip.open(out, 'wt', encoding='utf8') as f: json.dump(doc, f, ensure_ascii=False)
    print('backup:', sum(map(len, tables.values())), 'rows in', len(tables), 'tables', '(full)' if full else '(public only)', os.path.getsize(out) // 1024, 'KB')
if errors or not tables:
    print('::error::Backup incomplete: ' + '; '.join(f'{n}: {e}' for n, e in errors.items()) if errors else '::error::Backup got nothing')
    sys.exit(2)
