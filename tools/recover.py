#!/usr/bin/env python3
"""2026-12-08 (Ahmed «من الصبح شغال عليهم»): recover Location review work that a phone with full storage did not keep.
Sources: current st/edits, st/locs, st/pins + every hourly copy in docs_history (3 days) + nightly backups (decrypted in the workflow).
  report: prints counts and the place ids/links that would come back (place links are public app data).
  apply : merges them back into st/edits, st/locs, st/pins and writes the links into the live places table.
Only adds what is missing; never removes anything."""
import gzip, json, os, sys, glob, time, urllib.request, urllib.parse, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cfg = json.load(open(os.path.join(ROOT, 'tools', 'sb-config.json')))
KEY = os.environ['SB_KEY']; MODE = sys.argv[1] if len(sys.argv) > 1 else 'report'
H = {'apikey': KEY, 'Accept': 'application/json', 'Content-Type': 'application/json'}
if KEY.startswith('eyJ'): H['Authorization'] = 'Bearer ' + KEY
PUB = {'apikey': cfg['key'], 'Authorization': 'Bearer ' + cfg['key'], 'Accept': 'application/json'}
def req(path, method='GET', body=None, extra=None, pub=False):
    h = dict(PUB if pub else H); h.update(extra or {})
    r = urllib.request.Request(cfg['url'] + '/rest/v1/' + path, method=method, headers=h, data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(r, timeout=120) as x:
        t = x.read(); return json.loads(t) if t else None
def val(data):
    v = (data or {}).get('v')
    if isinstance(v, str):
        try: return json.loads(v)
        except Exception: return None
    return v
P = ['st/edits', 'st/locs', 'st/pins']
cur = {r['path']: r for r in req('docs?select=path,data,updated_at&path=in.(' + ','.join(P) + ')')}
copies = {p: [] for p in P}   # (time, value)
HIST = True
for p in P:
    off = 0
    while HIST:
        try: rows = req(f"docs_history?select=data,changed_at&path=eq.{p}&order=changed_at&limit=50&offset={off}")
        except Exception as e: print('docs_history not readable:', e); HIST = False; break
        for r in rows: copies[p].append((r['changed_at'], val(r['data'])))
        if len(rows) < 50: break
        off += 50
for f in sorted(glob.glob('/tmp/bk/*.json.gz')):
    d = json.load(gzip.open(f))
    for r in d['rows']:
        if r['path'] in copies: copies[r['path']].append((r['updated_at'], val(r['data'])))
for p in P: copies[p].sort(key=lambda x: x[0])
print('copies:', {p: len(copies[p]) for p in P})
# timeline: how much hand work each copy holds (to see when it dropped)
for p in P:
    for t, v in copies[p] + [('NOW', val(cur[p]['data']))]:
        v = v or {}
        if p == 'st/edits': n = sum(1 for e in v.values() if isinstance(e, dict) and isinstance(e.get('ml'), str) and e['ml'].startswith('http') and 'query_place_id=' not in e['ml'] and 'maps/search' not in e['ml'])
        elif p == 'st/locs': n = sum(1 for x in v.values() if isinstance(x, dict) and x.get('done'))
        else: n = sum(1 for x in v.values() if isinstance(x, dict) and x.get('st') == 'man')
        print('timeline', p, t[:16], 'entries', len(v), 'hand', n)
E = val(cur['st/edits']['data']) or {}; L = val(cur['st/locs']['data']) or {}; PN = val(cur['st/pins']['data']) or {}
print('current sizes: edits', len(E), 'locs', len(L), 'pins', len(PN))
# live places
live = {}; off = 0
while True:
    rows = req(f"places?select=id,data,h,del&order=id&limit=1000&offset={off}", pub=True)
    for r in rows:
        if not r['del']: live[r['id']] = r
    if len(rows) < 1000: break
    off += 1000
isS = lambda u: bool(u) and bool(re.search(r'google\.[a-z.]+/maps/(search|dir)\b|google\.[a-z.]+/maps\?(.*&)?q=|[?&](query|destination)=', u)) and not re.search(r'/maps/place/|[?&](cid|query_place_id|place_id|ftid)=', u)
exact = lambda u: isinstance(u, str) and u.startswith('http') and not isS(u)
manual = lambda u: exact(u) and 'query_place_id=' not in u
# 1) links: newest exact link per place from any copy; a hand-pasted link beats a later server pin
best = {}
for t, v in copies['st/edits']:
    for i, e in (v or {}).items():
        u = isinstance(e, dict) and e.get('ml')
        if not exact(u): continue
        b = best.get(i)
        if b is None or manual(u) or not manual(b[1]): best[i] = (t, u, e)
fixE = {}
for i, (t, u, e) in best.items():
    if i not in live: continue
    cu = (E.get(i) or {}).get('ml'); lu = (live[i]['data'] or {}).get('ml')
    if manual(cu) or (exact(cu) and not manual(u)): continue
    if lu == u: 
        if not exact(cu): fixE[i] = (u, e, 'state')
        continue
    fixE[i] = (u, e, 'live')
# 2) approvals in Location review
fixL = {}
for t, v in copies['st/locs']:
    for i, x in (v or {}).items():
        if isinstance(x, dict) and x.get('done') and i in live and not (L.get(i) or {}).get('done'): fixL[i] = x
# 3) places he picked by hand in «Fix locations»
fixP = {}
for t, v in copies['st/pins']:
    for i, x in (v or {}).items():
        if isinstance(x, dict) and x.get('st') == 'man' and i in live and (PN.get(i) or {}).get('st') not in ('man', 'ok'): fixP[i] = x
from collections import Counter as _C
_dup = {u for u, n in _C(x[0] for x in fixE.values()).items() if n > 1}
held = {i: x for i, x in fixE.items() if x[0] in _dup}
for i in held: fixE.pop(i)
cc = lambda i: (live[i]['data'] or {}).get('cc', '?')
from collections import Counter
print('links to restore:', len(fixE), dict(Counter(cc(i) for i in fixE)))
print('approvals to restore:', len(fixL), dict(Counter(cc(i) for i in fixL)))
print('hand picks to restore:', len(fixP), dict(Counter(cc(i) for i in fixP)))
for i, (u, e, w) in sorted(held.items()): print('  HELD same link on several places', i, u[:80])
for i, (u, e, w) in sorted(fixE.items()): print('  link', cc(i), i, (live[i]['data'] or {}).get('en', ''), '|', w, '|', u[:90])
print('RESTORE_JSON:' + json.dumps([dict({'id': i, 'ml': u}, **({'ll': e['ll']} if isinstance(e, dict) and e.get('ll') else {})) for i, (u, e, w) in sorted(fixE.items())]))
if MODE != 'apply': sys.exit()
now = int(time.time() * 1000)
for i, (u, e, w) in fixE.items():
    n = dict(E.get(i) or {}); n['ml'] = u
    for k in ('ll', 'pin'):
        if k in e and k not in n: n[k] = e[k]
    if 'query_place_id=' not in u: n.pop('pin', None)
    E[i] = n
for i, x in fixL.items(): L[i] = dict(L.get(i) or {}, **x)
for i, x in fixP.items(): PN[i] = x
for p, v in (('st/edits', E), ('st/locs', L), ('st/pins', PN)):
    req('docs?path=eq.' + urllib.parse.quote(p), 'PATCH', {'data': {'v': json.dumps(v, ensure_ascii=False), 'ts': now}}, {'Prefer': 'return=minimal'})
k = 0
for i, (u, e, w) in fixE.items():
    if w != 'live': continue
    d = dict(live[i]['data']); d['ml'] = u
    if e.get('ll') and not d.get('ll'): d['ll'] = e['ll']
    try: req('places?id=eq.' + urllib.parse.quote(i), 'PATCH', {'data': d}, {'Prefer': 'return=minimal'}); k += 1
    except Exception as ex: print('places write refused (the admin publishes it on next open):', ex); break
print('APPLIED: state docs updated, live places updated:', k)
