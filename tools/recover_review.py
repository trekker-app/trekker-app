#!/usr/bin/env python3
"""2026-12-08 (Ahmed «هذا انا موافق عليه اليوم ليش تكرر؟»): read-only check of the Review decisions in review_rows
against the live places table. Prints counts and the ids/names of decided places that did not stick (names and ids only)."""
import json, os, sys, urllib.request
from collections import Counter
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cfg = json.load(open(os.path.join(ROOT, 'tools', 'sb-config.json')))
KEY = os.environ['SB_KEY']
H = {'apikey': KEY, 'Accept': 'application/json'}
if KEY.startswith('eyJ'): H['Authorization'] = 'Bearer ' + KEY
PUB = {'apikey': cfg['key'], 'Authorization': 'Bearer ' + cfg['key'], 'Accept': 'application/json'}
def get(path, h):
    out, off = [], 0
    while True:
        with urllib.request.urlopen(urllib.request.Request(f"{cfg['url']}/rest/v1/{path}&limit=1000&offset={off}", headers=h), timeout=120) as r:
            page = json.load(r)
        out += page
        if len(page) < 1000: return out
        off += 1000
rows = get('review_rows?select=k,id,v,del,updated_at&order=k,id', H)
live = {r['id']: r for r in get('places?select=id,del,updated_at&order=id', PUB)}
print('rows', len(rows), Counter((r['k'], r['del']) for r in rows))
R = {}
for r in rows: R.setdefault(r['id'], {})[r['k']] = r
def nm(r):
    v = r.get('v') or {}
    p = v.get('p') if isinstance(v, dict) else None
    a = (v.get('app') if isinstance(v, dict) else None) or {}
    return (p or {}).get('en') or a.get('en') or (p or {}).get('n') or a.get('n') or ''
ok_not_live = [i for i, d in R.items() if 'ok' in d and not d['ok']['del'] and not (i in live and not live[i]['del'])]
ok_del_today = [i for i, d in R.items() if 'ok' in d and d['ok']['del'] and d['ok']['updated_at'] >= '2026-12-08']
no_del_today = [i for i, d in R.items() if 'no' in d and d['no']['del'] and d['no']['updated_at'] >= '2026-12-08']
pend_decided = [i for i, d in R.items() if 'imp' in d and not d['imp']['del'] and any(k in d and not d[k]['del'] for k in ('ok', 'no'))]
pend = [i for i, d in R.items() if 'imp' in d and not d['imp']['del']]
print('pending now', len(pend))
print('approved but NOT in the app:', len(ok_not_live))
print('approval removed today (del):', len(ok_del_today))
print('rejection removed today (del):', len(no_del_today))
print('still pending though decided:', len(pend_decided))
print('ok rows updated per hour today:', sorted(Counter(d['ok']['updated_at'][:13] for d in R.values() if 'ok' in d and d['ok']['updated_at'] >= '2026-12-08').items()))
for lab, L in (('OKNOTLIVE', ok_not_live), ('OKDEL', ok_del_today), ('NODEL', no_del_today)):
    for i in L[:400]:
        d = R[i]; k = 'ok' if 'ok' in d else 'no'
        print(lab, i, '|', nm(d[k]) or nm(d.get('imp', {})), '|', d[k]['updated_at'][:16], '| rejected-row' if 'no' in d and not d['no']['del'] else '| NO-reject-row', ('| place deleted ' + live[i]['updated_at'][:16]) if i in live and live[i]['del'] else '')
for i in R:
    if 'jungfern' in i.lower(): print('JUNG', i, {k: (v['del'], v['updated_at'][:16]) for k, v in R[i].items()})
# approvals of the last 2 hours and whether each is in the app
import datetime
since = (datetime.datetime.utcnow() - datetime.timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M')
rec = [(d['ok']['updated_at'], i) for i, d in R.items() if 'ok' in d and not d['ok']['del'] and d['ok']['updated_at'] >= since]
inapp = [i for t, i in rec if i in live and not live[i]['del']]
print('RECENT approvals since', since, ':', len(rec), '| in app:', len(inapp))
for t, i in sorted(rec):
    if i not in inapp: print('RECENT-NOT-IN-APP', t[:16], i, nm(R[i]['ok']))
tz = sorted((d.get('imp') or d.get('ok') or d.get('no'))['updated_at'][:16] + ' ' + ','.join(k + ('-del' if v['del'] else '') for k, v in d.items()) + ' ' + i for i, d in R.items() if '_tz_' in i)
print('TZ', len(tz)); [print('TZ', x) for x in tz[-40:]]
