"""Look up places in OpenStreetMap (Nominatim, max 1 request/second as its usage policy asks) to get the Wikidata id
and the map point of each place. Input tools/photos/nomi-input.json [{"id","q","cc"}]; output nomi-out.jsonl (one line per place)."""
import json, time, urllib.request, urllib.parse, sys, os
UA = {'User-Agent': 'TrekkerPhotoBot/1.0 (https://github.com/trekker-app/trekker-app; place photo matching)'}
inp = json.load(open(sys.argv[1]))
done = set()
if os.path.exists('nomi-out.jsonl'): done = {json.loads(l)['id'] for l in open('nomi-out.jsonl')}
f = open('nomi-out.jsonl', 'a'); t0 = time.time()
for i, r in enumerate(inp):
    if r['id'] in done: continue
    u = 'https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode({'q': r['q'], 'format': 'json', 'extratags': 1, 'namedetails': 1, 'limit': 3, 'countrycodes': r['cc'].lower()})
    j = None
    for t in range(3):
        try: j = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30)); break
        except Exception as e: print('retry', e, flush=True); time.sleep(10 * (t + 1))
    res = [{'name': x.get('name'), 'nd': {k: v for k, v in (x.get('namedetails') or {}).items() if k in ('name', 'name:en', 'alt_name', 'official_name', 'int_name', 'name:ar')},
            'lat': x['lat'], 'lon': x['lon'], 'cls': x.get('class'), 'typ': x.get('type'), 'imp': x.get('importance'),
            'et': {k: v for k, v in (x.get('extratags') or {}).items() if k in ('wikidata', 'wikipedia', 'wikimedia_commons')}} for x in (j or [])]
    f.write(json.dumps({'id': r['id'], 'err': j is None, 'res': res}, ensure_ascii=False) + '\n'); f.flush()
    if i % 500 == 0: print(i, len(inp), int(time.time() - t0), 's', flush=True)
    time.sleep(1.05)
print('done')
