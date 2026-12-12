"""Daily place photos (GitHub Actions, every night) -> admin «بانتظار المراجعة» → «صور ويكيبيديا الرسمية».

2026-12-12 (Ahmed «مافي صور جديدة صارلك اسبوع»): the old daily photo run lived in a Claude cloud session, where Wikipedia
answers 429 and the Unsplash demo key now answers 401, so since ~2026-12-04 it found nothing and no new photo reached the
admin. Wikimedia does not block GitHub's machines, so the run now lives here and needs no key and no Claude session.

What it does:
 1) reads the live places without a photo from Supabase (only a few small fields, to save egress),
 2) skips places already searched (tools/photos/wd-searched.json) or that already have a candidate,
 3) Wikidata name search → entity → Commons author + licence,
 4) keeps only SURE matches (same rules as the 2026-12-07 bulk run: exact English label/alias, same country,
    exactly one candidate, P18 photo, free licence, not a map/logo/flag, ≥500 px wide),
 5) appends them to admin/inbox/photos-wd.json; the live admin shows them per country to approve.

  python3 tools/photos/daily_wd.py [--max N] [--dry]
Exit code 2 when Wikimedia failed for most requests (so the GitHub run turns red and GitHub emails, instead of a silent stop).
"""
import json, os, re, sys, time, hashlib, unicodedata, urllib.request, urllib.parse, html

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: os.path.join(ROOT, *a)
UA = {'User-Agent': 'TrekkerPhotoBot/1.1 (https://github.com/trekker-app/trekker-app; place photo matching)'}
STATE, OUT, OLD = P('tools', 'photos', 'wd-searched.json'), P('admin', 'inbox', 'photos-wd.json'), P('admin', 'inbox', 'photos.json')
ERR = {'n': 0, 'ok': 0}

def get(url, tries=4, headers=None):
    for t in range(tries):
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=headers or UA), timeout=60))
            ERR['ok'] += 1; return r
        except Exception as e:
            print('retry', t, str(e)[:80], url[:100], flush=True); time.sleep(4 * (t + 1))
    ERR['n'] += 1
    return None

def nm(s):
    s = unicodedata.normalize('NFD', s or ''); s = ''.join(c for c in s if unicodedata.category(c) != 'Mn').lower()
    s = re.sub(r"['’`]", '', s); return ' '.join(re.sub(r'[^a-z0-9]+', ' ', s).split())

# not a place (human, city, country, region, …) / not a photo of the place / not a free licence
BAD31 = {'Q5', 'Q515', 'Q6256', 'Q3624078', 'Q1549591', 'Q5119', 'Q15284', 'Q532', 'Q3957', 'Q486972', 'Q1637706', 'Q4167410',
         'Q13406463', 'Q4167836', 'Q7275', 'Q35657', 'Q10864048', 'Q82794', 'Q34442', 'Q4830453', 'Q431289', 'Q167270'}
BADF = re.compile(r'(map|logo|flag|coat[ _]of[ _]arms|locator|location|plan\b|diagram|seal|emblem|signature|\.svg$|\.tiff?$|\.pdf$|\.djvu$)', re.I)
FREE = re.compile(r'(cc[ -]?by|cc0|public domain|^pd|gfdl|attribution|free art)', re.I)
SKIPCAT = {'biz'}

def has_photo(p):
    img = p.get('img') or ''
    return bool(p.get('imgUrl') or (img and not img.startswith('ph_')) or (p.get('gal') or []) or p.get('logo'))

def match(p, qids, ent, img, ccq):
    """One sure Wikimedia photo for place p, or (None, reason). Pure function (smoke test checks it)."""
    en = nm(p.get('en'))
    if not en or en == nm(p.get('cityEn')): return None, 'nameiscity'
    cq = set(ccq.get(p.get('cc') or '', []))
    C = []
    for q in qids:
        e = ent.get(q)
        if not e: continue
        if en not in {nm(e.get('label'))} | {nm(a) for a in e.get('alias', [])}: continue
        if not cq & set(e.get('p17', [])): continue
        if BAD31 & set(e.get('p31', [])): continue
        C.append((q, e))
    if not C: return None, 'nomatch'
    if len(C) > 1: return None, 'multi'
    q, e = C[0]
    if not e.get('p18'): return None, 'noimg'
    f = e['p18'][0]; m = img.get(f)
    if not m or BADF.search(f): return None, 'badfile'
    if not FREE.search(m.get('lic') or ''): return None, 'licence'
    if m.get('restr'): return None, 'restr'
    if (m.get('w') or 0) < 500: return None, 'small'
    art = re.sub(r'\s+', ' ', m.get('artist') or '').strip()
    if not art or art.lower() in ('unknown', 'unknown author'): return None, 'noauthor'
    fn = f.replace(' ', '_'); fq = urllib.parse.quote(fn)
    return {'pid': p['id'], 'id': 'wd_' + hashlib.md5((q + f).encode()).hexdigest()[:8], 'src': 'wikimedia', 'user': art, 'lic': m['lic'],
            'small': 'https://commons.wikimedia.org/wiki/Special:FilePath/' + fq + '?width=500',
            'regular': 'https://commons.wikimedia.org/wiki/Special:FilePath/' + fq + '?width=960',
            'html': 'https://commons.wikimedia.org/wiki/File:' + fq, 'cr': '© ' + art + ' · ' + m['lic'] + ' · Wikimedia',
            'name': p.get('n'), 'en': p.get('en'), 'cc': p.get('cc'), 'wd': q, 't': time.strftime('%Y-%m-%d')}, 'OK'

def places():
    cfg = json.load(open(P('tools', 'sb-config.json')))
    h = {'apikey': cfg['key'], 'Authorization': 'Bearer ' + cfg['key'], **UA}
    sel = 'id,en:data->>en,n:data->>n,cc:data->>cc,cat:data->>cat,cityEn:data->>cityEn,img:data->>img,gal:data->gal,logo:data->>logo,multi:data->>multi,chain:data->>chain,updated_at'
    rows = []
    for off in range(0, 200000, 1000):
        a = get(cfg['url'] + '/rest/v1/places?' + urllib.parse.urlencode({'select': sel, 'del': 'eq.false', 'data->>imgUrl': 'is.null', 'order': 'id', 'limit': 1000, 'offset': off}), headers=h)
        if a is None: sys.exit('cannot read places from Supabase')
        rows += a
        if len(a) < 1000: break
    return rows

def main():
    a = sys.argv[1:]
    MAX = int(a[a.index('--max') + 1]) if '--max' in a else 4000
    dry = '--dry' in a
    rows = places()
    done = set(json.load(open(STATE))) if os.path.exists(STATE) else set()
    out = json.load(open(OUT)) if os.path.exists(OUT) else []
    have = {c['pid'] for c in out} | {c.get('pid') for c in (json.load(open(OLD)) if os.path.exists(OLD) else [])}
    rank = {'sight': 0, 'souq': 1, 'mkt': 1, 'camp': 1, 'cafe': 2, 'food': 3}
    todo = [p for p in rows if not has_photo(p) and p['id'] not in done and p['id'] not in have and not p.get('multi') and not p.get('chain')
            and p.get('cat') not in SKIPCAT and nm(p.get('en'))]
    todo.sort(key=lambda p: (rank.get(p.get('cat'), 2), -(time.mktime(time.strptime(p['updated_at'][:19], '%Y-%m-%dT%H:%M:%S')))))
    todo = todo[:MAX]
    print('live without photo', sum(1 for p in rows if not has_photo(p)), '| to search now', len(todo), flush=True)
    if not todo: return 0
    WD = 'https://www.wikidata.org/w/api.php?'
    j = get('https://query.wikidata.org/sparql?' + urllib.parse.urlencode({'query': 'SELECT ?c ?iso WHERE { ?c wdt:P297 ?iso }', 'format': 'json'}))
    ccq = {}
    for b in ((j or {}).get('results') or {}).get('bindings', []): ccq.setdefault(b['iso']['value'], []).append(b['c']['value'].rsplit('/', 1)[1])
    if not ccq: print('country list failed'); return 2
    srch = {}
    for i, p in enumerate(todo):
        r = get(WD + urllib.parse.urlencode({'action': 'wbsearchentities', 'search': p['en'], 'language': 'en', 'type': 'item', 'limit': 5, 'format': 'json'}))
        if r is not None: srch[p['id']] = [x['id'] for x in r.get('search', [])]
        if i % 500 == 0: print('search', i, flush=True)
        time.sleep(0.2)
    qids = sorted({q for v in srch.values() for q in v if re.fullmatch(r'Q\d+', q)})
    ent = {}
    def val(c, k):
        try: return [x['mainsnak']['datavalue']['value'] for x in c.get(k, []) if x['mainsnak'].get('datavalue')]
        except Exception: return []
    for i in range(0, len(qids), 50):
        r = get(WD + urllib.parse.urlencode({'action': 'wbgetentities', 'ids': '|'.join(qids[i:i + 50]), 'props': 'labels|aliases|claims', 'languages': 'en', 'format': 'json'})) or {}
        for q, e in (r.get('entities') or {}).items():
            c = e.get('claims') or {}
            ent[q] = {'label': ((e.get('labels') or {}).get('en') or {}).get('value'), 'alias': [x['value'] for x in (e.get('aliases') or {}).get('en', [])][:8],
                      'p18': val(c, 'P18')[:1], 'p17': [x.get('id') for x in val(c, 'P17')], 'p31': [x.get('id') for x in val(c, 'P31')][:6]}
        time.sleep(0.4)
    files = sorted({e['p18'][0] for e in ent.values() if e['p18']})
    img = {}
    clean = lambda s: html.unescape(re.sub(r'<[^>]+>', '', s or '')).strip()
    for i in range(0, len(files), 50):
        ch = files[i:i + 50]
        r = get('https://commons.wikimedia.org/w/api.php?' + urllib.parse.urlencode({'action': 'query', 'titles': '|'.join('File:' + f for f in ch), 'prop': 'imageinfo', 'iiprop': 'extmetadata|size', 'iiextmetadatafilter': 'Artist|LicenseShortName|Restrictions', 'format': 'json'})) or {}
        norm = {x['to']: x['from'] for x in (r.get('query') or {}).get('normalized', [])}
        for pg in ((r.get('query') or {}).get('pages') or {}).values():
            ii = (pg.get('imageinfo') or [{}])[0]; m = ii.get('extmetadata') or {}
            t = norm.get(pg.get('title'), pg.get('title', ''))
            img[t[5:]] = {'artist': clean((m.get('Artist') or {}).get('value'))[:80], 'lic': clean((m.get('LicenseShortName') or {}).get('value')),
                          'restr': clean((m.get('Restrictions') or {}).get('value')), 'w': ii.get('width')}
        time.sleep(0.4)
    new, why = [], {}
    for p in todo:
        if p['id'] not in srch: continue  # search failed: try again tomorrow
        c, w = match(p, srch[p['id']], ent, img, ccq); why[w] = why.get(w, 0) + 1
        if c: new.append(c)
    print('result', why, '| new photos', len(new), '| errors', ERR, flush=True)
    if not dry:
        ids = {c['id'] for c in out}
        out += [c for c in new if c['id'] not in ids]
        json.dump(out, open(OUT, 'w'), ensure_ascii=False, separators=(',', ':'))
        json.dump(sorted(done | set(srch)), open(STATE, 'w'), separators=(',', ':'))
    open(os.environ.get('GITHUB_STEP_SUMMARY', os.devnull), 'a').write(f'Searched {len(srch)} places, {len(new)} new photos for review.\n')
    return 2 if ERR['n'] > max(20, ERR['ok']) else 0

def selftest():
    """Smoke test (tools/smoke.js): the matcher keeps a sure match and refuses the unsure ones; the schedule still exists."""
    ccq = {'TR': ['Q43'], 'GR': ['Q41']}
    ent = {'Q1': {'label': 'Ephesus Museum', 'alias': [], 'p18': ['Efes.jpg'], 'p17': ['Q43'], 'p31': ['Q33506']},
           'Q2': {'label': 'Ephesus Museum', 'alias': [], 'p18': ['Efes map.jpg'], 'p17': ['Q43'], 'p31': ['Q33506']},
           'Q3': {'label': 'Ephesus Museum', 'alias': [], 'p18': ['Efes2.jpg'], 'p17': ['Q41'], 'p31': ['Q33506']},
           'Q4': {'label': 'Ephesus Museum', 'alias': [], 'p18': ['Efes.jpg'], 'p17': ['Q43'], 'p31': ['Q33506']}}
    img = {'Efes.jpg': {'artist': 'Klaus', 'lic': 'CC BY-SA 3.0', 'restr': '', 'w': 1200}, 'Efes map.jpg': {'artist': 'X', 'lic': 'CC0', 'restr': '', 'w': 1200},
           'Efes2.jpg': {'artist': 'Y', 'lic': 'CC BY 4.0', 'restr': '', 'w': 1200}}
    p = {'id': 'im_tr_x', 'en': 'Ephesus Museum', 'n': 'متحف أفسس', 'cc': 'TR', 'cityEn': 'Selcuk'}
    c, w = match(p, ['Q1', 'Q3'], ent, img, ccq)
    assert c and c['pid'] == 'im_tr_x' and c['cr'].startswith('© Klaus') and c['cc'] == 'TR' and 'Special:FilePath' in c['regular'], 'sure match kept'
    assert match(p, ['Q2'], ent, img, ccq)[1] == 'badfile', 'map file refused'
    assert match(p, ['Q3'], ent, img, ccq)[1] == 'nomatch', 'other country refused'
    assert match(p, ['Q1', 'Q4'], ent, img, ccq)[1] == 'multi', 'two candidates refused'
    assert match(dict(p, en='Selcuk'), ['Q1'], ent, img, ccq)[1] == 'nameiscity', 'city name refused'
    assert has_photo({'img': 'ph_sight'}) is False and has_photo({'img': 'ph_sight', 'gal': ['u']}) is True, 'photo test'
    wf = open(P('.github', 'workflows', 'photos-daily.yml')).read()
    assert re.search(r"schedule:\s*\[\{cron:", wf) and 'daily_wd.py' in wf and 'photos-wd.json' in wf, 'daily schedule exists'
    print('daily photos selftest ok')
    return 0

if __name__ == '__main__':
    sys.exit(selftest() if '--selftest' in sys.argv else main())
