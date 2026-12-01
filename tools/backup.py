#!/usr/bin/env python3
"""Nightly backup of the Supabase "docs" table (everything the admin saves + what the app reads).

  SB_KEY=<secret key> python3 tools/backup.py OUT.json.gz

With the Supabase secret key every row is saved. Without it (SB_KEY empty) only the public rows (pub/...)
can be read, so the backup holds just the published places. The workflow encrypts the file before it is
stored, because private rows include business and user details.
Restore one document: python3 tools/backup.py --show FILE.json.gz  (lists paths, sizes, dates)
"""
import gzip, json, os, sys, urllib.request, urllib.error, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cfg = json.load(open(os.path.join(ROOT, 'tools', 'sb-config.json')))

if sys.argv[1:2] == ['--show']:
    d = json.load(gzip.open(sys.argv[2]))
    print('saved at', d['saved_at'], '| rows', len(d['rows']), '| full' if d['full'] else '| public rows only')
    for r in d['rows']:
        print(f"{r['path']:<40} {len(json.dumps(r['data'])) // 1024:>6} KB  {r['updated_at']}")
    sys.exit()

out = sys.argv[1]
key = os.environ.get('SB_KEY') or cfg['key']
full = bool(os.environ.get('SB_KEY'))
H = {'apikey': key, 'Accept': 'application/json'}
if key.startswith('eyJ'): H['Authorization'] = 'Bearer ' + key   # old-style service_role key

rows, step = [], 200
while True:
    url = f"{cfg['url']}/rest/v1/docs?select=path,coll,data,updated_at&order=path&limit={step}&offset={len(rows)}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=120) as r:
            page = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f'backup: Supabase said {e.code}: {e.read()[:300].decode("utf8", "replace")}')
    rows += page
    if len(page) < step: break

if not rows: sys.exit('backup: no rows came back, check the key')
if full and not any(not r['path'].startswith('pub/') for r in rows):
    sys.exit('backup: the secret key only returned public rows, check SB_KEY')
doc = {'saved_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'full': full, 'rows': rows}
with gzip.open(out, 'wt', encoding='utf8') as f: json.dump(doc, f, ensure_ascii=False)
print('backup:', len(rows), 'rows', '(full)' if full else '(public rows only)', os.path.getsize(out) // 1024, 'KB')
