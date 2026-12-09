"""Fetch Wikidata/Wikimedia data for place-photo matching (runs in GitHub Actions, where Wikimedia does not block us).
Input  tools/photos/wd-input.json : {"qids":[...], "search":[{"id":pid,"q":"English name","cc":"TR"}], "wp":["lang:Title",...]}
Output wd-out.json : {"ent":{qid:{label,desc,p18,p17,p31,p625,enwiki}}, "search":{pid:[qid,...]}, "wp":{"lang:Title":qid}, "img":{file:{artist,lic,w,h}}}
Only reads public APIs, 50 ids per call, polite User-Agent and pauses."""
import json, time, urllib.request, urllib.parse, re, sys, html
UA = {'User-Agent': 'TrekkerPhotoBot/1.0 (https://github.com/trekker-app/trekker-app; place photo matching)'}
def get(url, tries=5):
    for t in range(tries):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60))
        except Exception as e:
            print('retry', t, e, url[:120], flush=True); time.sleep(5 * (t + 1))
    return {}
WD = 'https://www.wikidata.org/w/api.php?'
inp = json.load(open(sys.argv[1] if len(sys.argv) > 1 else 'tools/photos/wd-input.json'))
out = {'ent': {}, 'search': {}, 'wp': {}, 'img': {}, 'cc': {}}
# 0) country ISO code -> Wikidata id (to check that a match is in the right country)
if inp.get('countries'):
    j = get('https://query.wikidata.org/sparql?' + urllib.parse.urlencode({'query': 'SELECT ?c ?iso WHERE { ?c wdt:P297 ?iso }', 'format': 'json'}))
    for b in (j.get('results') or {}).get('bindings', []):
        out['cc'].setdefault(b['iso']['value'], []).append(b['c']['value'].rsplit('/', 1)[1])
# 1) Wikipedia titles (from OSM "wikipedia" tag) -> qid
wp = {}
for k in inp.get('wp', []):
    if ':' in k: l, t = k.split(':', 1); wp.setdefault(l, []).append(t)
for l, ts in wp.items():
    for i in range(0, len(ts), 50):
        ch = ts[i:i + 50]
        j = get(WD + urllib.parse.urlencode({'action': 'wbgetentities', 'sites': l + 'wiki', 'titles': '|'.join(ch), 'props': 'sitelinks', 'sitefilter': l + 'wiki', 'format': 'json'}))
        for q, e in (j.get('entities') or {}).items():
            sl = (e.get('sitelinks') or {}).get(l + 'wiki')
            if q.startswith('Q') and sl: out['wp'][l + ':' + sl['title']] = q
        time.sleep(0.5)
# 2) name search (English label) for places OSM could not tie to Wikidata
for n, s in enumerate(inp.get('search', [])):
    j = get(WD + urllib.parse.urlencode({'action': 'wbsearchentities', 'search': s['q'], 'language': 'en', 'type': 'item', 'limit': 5, 'format': 'json'}))
    out['search'][s['id']] = [x['id'] for x in j.get('search', [])]
    if n % 500 == 0: print('search', n, flush=True)
    time.sleep(0.25)
# 3) entities
qids = set(inp.get('qids', [])) | set(out['wp'].values()) | {q for v in out['search'].values() for q in v}
qids = sorted(q for q in qids if re.fullmatch(r'Q\d+', q))
def val(c, p):
    try: return [x['mainsnak']['datavalue']['value'] for x in c.get(p, []) if x['mainsnak'].get('datavalue')]
    except Exception: return []
for i in range(0, len(qids), 50):
    j = get(WD + urllib.parse.urlencode({'action': 'wbgetentities', 'ids': '|'.join(qids[i:i + 50]), 'props': 'labels|aliases|descriptions|claims|sitelinks', 'languages': 'en|ar', 'sitefilter': 'enwiki', 'format': 'json'}))
    for q, e in (j.get('entities') or {}).items():
        c = e.get('claims') or {}
        lab = e.get('labels') or {}
        out['ent'][q] = {
            'label': (lab.get('en') or {}).get('value'), 'ar': (lab.get('ar') or {}).get('value'),
            'alias': [a['value'] for a in (e.get('aliases') or {}).get('en', [])][:8],
            'desc': ((e.get('descriptions') or {}).get('en') or {}).get('value'),
            'p18': val(c, 'P18')[:3], 'p154': val(c, 'P154')[:2], 'p856': val(c, 'P856')[:1], 'p17': [x.get('id') for x in val(c, 'P17')], 'p31': [x.get('id') for x in val(c, 'P31')][:5],
            'p625': [[x.get('latitude'), x.get('longitude')] for x in val(c, 'P625')][:1],
            'enwiki': ((e.get('sitelinks') or {}).get('enwiki') or {}).get('title')}
    if i % 1000 == 0: print('ent', i, len(qids), flush=True)
    time.sleep(0.5)
# 4) image author + licence from Commons
files = sorted({f for e in out['ent'].values() for f in e['p18'][:1] + e.get('p154', [])[:2]})
def clean(s): return html.unescape(re.sub(r'<[^>]+>', '', s or '')).strip()
for i in range(0, len(files), 50):
    ch = files[i:i + 50]
    j = get('https://commons.wikimedia.org/w/api.php?' + urllib.parse.urlencode({'action': 'query', 'titles': '|'.join('File:' + f for f in ch), 'prop': 'imageinfo', 'iiprop': 'extmetadata|size', 'iiextmetadatafilter': 'Artist|LicenseShortName|UsageTerms|Restrictions', 'format': 'json'}))
    norm = {x['to']: x['from'] for x in (j.get('query') or {}).get('normalized', [])}
    for p in ((j.get('query') or {}).get('pages') or {}).values():
        ii = (p.get('imageinfo') or [{}])[0]; m = ii.get('extmetadata') or {}
        t = norm.get(p.get('title'), p.get('title', ''))
        out['img'][t[5:]] = {'artist': clean((m.get('Artist') or {}).get('value'))[:80], 'lic': clean((m.get('LicenseShortName') or {}).get('value')),
                             'restr': clean((m.get('Restrictions') or {}).get('value')), 'w': ii.get('width'), 'h': ii.get('height')}
    if i % 1000 == 0: print('img', i, len(files), flush=True)
    time.sleep(0.5)
json.dump(out, open('wd-out.json', 'w'), ensure_ascii=False)
print('done ent', len(out['ent']), 'img', len(out['img']))
