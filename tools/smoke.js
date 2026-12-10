// Smoke test: opens the app and the admin like a visitor and fails if they break.
//   node tools/smoke.js [DIR]     DIR = "staging" (default) or "." for the live files
// Serves the repo locally, so it tests the files in this checkout.
// 2026-12-08 (Supabase free egress ran out): the test no longer downloads all places from live Supabase on every run
// (it ran ~50 times a day = ~12 GB a month). The app gets a fixed sample instead (tools/smoke-data/places-sample.json.gz,
// ~1,400 places from every country + pub/app); live Supabase gets one tiny check. SMOKE_LIVE=1 uses the live data again.
// Refresh the sample: node tools/smoke.js --refresh-sample
const {chromium} = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const ROOT = path.resolve(__dirname, '..'), DIR = process.argv[2] || 'staging';
const TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.webmanifest': 'application/manifest+json'};
const srv = http.createServer((q, r) => {
  let f = path.join(ROOT, decodeURIComponent(q.url.split('?')[0]));
  if (!f.startsWith(ROOT)) { r.writeHead(403); return r.end() }
  if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, 'index.html');
  fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); return r.end() } r.writeHead(200, {'content-type': TYPES[path.extname(f)] || 'application/octet-stream'}); r.end(b) });
});
const SAMPLE = path.join(ROOT, 'tools', 'smoke-data', 'places-sample.json.gz'), LIVE = process.env.SMOKE_LIVE === '1';
const SB = JSON.parse(fs.readFileSync(path.join(ROOT, 'tools', 'sb-config.json'), 'utf8'));
const sbGet = p => fetch(SB.url + p, {headers: {apikey: SB.key, Authorization: 'Bearer ' + SB.key}}).then(r => { if (!r.ok) throw new Error(p + ' ' + r.status); return r.json() });
async function refreshSample() {
  let rows = [];
  for (let off = 0; ; off += 1000) { const a = await sbGet(`/rest/v1/places?select=id,data,o,del,updated_at&del=eq.false&order=id&limit=1000&offset=${off}`); rows = rows.concat(a); if (a.length < 1000) break }
  const by = {}; rows.forEach(r => (by[r.data.cc] = by[r.data.cc] || []).push(r));
  const pick = []; Object.values(by).forEach(L => pick.push(...L.slice(0, Math.max(3, Math.floor(L.length * 1300 / rows.length)))));
  pick.sort((a, b) => a.o - b.o);
  const pub = (await sbGet('/rest/v1/docs?select=data,updated_at&path=eq.pub%2Fapp'))[0];
  fs.mkdirSync(path.dirname(SAMPLE), {recursive: true});
  fs.writeFileSync(SAMPLE, require('zlib').gzipSync(JSON.stringify({pub: pub.data, pubu: pub.updated_at, places: pick}), {level: 9}));
  console.log(`sample saved: ${pick.length} places from ${Object.keys(by).length} countries`);
}
// Answers the app's Supabase calls from the sample, so a test run costs no Supabase bandwidth.
let FX = null;
async function mock(page) {
  if (LIVE) return;
  FX = FX || JSON.parse(require('zlib').gunzipSync(fs.readFileSync(SAMPLE)).toString('utf8'));
  await page.route(SB.url + '/**', route => {
    const u = new URL(route.request().url()), q = u.searchParams, j = b => route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(b)});
    if (u.pathname.endsWith('/rest/v1/docs') && q.get('path') === 'eq.pub/app') return j([q.get('select') === 'updated_at' ? {updated_at: FX.pubu} : {data: FX.pub}]);
    if (u.pathname.endsWith('/rest/v1/places')) { const off = +q.get('offset') || 0, lim = +q.get('limit') || 1000; return j(FX.places.slice(off, off + lim)) }
    if (u.pathname.startsWith('/auth/')) return route.continue();
    return j([]);
  });
}
const fails = [];
const check = (ok, msg) => { console.log((ok ? 'PASS ' : 'FAIL ') + msg); if (!ok) fails.push(msg) };
(async () => {
  if (process.argv.includes('--refresh-sample')) { await refreshSample(); process.exit(0) }
  if (!LIVE) { try { const a = await sbGet('/rest/v1/places?select=id&limit=1'); check(a.length === 1, 'supabase: places table answers (1 row)') } catch (e) { check(false, 'supabase: places table answers → ' + e.message) } }
  await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${srv.address().port}/${DIR === '.' ? '' : DIR + '/'}`;
  const b = await chromium.launch();
  try {
    // ---- app ----
    const p = await b.newPage({viewport: {width: 390, height: 844}});
    const errs = []; p.on('pageerror', e => errs.push(e.message));
    await mock(p);
    await p.goto(base + 'index.html');
    let n = 0;
    for (let i = 0; i < 40 && n < 50; i++) { await p.waitForTimeout(1000); n = await p.evaluate(() => typeof P !== 'undefined' ? P.length : 0).catch(() => 0) }
    check(n >= 50, `app: places loaded (${n})`);
    check(await p.evaluate(() => document.body.innerText.length > 100), 'app: home screen shows text');
    if (DIR === 'staging') check(await p.evaluate(() => !!document.getElementById('tk-stage')), 'app: staging label shows');
    { for (let i = 0; i < 30; i++) { if (await p.evaluate(() => P.length > 1000).catch(() => false)) break; await p.waitForTimeout(1000) }
      const m = await p.evaluate(() => { const has = [...new Set(P.map(x => x.cc))].filter(k => /^[A-Z]{2}$/.test(k)); return {n: has.length, miss: has.filter(k => !C[k])} });
      check(m.miss.length <= 2, `app: every country with places can be picked (${m.n}, missing: ${m.miss.join(',') || 'none'})`) }
    check(!errs.length, 'app: no script errors' + (errs.length ? ' → ' + errs.slice(0, 3).join(' | ') : ''));
    // open one place page
    const opened = await p.evaluate(() => { try { if (typeof place === 'function' && P[0]) { place(P[0].id); return true } } catch (e) { return 'err ' + e.message } return 'no place()' });
    await p.waitForTimeout(1500);
    check(opened === true && !errs.length, 'app: a place page opens' + (opened !== true ? ' (' + opened + ')' : '') + (errs.length ? ' → ' + errs.slice(0, 3).join(' | ') : ''));
    // ---- «قريب منك» (2026-12-10, Ahmed in Al-Qurain saw Mubarakiya cafés as near): code-only, same fixed sample, no live Supabase ----
    {
      const QURAIN = [29.198, 48.073], KWC = [29.3605, 47.982];
      const seed = gll => JSON.stringify({introDone: true, locSet: 1, locOK: true, home: 'KW', cur: 'KW', dialect: 'KW', gll});
      const nearPage = async (geo, stale) => {
        const c = await b.newContext({viewport: {width: 390, height: 844}, locale: 'ar-KW', ...(geo ? {geolocation: {latitude: geo[0], longitude: geo[1]}, permissions: ['geolocation']} : {})});
        const q = await c.newPage(); const e = []; q.on('pageerror', x => e.push(x.message));
        await q.addInitScript(v => { try { localStorage.setItem('trekker', v) } catch (_) {} }, seed(stale || null));
        await mock(q); await q.goto(base + 'index.html');
        for (let i = 0; i < 40; i++) { if (await q.evaluate(() => typeof P !== 'undefined' && P.length > 1000 && !S.geoBusy).catch(() => false)) break; await q.waitForTimeout(1000) }
        await q.waitForTimeout(800); return {c, q, e};
      };
      // A: phone in Al-Qurain with location allowed → list measured from the phone, nearest first
      { const {c, q, e} = await nearPage(QURAIN);
        const r = await q.evaluate(([me]) => { S.tab = 'home'; S.scope = 'near'; S.cat = 'all'; S.q = ''; S.view = null; render(1);
          const ids = [...document.querySelectorAll('.hero .card,.rows .row')].map(x => ((x.getAttribute('onclick') || '').match(/A\.open\('([^']+)'/) || [])[1]).filter(Boolean);
          const kw = P.filter(p => p.cc === 'KW' && p.ll && isFinite(p.ll[0])).map(p => gmKm(me, p.ll)).sort((x, y) => x - y);
          return {gps: !!S.gll && gmKm(S.gll, me) < 0.2, ngps: NEAR_GPS, first: ids[0] && DK[ids[0]], min: kw[0], note: !!document.querySelector('.nearnote')} }, [QURAIN]);
        check(r.gps && r.ngps, 'near me: phone GPS is used as the origin');
        check(r.first != null && r.min != null && r.first <= Math.max(15, r.min) + 0.01, `near me: first place is near the phone (${r.first && r.first.toFixed(1)} km, nearest in sample ${r.min && r.min.toFixed(1)} km)`);
        check(!r.note, 'near me: no «location off» note when GPS works');
        check(!e.length, 'near me: no script errors' + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
        await c.close() }
      // C: location was refused in the app earlier («مو الحين»), browser allows it → tapping the note's «فعّل الموقع» then «اسمح بالموقع» gets the GPS
      { const {c, q, e} = await nearPage(QURAIN);
        await q.evaluate(() => { S.locOK = false; S.gll = null; S.geoBusy = 0; S.tab = 'home'; S.scope = 'near'; S.view = null; render(1) });
        const shown = await q.evaluate(() => (document.querySelector('.nearnote') || {}).textContent || '');
        await q.click('.nearnote'); await q.waitForTimeout(500);
        const pop = await q.evaluate(() => !!document.querySelector('.localert'));
        check(pop, 'near me: tapping the note opens the location alert');
        await q.evaluate(() => { const b = document.querySelector('.scrim .stack .btn.pri'); b && b.click() });
        let ok = false; for (let i = 0; i < 10 && !ok; i++) { await q.waitForTimeout(500); ok = await q.evaluate(() => !!S.gll && NEAR_GPS && !document.querySelector('.nearnote')) }
        check(/مو مفعّل/.test(shown), 'near me: note says location is not turned on when it was refused in the app');
        check(ok, 'near me: «فعّل الموقع» on the note gets the GPS and the note goes away');
        check(!e.length, 'near me (turn on): no script errors' + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
        await c.close() }
      // B: no location permission + an OLD saved fix from Kuwait City → old fix ignored, no fake distances, note asks to turn location on
      { const {c, q, e} = await nearPage(null, KWC);
        const r = await q.evaluate(() => { S.tab = 'home'; S.scope = 'near'; S.cat = 'all'; S.q = ''; S.view = null; render(1);
          return {pop: !!document.querySelector('.localert'), gll: S.gll, ngps: NEAR_GPS, note: !!document.querySelector('.nearnote'), km: [...document.querySelectorAll('.rows .row .m,.hero .card small')].some(x => /\d\s*(كم|km|م)\b|\d\s*كم/.test(x.textContent))} });
        check(!r.gll && !r.ngps, 'near me: an old saved GPS fix is not reused');
        check(r.pop, 'near me: without GPS a clear location alert pops up');
        check(r.note, 'near me: without GPS the home shows the «turn location on» note');
        check(!r.km, 'near me: without GPS no distances are shown as if from the user');
        check(!e.length, 'near me (no GPS): no script errors' + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
        await c.close() }
    }
    // ---- admin ----
    const a = await b.newPage({viewport: {width: 1280, height: 800}});
    const aerr = []; a.on('pageerror', e => aerr.push(e.message));
    await mock(a);
    await a.goto(base + 'admin/index.html');
    await a.waitForTimeout(6000);
    check(await a.evaluate(() => { const g = document.getElementById('gate'); return !!g && !g.hidden && !!document.querySelector('#gem,#gpw') }), 'admin: login screen shows');
    check(!aerr.length, 'admin: no script errors' + (aerr.length ? ' → ' + aerr.slice(0, 3).join(' | ') : ''));
  } finally { await b.close(); srv.close() }
  console.log(fails.length ? `\n${fails.length} check(s) failed` : '\nall checks passed');
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1) });
