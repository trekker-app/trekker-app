#!/usr/bin/env python3
"""2026-12-08 (Ahmed «كم مكان ضاع»): every row of every World inbox file vs live places + review list + approved + rejected.
Writes /tmp/missing.json (rows not found anywhere) and prints counts per country. Read-only on the database."""
import json, os, re, sys, unicodedata, urllib.request, glob
import openpyxl
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cfg = json.load(open(os.path.join(ROOT, 'tools', 'sb-config.json')))
KEY = os.environ['SB_KEY']; H = {'apikey': KEY, 'Accept': 'application/json'}
if KEY.startswith('eyJ'): H['Authorization'] = 'Bearer ' + KEY
PUB = {'apikey': cfg['key'], 'Authorization': 'Bearer ' + cfg['key'], 'Accept': 'application/json'}
def get(path, h):
    out, off = [], 0
    while True:
        with urllib.request.urlopen(urllib.request.Request(f"{cfg['url']}/rest/v1/{path}&limit=1000&offset={off}", headers=h), timeout=120) as r: page = json.load(r)
        out += page
        if len(page) < 1000: return out
        off += 1000
def K(s):
    s = str(s or '').replace('İ', 'I').replace('ı', 'i'); s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not (0x300 <= ord(c) <= 0x36f)).lower()
    return re.sub(r'[^a-z0-9ء-ي]+', '', s)
keys = set()
for r in get('places?select=id,en:data->>en,n:data->>n&order=id', PUB):
    keys.add(r['id'].split('_', 2)[-1][:40]);
    for x in (r['en'], r['n']):
        if K(x): keys.add(K(x)[:40])
for r in get('review_rows?select=k,id&order=k,id', H):
    i = r['id'][3:] if r['id'].startswith('rv_') else r['id']
    keys.add(i.split('_', 2)[-1][:40])
idx = json.load(open(os.path.join(ROOT, 'admin', 'inbox', 'index.json')))['files']
miss, tot, per = [], 0, {}
for f in idx:
    p = os.path.join(ROOT, 'admin', 'inbox', f['path'])
    if not p.endswith('.xlsx') or not os.path.exists(p): continue
    try: wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    except Exception as e: print('BADFILE', f['path'], e); continue
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True)); hi = next((i for i, r in enumerate(rows) if any(re.search(r'place\s*name|^name$|اسم المكان', str(c or '').strip(), re.I) for c in r)), -1)
        if hi < 0: continue
        hdr = [str(c or '').strip() for c in rows[hi]]
        cN = next((i for i, c in enumerate(hdr) if re.search(r'name.*english|english name', c, re.I)), next((i for i, c in enumerate(hdr) if re.search(r'place\s*name|^name$', c, re.I)), 0))
        cA = next((i for i, c in enumerate(hdr) if re.search(r'name.*\(?arab|arabic name|بالعربي', c, re.I)), -1)
        for r in rows[hi + 1:]:
            nm = str(r[cN] or '').strip() if cN < len(r) else ''
            if not nm: continue
            tot += 1; ka = K(r[cA])[:40] if cA >= 0 and cA < len(r) else ''
            if K(nm)[:40] in keys or (ka and ka in keys): continue
            miss.append({'country': f.get('country'), 'file': f['path'], 'date': f.get('date'), 'name': nm})
            per[f.get('country')] = per.get(f.get('country'), 0) + 1
print('rows in all inbox files', tot, '| not found anywhere', len(miss))
for c, n in sorted(per.items(), key=lambda x: -x[1]): print('MISS', c, n)
for m in miss[:300]: print('ROW', m['date'], m['country'], '|', m['name'], '|', m['file'])
json.dump(miss, open('/tmp/missing.json', 'w'), ensure_ascii=False)
