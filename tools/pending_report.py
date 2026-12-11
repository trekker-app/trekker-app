#!/usr/bin/env python3
"""2026-12-11 (Ahmed «شوف اللي بأنتظار المراجعه»): read-only dump of the places still waiting for review (review_rows k=imp) minus approved/rejected.
Prints a compact JSON list so a Claude session can check pins and doubts."""
import json, os, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cfg = json.load(open(os.path.join(ROOT, 'tools', 'sb-config.json')))
KEY = os.environ['SB_KEY']; H = {'apikey': KEY, 'Accept': 'application/json'}
if KEY.startswith('eyJ'): H['Authorization'] = 'Bearer ' + KEY
def get(path):
    out, off = [], 0
    while True:
        with urllib.request.urlopen(urllib.request.Request(f"{cfg['url']}/rest/v1/{path}&limit=1000&offset={off}", headers=H), timeout=120) as r: page = json.load(r)
        out += page
        if len(page) < 1000: return out
        off += 1000
rows = get('review_rows?select=k,id,v,del&k=in.(imp,ok,no)&order=k,id')
done = set()
for r in rows:
    if r['k'] in ('ok', 'no') and not r.get('del'): done.add(r['id'].replace('rv_', '', 1))
from collections import Counter
print('KINDS', Counter((r['k'], bool(r.get('del'))) for r in rows))
print('IMPFILES', Counter((r.get('v') or {}).get('imp') for r in rows if r['k']=='imp' and not r.get('del')).most_common(40))
T=[r for r in rows if r['k']=='imp' and '2026-12-1' in str((r.get('v') or {}).get('imp'))]
print('RECENT', Counter(((r.get('v') or {}).get('imp'), bool(r.get('del')), ((r.get('v') or {}).get('pid') in done)) for r in T))
okids=[r['id'] for r in rows if r['k']=='ok'][:5]; print('OKIDS', okids, 'IMPIDS', [(r['id'],(r.get('v') or {}).get('pid')) for r in T[:5]])
out = []
for r in rows:
    if r['k'] != 'imp' or r.get('del'): continue
    v = r.get('v') or {}; a = v.get('app') or {}; f = v.get('f') or {}
    if (v.get('pid') or a.get('id')) in done: continue
    out.append({'id': v.get('id') or r['id'], 'pid': v.get('pid'), 'file': v.get('imp'), 'cc': a.get('cc'), 'n': a.get('n'), 'en': a.get('en'), 'nl': a.get('nl'),
                'city': a.get('city'), 'cityEn': a.get('cityEn'), 'area': a.get('mln'), 'cat': a.get('cat'), 'ml': a.get('ml'), 'q': a.get('q'), 'gv': a.get('gv'),
                'note': (f.get('note') or [''])[0]})
print('PENDING', len(out))
print('BEGINJSON'); print(json.dumps(out, ensure_ascii=False)); print('ENDJSON')
