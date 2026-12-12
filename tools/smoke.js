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
  let u0 = decodeURIComponent(q.url.split('?')[0]);
  /* /_x/… = the files under test (DIR) at a path without /staging/, so the admin runs as the live admin (adminSpeed; Supabase is faked there) */
  if (u0.startsWith('/_x/')) u0 = '/' + (DIR === '.' ? '' : DIR + '/') + u0.slice(4);
  let f = path.join(ROOT, u0);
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
  /* 2026-12-11 Google photos are on by default in the real app: tests must never call paid Google Places/Maps */
  await page.route(/^https:\/\/(maps|places)\.googleapis\.com\//, r => r.abort());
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
// ---- admin speed (2026-12-10, Ahmed «صفحة الادمن حنطور», worst when moving between laptop and phone) ----
// Signed-in admin with a fake session; Supabase answered from the fixed sample blown up to 14,000 places + 14,000 approved review rows
// (never live). Fails if the start-up gets slow again: the app preview inside the admin searching the whole list per place, or the
// «جديد» list saved once per new place (froze then crashed a device that had not seen the new places yet).
async function adminSpeed(b, base) {
  FX = FX || JSON.parse(require('zlib').gunzipSync(fs.readFileSync(SAMPLE)).toString('utf8'));
  const N = 14000, places = [];
  for (let k = 0; places.length < N; k++) FX.places.forEach(r => { if (places.length >= N) return; const d = Object.assign({}, r.data, {fresh: 1}); if (k) d.id = r.data.id + '_x' + k; places.push({id: d.id, data: d, o: places.length, del: false, updated_at: '2026-12-10T00:00:00Z'}) });
  const H = s => { let a = 0, c = 0; for (let i = 0; i < s.length; i++) { const x = s.charCodeAt(i); a = (a * 31 + x) | 0; c = (c * 131 + x) | 0 } return s.length.toString(36) + '.' + (a >>> 0).toString(36) + (c >>> 0).toString(36) };
  const CJ = v => v === null || typeof v !== 'object' ? (v === undefined || typeof v === 'function' ? 'null' : JSON.stringify(v)) : Array.isArray(v) ? '[' + v.map(CJ).join(',') + ']' : '{' + Object.keys(v).sort().filter(k => v[k] !== undefined && typeof v[k] !== 'function').map(k => JSON.stringify(k) + ':' + CJ(v[k])).join(',') + '}';
  places.forEach(p => p.h = '2' + H(CJ(p.data)));
  const rr = places.map(p => ({k: 'ok', id: p.id, v: {n: p.data.n, p: p.data}, o: 0, del: false, updated_at: '2026-12-10T00:00:00Z'})).sort((a, c) => a.id < c.id ? -1 : 1);
  rr.forEach(r => r.h = '2' + H(CJ(r.v)));
  const ref = new URL(SB.url).host.split('.')[0], now = Math.floor(Date.now() / 1000), b64 = o => Buffer.from(JSON.stringify(o)).toString('base64url');
  const sess = {access_token: b64({alg: 'HS256'}) + '.' + b64({sub: 'u1', aal: 'aal1', exp: now + 86400, role: 'authenticated', session_id: 's1'}) + '.x', refresh_token: 'r', expires_in: 86400, expires_at: now + 86400, token_type: 'bearer', user: {id: 'u1', email: 'a@x', aud: 'authenticated', factors: []}};
  const c = await b.newContext({viewport: {width: 1280, height: 800}}), q = await c.newPage(), e = []; q.on('pageerror', x => e.push(x.message));
  let crashed = false; q.on('crash', () => { crashed = true });
  await q.addInitScript(([k, v]) => { try { if (!sessionStorage.getItem('seed')) { sessionStorage.setItem('seed', '1'); localStorage.setItem(k, v); localStorage.setItem('tk-rows', '1') } } catch (_) {} }, ['sb-' + ref + '-auth-token', JSON.stringify(sess)]);
  await q.route(SB.url + '/**', route => {
    const r = route.request(), u = new URL(r.url()), s = u.searchParams, j = x => route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(x)});
    if (u.pathname.startsWith('/auth/')) return j(u.pathname.endsWith('/user') ? sess.user : {});
    if (r.method() !== 'GET' && r.method() !== 'HEAD') return route.fulfill({status: 201, contentType: 'application/json', body: '[]'});
    const rg = (r.headers()['range'] || '').split('-').map(Number), off = rg.length === 2 ? rg[0] : +s.get('offset') || 0, lim = rg.length === 2 ? rg[1] - rg[0] + 1 : +s.get('limit') || 1000;
    if (u.pathname.endsWith('/places')) return j(places.slice(off, off + lim));
    if (u.pathname.endsWith('/review_rows')) return j(s.get('updated_at') ? [] : rr.slice(off, off + lim));
    if (u.pathname.endsWith('/docs') && s.get('path') === 'eq.pub/app') return j([{path: 'pub/app', data: FX.pub, updated_at: FX.pubu}]);
    return j([]);
  });
  const t0 = Date.now(); await q.goto(new URL(base).origin + '/_x/admin/index.html');
  /* wall-clock limit: a frozen page can keep page.evaluate waiting, so each look gets 5 s and the whole wait 90 s */
  const look = () => Promise.race([q.evaluate(() => { const l = document.getElementById('tkload'); return (!l || l.classList.contains('out')) && typeof DB !== 'undefined' && !!DB && S.places.length > 10000 }).catch(() => false), new Promise(r => setTimeout(() => r(false), 5000))]);
  let up = 0; while (!crashed && Date.now() - t0 < 90000) { await new Promise(r => setTimeout(r, 500)); if (await look()) { up = Date.now() - t0; break } }
  check(!crashed && up > 0, `admin speed: signed-in admin with 14,000 places opens (${crashed ? 'page crashed' : up ? (up / 1000).toFixed(1) + ' s' : 'not open after 90 s'})`);
  check(!crashed && up > 0 && up < 40000, `admin speed: open time under 40 s on the test machine (${(up / 1000).toFixed(1)} s; was a crash after 60 s+ before the 2026-12-10 fix)`);
  if (!crashed && up && up < 40000) {
    // «جديد»: a device that has not seen 14,000 new places yet saves the list once, not once per place
    const fr = await q.evaluate(() => { FRESHT = {}; let n = 0; const o = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'tk-fresh') n++; return o.apply(this, arguments) };
      const t = performance.now(); sendNew(); const ms = performance.now() - t; return new Promise(r => setTimeout(() => { Storage.prototype.setItem = o; r({n, ms}) }, 50)) });
    check(fr.n <= 2 && fr.ms < 3000, `admin speed: «جديد» for 14,000 unseen places saves once (${fr.n} saves, ${fr.ms.toFixed(0)} ms)`);
    // «جديد» (2026-12-12, Ahmed «شيل الجديد عن الاماكن الموافق عليها من قبل»): a place approved long ago is not new even if this device
    // only saw it today; a place approved today is new; the app drops «جديد» from every place not in the «on» list
    // (the live copy only gets the fix when staging is published, so a live page from before 2026-12-12 is skipped)
    const nbOn = DIR !== '.' || await q.evaluate(() => typeof frStamp === 'function' && /hand=/.test(String(frStamp)));
    if (nbOn) {
    const nb = await q.evaluate(() => { const ids = S.places.slice(0, 4).map(p => p.id), [a, b2, c, d] = ids, now = Date.now();
      REVST.ok[d] = Object.assign({}, REVST.ok[d]); delete REVST.ok[d].t; FRESHT[d] = now + .5; delete NEWOFF[d];
      REVST.ok[a] = Object.assign({}, REVST.ok[a]); delete REVST.ok[a].t; FRESHT[a] = now; delete NEWOFF[a];
      REVST.ok[b2] = Object.assign({}, REVST.ok[b2], {t: now - 864e5}); delete FRESHT[b2]; delete NEWOFF[b2];
      REVST.ok[c] = Object.assign({}, REVST.ok[c], {t: now - 20 * 864e5}); delete FRESHT[c]; delete NEWOFF[c];
      const P0 = S.places.find(p => p.id === a), P1 = S.places.find(p => p.id === b2), P2 = S.places.find(p => p.id === c);
      let sent = null; const o = window.toAppSend; window.toAppSend = m => { if (m && m.t === 'newst') sent = m }; try { sendNew() } finally { window.toAppSend = o }
      return {old: isFresh(P0), today: isFresh(P1), expired: isFresh(P2), hand: isFresh(S.places.find(p => p.id === d)), on: sent && sent.on.length, all: sent && sent.all, hasB: sent && sent.on.includes(b2), offN: sent && sent.off.length} });
    check(!nb.old && nb.today && !nb.expired && nb.hand, `«جديد»: only places approved in the last 14 days (or switched on by hand) are new, not old approved places a device saw today (old ${nb.old}, today ${nb.today}, 20 days ${nb.expired}, by hand ${nb.hand})`);
    check(nb.all === 1 && nb.hasB && nb.on < 100 && nb.offN < 100, `«جديد»: the app gets a short «on» list and drops «جديد» from the rest (on ${nb.on}, off ${nb.offN})`);
    } else console.log('SKIP «جديد» checks: live page is older than the 2026-12-12 fix (v2) (staging is checked)');
    // app preview inside the admin: all places + one pin edit per place must not be a search per place
    const pv = await q.evaluate(async () => { const w = document.getElementById('appf').contentWindow, ps = S.places.map(p => ({id: p.id, n: p.name, cc: p.cc, cat: 'food'})), ed = {};
      ps.forEach(p => ed[p.id] = {pin: 1, ml: 'https://maps.google.com/?q=' + p.id});
      const send = m => w.dispatchEvent(new w.MessageEvent('message', {data: Object.assign({src: 'trekker-admin'}, m)}));
      const t = performance.now(); send({t: 'addq', ps}); send({t: 'edits', e: ed}); const ms = performance.now() - t;
      let n = -1; try { n = w.eval('P.length') } catch (_) {} return {ms, n} });
    check(pv.n > 10000 && pv.ms < 4000, `admin speed: app preview takes 14,000 places + pin edits quickly (${pv.ms.toFixed(0)} ms, ${pv.n} places; old code ~10 s+ on a laptop)`);
    // World inbox (2026-12-11, Ahmed «هذا وينه؟ ماطلع لي»: today's Bali file never reached «Pending review»): a file that could not be read must be
    // tried again next time, and a recent file whose version changed is re-read by the automatic pass too
    { const ok = fs.readdirSync(path.join(ROOT, 'admin', 'inbox')).find(f => /^indonesia-2026-12-11-.*\.xlsx$/.test(f)) || fs.readdirSync(path.join(ROOT, 'admin', 'inbox')).find(f => f.endsWith('.xlsx'));
      const today = new Date().toISOString().slice(0, 10);
      let idx = {files: [{id: 'smk:missing', path: 'smk-missing.xlsx', name: 'm.xlsx', country: 'Testland', date: today}, {id: 'smk:ok', path: ok, name: 'ok.xlsx', country: 'Indonesia', date: today, v: 'v1'}]};
      await q.route(/\/inbox\/index\.json/, r => r.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(idx)}));
      await q.route(/\/inbox\/smk-missing\.xlsx/, r => r.fulfill({status: 404, body: ''}));
      await q.route(u => u.pathname.endsWith('/inbox/' + ok), r => r.fulfill({status: 200, contentType: 'application/octet-stream', body: fs.readFileSync(path.join(ROOT, 'admin', 'inbox', ok))}));
      const run = () => q.evaluate(async () => { document.getElementById('modal').innerHTML = ''; await inboxSync(); return INBOX.slice() });
      let I = await run();
      check(!I.includes('smk:missing') && I.includes('smk:ok'), `admin inbox: a file that failed to load is not marked as done; a good one is (${I.filter(x => /^smk/.test(x)).join(', ')})`);
      idx.files[1].v = 'v2'; I = await run();
      check(I.includes('smk:ok@v2'), 'admin inbox: the automatic sync re-reads a recent file whose version changed');
      await q.unroute(/\/inbox\/index\.json/); }
  }
  check(!e.length, 'admin speed: no script errors' + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
  await Promise.race([c.close().catch(() => {}), new Promise(r => setTimeout(r, 10000))]);
}
// ---- one admin login at a time (2026-12-11, Ahmed «ادش من جهازي الثالث يفتح و يطردني») ----
// Old bugs: (1) signing a device out used Supabase signOut() = scope "global", which also ended the login that had just been made on
// another device; (2) a claim left on a device from an older login kicked the fresh login out right after it opened.
async function adminOneLogin(b, base) {
  FX = FX || JSON.parse(require('zlib').gunzipSync(fs.readFileSync(SAMPLE)).toString('utf8'));
  const ref = new URL(SB.url).host.split('.')[0], now = Math.floor(Date.now() / 1000), b64 = o => Buffer.from(JSON.stringify(o)).toString('base64url');
  const sess = {access_token: b64({alg: 'HS256'}) + '.' + b64({sub: 'u1', aal: 'aal1', exp: now + 86400, role: 'authenticated', session_id: 'new-login'}) + '.x', refresh_token: 'r', expires_in: 86400, expires_at: now + 86400, token_type: 'bearer', user: {id: 'u1', email: 'a@x', aud: 'authenticated', factors: []}};
  let cur = {sid: 'other-device', ts: Date.now() - 3600e3};   /* the server's st/login row */
  const c = await b.newContext({viewport: {width: 1280, height: 800}}), q = await c.newPage(), e = [], outs = [], claims = [], ev = []; q.on('pageerror', x => e.push(x.message));
  /* this device still holds the claim of an OLDER login (old-login); another device claimed since (sid "other-device") */
  await q.addInitScript(([k, v]) => { try { if (!sessionStorage.getItem('seed')) { sessionStorage.setItem('seed', '1'); localStorage.setItem(k, v); localStorage.setItem('tk-sid', 'old-claim'); localStorage.setItem('tk-sids', 'old-login') } } catch (_) {} }, ['sb-' + ref + '-auth-token', JSON.stringify(sess)]);
  await q.route(SB.url + '/**', route => {
    const r = route.request(), u = new URL(r.url()), s = u.searchParams, j = x => route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(x)});
    if (u.pathname.endsWith('/logout')) { ev.push('logout'); outs.push(s.get('scope') || 'global'); return route.fulfill({status: 204, body: ''}) }
    if (u.pathname.startsWith('/auth/')) return j(u.pathname.endsWith('/user') ? sess.user : {});
    if (r.method() !== 'GET' && r.method() !== 'HEAD') { if (/st\/cats/.test(r.postData() || '')) ev.push('save'); if (u.pathname.endsWith('/docs') && /st\/login/.test(r.postData() || '')) { claims.push(1); try { const d = JSON.parse(r.postData()); cur = (Array.isArray(d) ? d[0] : d).data } catch (_) {} } return route.fulfill({status: 201, contentType: 'application/json', body: '[]'}) }
    if (u.pathname.endsWith('/docs') && s.get('path') === 'eq.st/login') return j([{data: cur}]);
    if (u.pathname.endsWith('/places')) { const off = +s.get('offset') || 0, lim = +s.get('limit') || 1000; return j(s.get('updated_at') ? [] : FX.places.slice(off, off + lim)) }
    if (u.pathname.endsWith('/docs') && s.get('path') === 'eq.pub/app') return j([{path: 'pub/app', data: FX.pub, updated_at: FX.pubu}]);
    return j([]);
  });
  await q.goto(new URL(base).origin + '/_x/admin/index.html');
  let r = {};
  for (let i = 0; i < 40; i++) { await q.waitForTimeout(1000); r = await q.evaluate(() => ({sid: localStorage.getItem('tk-sid'), sids: localStorage.getItem('tk-sids'), gate: !!(document.getElementById('gate') && !document.getElementById('gate').hidden), out: sessionStorage.getItem('tk-outmsg')})).catch(() => ({})); if (claims.length && i >= 4) break }
  check(claims.length > 0 && r.sids === 'new-login' && r.sid && r.sid !== 'old-claim', 'admin one login: a fresh sign-in claims the admin even if this device kept an old claim (was: opened then kicked out)');
  check(!r.gate && !outs.includes('local'), 'admin one login: the fresh sign-in is not signed out right after it opens');
  /* signing this device out (kicked / idle / «خروج») must never end the login on the other devices */
  /* 2026-12-12 (Ahmed «والموافقات ماتضيع…؟»): a change still waiting in its save timer is sent before the device is signed out */
  outs.length = 0; ev.length = 0; await q.evaluate(() => { _stReady['tk-cats'] = true; localStorage.setItem('tk-cats', localStorage.getItem('tk-cats') || '[]'); TK_LOGOUT() }).catch(() => {}); await q.waitForTimeout(4000);
  check(ev.indexOf('save') >= 0 && ev.indexOf('save') < ev.indexOf('logout'), 'admin one login: changes still waiting to be saved are sent before signing out (' + (ev.join(' → ') || 'nothing') + ')');
  check(outs.length > 0 && outs.every(x => x === 'local'), `admin one login: signing out ends only this device's login (scopes: ${outs.join(',') || 'none'}; "global" threw out the other devices)`);
  check(!e.length, 'admin one login: no script errors' + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
  await Promise.race([c.close().catch(() => {}), new Promise(r => setTimeout(r, 10000))]);
  /* 2026-12-12 (Ahmed, Android admin app «يدش ويطلعني … دخل أحدهم»): a device that only REOPENS with an OLDER login (signed in 2 h ago,
     no claim of its own) must not take the admin from the login made 1 minute ago on another device; it is the one signed out */
  { const old = {access_token: b64({alg: 'HS256'}) + '.' + b64({sub: 'u1', aal: 'aal1', exp: now + 86400, role: 'authenticated', session_id: 'stale-login', amr: [{method: 'password', timestamp: now - 7200}]}) + '.x', refresh_token: 'r', expires_in: 86400, expires_at: now + 86400, token_type: 'bearer', user: sess.user};
    let cur2 = {sid: 'fresh-elsewhere', ts: Date.now() - 60e3, dev: 'تطبيق الأدمن للأندرويد'}; const cl2 = [], out2 = [], e2 = [];
    const c2 = await b.newContext({viewport: {width: 1280, height: 800}}), q2 = await c2.newPage(); q2.on('pageerror', x => e2.push(x.message));
    await q2.addInitScript(([k, v]) => { try { if (!sessionStorage.getItem('seed')) { sessionStorage.setItem('seed', '1'); localStorage.setItem(k, v) } } catch (_) {} }, ['sb-' + ref + '-auth-token', JSON.stringify(old)]);
    await q2.route(SB.url + '/**', route => {
      const r = route.request(), u = new URL(r.url()), s = u.searchParams, j = x => route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(x)});
      if (u.pathname.endsWith('/logout')) { out2.push(s.get('scope') || 'global'); return route.fulfill({status: 204, body: ''}) }
      if (u.pathname.startsWith('/auth/')) return j(u.pathname.endsWith('/user') ? old.user : {});
      if (r.method() !== 'GET' && r.method() !== 'HEAD') { if (u.pathname.endsWith('/docs') && /st\/login/.test(r.postData() || '')) cl2.push(1); return route.fulfill({status: 201, contentType: 'application/json', body: '[]'}) }
      if (u.pathname.endsWith('/docs') && s.get('path') === 'eq.st/login') return j([{data: cur2}]);
      if (u.pathname.endsWith('/places')) { const off = +s.get('offset') || 0, lim = +s.get('limit') || 1000; return j(s.get('updated_at') ? [] : FX.places.slice(off, off + lim)) }
      if (u.pathname.endsWith('/docs') && s.get('path') === 'eq.pub/app') return j([{path: 'pub/app', data: FX.pub, updated_at: FX.pubu}]);
      return j([]);
    });
    await q2.goto(new URL(base).origin + '/_x/admin/index.html');
    let msg = null; for (let i = 0; i < 30 && !msg; i++) { await q2.waitForTimeout(1000); msg = await q2.evaluate(() => sessionStorage.getItem('tk-outmsg') || (document.querySelector('.goutm') || {}).textContent || null).catch(() => null) }
    check(!cl2.length && out2.includes('local'), 'admin one login: a device reopening with an older login does not take the admin from a newer sign-in elsewhere (it is signed out)');
    check(!!msg && /أندرويد/.test(msg), 'admin one login: the «signed out» notice names the other device (' + (msg || 'none') + ')');
    check(!e2.length, 'admin one login (older login): no script errors' + (e2.length ? ' → ' + e2.slice(0, 3).join(' | ') : ''));
    await Promise.race([c2.close().catch(() => {}), new Promise(r => setTimeout(r, 10000))]); }
}
const fails = [];
const check = (ok, msg) => { console.log((ok ? 'PASS ' : 'FAIL ') + msg); if (!ok) fails.push(msg) };
(async () => {
  if (process.argv.includes('--refresh-sample')) { await refreshSample(); process.exit(0) }
  if (!LIVE) { try { const a = await sbGet('/rest/v1/places?select=id&limit=1'); check(a.length === 1, 'supabase: places table answers (1 row)') } catch (e) { check(false, 'supabase: places table answers → ' + e.message) } }
  /* 2026-12-12 (Ahmed «مافي صور جديدة صارلك اسبوع»): the nightly photo run must stay scheduled and its matcher must keep sure matches only */
  try { require('child_process').execFileSync('python3', [path.join(ROOT, 'tools', 'photos', 'daily_wd.py'), '--selftest'], {stdio: 'pipe'}); check(true, 'daily photos: schedule + matcher') } catch (e) { check(false, 'daily photos: schedule + matcher → ' + String(e.stderr || e.message).slice(-300)) }
  /* 2026-12-12 security (Ahmed: security first): the admin page can be read by anyone before login, so its built-in review rows
     must not name the social accounts places came from (the real list loads from the server only after login) */
  { const A = fs.readFileSync(path.join(ROOT, DIR === '.' ? '' : DIR, 'admin', 'index.html'), 'utf8'), m = A.match(/\n review:\[\{.*/);
    const named = m ? (m[0].match(/"src": "[^"]+"/g) || []) : [];
    const known = ['salmaninho', 'kwtplaces_', 'oalkhaldiii', 'fahadtrips', 'gourmet_kwt', 'dr.dokhi'].filter(h => A.includes(h));
    check(!named.length && !known.length, 'admin security: the page before login names no source accounts' + (named.length || known.length ? ' → ' + named.slice(0, 3).concat(known).join(', ') : ''));
    check(!/sb_secret_|service_role"|"service_role|sk-ant-|GOOGLE_PLACES_KEY/.test(A), 'admin security: no server keys in the admin page'); }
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
    // ---- Google photos (2026-12-11, Ahmed «شغل صور قوقل»): on by default, admin «gphoto:false» still turns them off; list photos carry the author credit ----
    { const r = await p.evaluate(() => { const c0 = S.promoCfg; const on = gphOn(); S.promoCfg = Object.assign({}, c0 || {}, {gphoto: false}); const offR = window.TK_STAGING ? null : gphOn(); S.promoCfg = c0;
        const id = 'zz_gcr_test'; IMG['gg_' + id + '_0'] = 'data:image/gif;base64,R0lGODlhAQABAAAAACw='; GPC[id] = [{by: 'Test Author'}];
        const box = document.createElement('div'); box.innerHTML = `<button class="card" data-gp="${id}"></button><button class="row" data-gp="${id}"><span class="th"></span></button>`; document.body.appendChild(box);
        gphPatch(id); const cc = box.querySelector('.card .gcr'), tc = box.querySelector('.th .gcr'); const out = {on, offR, card: cc && cc.textContent, th: tc && tc.textContent}; box.remove(); delete IMG['gg_' + id + '_0']; delete GPC[id]; return out });
      check(r.on === true, 'google photos: on by default in the real app');
      if (r.offR !== null) check(r.offR === false, 'google photos: admin switch off (gphoto:false) turns them off');
      /* 2026-12-11: «العالم الصغير» matched its parking lot; Ahmed's phone used the whole daily allowance on calls that never finished */
      const m = await p.evaluate(() => { const P0 = {en: 'Little World', n: 'العالم الصغير', ll: [29.34, 48.0]}, L = (dn, la, lo) => ({displayName: dn, location: {lat: () => la, lng: () => lo}});
        const a = gPick(P0, [L('Little World Kuwait International Fairground Parking', 29.34, 48.0)]), b = gPick(P0, [L('Little World Kuwait International Fairground Parking', 29.34, 48.0), L('العالم الصغير', 29.341, 48.001)]),
          c = gPick(P0, [L('Little World', 29.9, 47.5)]), d = gPick({en: 'Aventura Mall', n: 'مجمع أفنتورا'}, [L('Aventura Mall', 29.1, 48.1)]);
        const k0 = localStorage.getItem('tk-gq2'), e0 = GD.err.length; localStorage.removeItem('tk-gq2'); GD.err.length = 5; const stop = gBudget(); GD.err.length = e0; const go = gBudget(); if (k0) localStorage.setItem('tk-gq2', k0); else localStorage.removeItem('tk-gq2');
        return {park: a, exact: b && b.displayName, far: c, nopin: d && d.displayName, stop, go} });
      check(m.park === null && m.exact === 'العالم الصغير', 'google photos: a parking/gate spot is never taken for the place, the exact name wins');
      check(m.far === null && m.nopin === 'Aventura Mall', 'google photos: a match more than 3 km from our pin is refused (places without a pin still match by name)');
      check(m.stop === false && m.go === true, 'google photos: after 5 Google errors the phone stops calling (daily allowance not burnt)');
      check(r.card === 'Test Author · Google' && r.th === 'Test Author', `google photos: list card + thumb show the photo author credit (${r.card} / ${r.th})`) }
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
      // search box keeps spaces (2026-12-11, Ahmed «بالبحث مو قادر احط مسافه»: the box was redrawn with the trimmed text)
      { const {c, q, e} = await nearPage(QURAIN);
        await q.evaluate(() => { S.tab = 'home'; S.q = ''; S.view = null; render(1) });
        const inp = await q.$('#q');
        if (!inp) check(false, 'search: home search box found');
        else { await q.evaluate(() => { window.__rn = 0; const r0 = render; render = function () { window.__rn++; return r0.apply(this, arguments) } });
          await inp.click(); await q.keyboard.type('souq '); await q.waitForTimeout(400); await q.keyboard.type('al'); await q.waitForTimeout(400);
          const rn = await q.evaluate(() => window.__rn);
          check(rn <= 3, `search: typing does not redraw the page on every key (redraws for 7 keys: ${rn}; was 7 → phone froze)`);
          const v = await q.evaluate(() => (document.querySelector('#q') || {}).value);
          check(v === 'souq al', `search: a space can be typed in the search box (got «${v}»)`);
          // holding ⌫ (key repeat every ~35 ms): the box must stay the same element and lose a letter per repeat (2026-12-11 «اثبت المسح ما يمسح»)
          await q.waitForTimeout(500); await q.evaluate(() => { document.querySelector('#q').__keep = 1 });
          for (let i = 0; i < 4; i++) { await q.keyboard.press('Backspace'); await q.waitForTimeout(35) }
          const hb = await q.evaluate(() => { const e = document.querySelector('#q'); return {same: !!e.__keep, v: e.value} });
          check(hb.same && hb.v === 'sou', `search: holding delete keeps deleting in the same box (got «${hb.v}», same box: ${hb.same})`);
          await q.waitForTimeout(500);
          const af = await q.evaluate(() => ({f: document.activeElement && document.activeElement.id, v: document.querySelector('#q').value, q: S.q}));
          check(af.f === 'q' && af.v === 'sou' && af.q === 'sou', 'search: after a pause the results update and the box keeps focus and text') }
        // Google photo credit on the big cards must not cover the heart / category pills (2026-12-11 «وقوقل ليش جذي طالع»)
        const ov = await q.evaluate(() => { let cd = document.querySelector('.hero button.card');
          if (!cd) { const h = document.createElement('div'); h.className = 'hero pad'; h.innerHTML = '<button class="card"><span class="glass chipw">معالم</span><span class="glass heart"></span><div class="ct"><b>فيلا شمس</b><small>جديد</small></div></button>'; (document.querySelector('.pad') || document.body).after(h); cd = h.querySelector('button.card'); cd.scrollIntoView() }
          const g = document.createElement('span'); g.className = 'gcr gcrc'; g.dir = 'ltr'; g.textContent = 'anwar almotairi · Google'; cd.appendChild(g);
          const r = g.getBoundingClientRect(), R = cd.getBoundingClientRect(); if (R.bottom - r.bottom > 2 || r.height > 12) return 'not a thin strip on the bottom edge'; const hit = [...cd.querySelectorAll('.chipw,.heart,.ct')].filter(x => x !== g && !x.contains(g)).some(x => { const o = x.getBoundingClientRect(); return o.width && r.left < o.right && r.right > o.left && r.top < o.bottom && r.bottom > o.top });
          return hit ? 'overlap' : 'ok' });
        await q.screenshot({path: '/tmp/smoke-gcr.png'}).catch(() => {});
        check(ov === 'ok', `cards: Google photo credit is a thin strip on the bottom edge, not over the photo, pills or name (${ov})`);
        check(!e.length, 'search: no script errors' + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
        await c.close() }
    }
    // ---- real sign-in + «حذف الحساب» (2026-12-10, Google Play launch): code-only, Supabase Auth answered by fakes, never live ----
    {
      const UID = '00000000-0000-4000-8000-0000000000aa', QURAIN = [29.198, 48.073];
      const sess = meta => ({access_token: 'FAKE_AT', refresh_token: 'FAKE_RT', expires_in: 3600, token_type: 'bearer', user: {id: UID, email: 't@example.com', created_at: '2026-12-10T00:00:00Z', user_metadata: meta}});
      const authPage = async (state, extra) => {
        const c = await b.newContext({viewport: {width: 390, height: 844}, locale: 'ar-KW', geolocation: {latitude: QURAIN[0], longitude: QURAIN[1]}, permissions: ['geolocation']});
        const q = await c.newPage(); const e = []; q.on('pageerror', x => e.push(x.message));
        await q.addInitScript(([v, x]) => { try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('trekker', v); if (x) localStorage.setItem('tk-auth', x) } } catch (_) {} }, [JSON.stringify(state), extra ? JSON.stringify(extra) : '']);
        await mock(q);
        const calls = [];
        await q.route(SB.url + '/auth/v1/**', route => {
          const r = route.request(), u = new URL(r.url()), body = r.postDataJSON ? (() => { try { return r.postDataJSON() } catch (_) { return null } })() : null;
          calls.push({path: u.pathname, grant: u.searchParams.get('grant_type'), q: Object.fromEntries(u.searchParams), body, auth: r.headers()['authorization'] || '', method: r.method()});
          if (u.pathname.endsWith('/authorize')) return route.fulfill({status: 302, headers: {location: u.searchParams.get('redirect_to') + '?code=TESTCODE'}});
          if (u.pathname.endsWith('/token') && u.searchParams.get('grant_type') === 'pkce') return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(sess({full_name: 'Test User'}))});
          if (u.pathname.endsWith('/token') && u.searchParams.get('grant_type') === 'password') return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(sess({tk_name: 'Reviewer', tk_cc: 'SA'}))});
          return route.fulfill({status: 200, contentType: 'application/json', body: '{}'});
        });
        await q.goto(base + 'index.html');
        for (let i = 0; i < 40; i++) { if (await q.evaluate(() => typeof P !== 'undefined' && P.length > 50 && typeof A !== 'undefined').catch(() => false)) break; await q.waitForTimeout(1000) }
        await q.waitForTimeout(800); await q.evaluate(() => { try { while (document.querySelector('.scrim')) closeTop() } catch (_) {} });
        return {c, q, e, calls};
      };
      const base0 = {introDone: true, locSet: 1, locOK: true, home: 'KW', cur: 'KW', dialect: 'KW'};
      // A: an old fake sign-in is signed out; the sign-in sheet has real Google + test-account email, no fake WhatsApp/Apple; Google round trip works
      { const {c, q, e, calls} = await authPage({...base0, signed: true, user: {name: 'Old', via: 'Google'}});
        check(await q.evaluate(() => !S.signed), 'sign-in: an old fake sign-in (no real session) is signed out');
        const sh = await q.evaluate(() => { S.uTerms = {v: uVer(), ts: Date.now()}; save(); A.signin('x'); const d = document.querySelector('.scrim:last-of-type') || document;
          return {wa: !!document.querySelector('.scrim .btn.wa'), ap: !!document.querySelector('.scrim .btn.ap'), gg: !!document.querySelector('.scrim .btn.gg'), mail: !!document.querySelector('.scrim .tkmail')} });
        check(sh.gg && sh.mail && !sh.wa && !sh.ap, `sign-in: sheet shows Google + email login only (google ${sh.gg}, email ${sh.mail}, whatsapp ${sh.wa}, apple ${sh.ap})`);
        await q.evaluate(s => document.querySelector(s).click(), '.scrim .btn.gg');
        let ok = false; for (let i = 0; i < 20 && !ok; i++) { await q.waitForTimeout(500); ok = await q.evaluate(() => !!document.querySelector('#nm')).catch(() => false) }
        const az = calls.find(x => x.path.endsWith('/authorize')), tk = calls.find(x => x.grant === 'pkce');
        check(!!az && az.q.provider === 'google' && az.q.code_challenge_method === 's256' && (az.q.code_challenge || '').length >= 43, 'sign-in: Google button goes to Supabase Google sign-in with PKCE');
        check(!!tk && tk.body && tk.body.auth_code === 'TESTCODE' && (tk.body.code_verifier || '').length >= 43, 'sign-in: the returned code is swapped for a session with the kept secret');
        check(ok && await q.evaluate(() => document.querySelector('#nm').value === 'Test User' && !/code=/.test(location.search)), 'sign-in: new Google user gets the name/country step with the Google name, code removed from the address');
        await q.evaluate(() => { A.pickC('QA', document.querySelector('#cl button')); A.finish() }); await q.waitForTimeout(800);
        const st = await q.evaluate(UID => ({s: S.signed, uid: S.uid === UID, au: !!JSON.parse(localStorage.getItem('tk-auth') || 'null'), home: S.home}), UID);
        const up = calls.find(x => x.path.endsWith('/auth/v1/user') && x.method === 'PUT');
        check(st.s && st.uid && st.au, 'sign-in: after the last step the user is signed in with the real account id');
        check(!!up && up.auth === 'Bearer FAKE_AT' && up.body && up.body.data && up.body.data.tk_cc === 'QA' && up.body.data.tk_name === 'Test User', 'sign-in: name and country are saved on the account');
        // «حذف الحساب»: server call with the user's own token, then nothing of the user is left on the phone
        await q.evaluate(() => { S.saved.add(P[0].id); S.trip = [P[1].id]; S.rated = {[P[0].id]: {s: 5, t: 'x'}}; save(); A.tab('me') });
        const hasDel = await q.evaluate(() => !!document.querySelector('.tkdel'));
        check(hasDel, 'delete account: «حذف الحساب» shows in «حسابي» when signed in');
        let rpc = null; await q.route(SB.url + '/rest/v1/rpc/tk_delete_me', route => { rpc = route.request().headers()['authorization']; route.fulfill({status: 200, contentType: 'application/json', body: '"deleted"'}) });
        await q.evaluate(s => document.querySelector(s).click(), '.tkdel'); await q.waitForTimeout(300); await q.evaluate(s => document.querySelector(s).click(), '#tkdy');
        let gone = null; for (let i = 0; i < 20 && !gone; i++) { await q.waitForTimeout(500); gone = await q.evaluate(() => typeof S !== 'undefined' && document.querySelector('.modal') && /تم حذف حسابك/.test(document.querySelector('.modal').textContent) ? {s: S.signed, saved: S.saved.size, trip: (S.trip || []).length, rated: Object.keys(S.rated || {}).length, au: localStorage.getItem('tk-auth'), uid: S.uid || null} : null).catch(() => null) }
        check(rpc === 'Bearer FAKE_AT', 'delete account: the server delete runs with the user\'s own token');
        check(!!gone && !gone.s && !gone.saved && !gone.trip && !gone.rated && !gone.au && !gone.uid, 'delete account: signed out, saved/outings/ratings/session wiped, «تم حذف حسابك» shown' + (gone ? '' : ' (no modal)'));
        check(!e.length, 'sign-in/delete: no script errors' + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
        await c.close() }
      // B: the server refuses the delete → nothing is wiped and the user is told
      { const {c, q, e} = await authPage({...base0, signed: true, uid: UID, user: {name: 'T', via: 'Google'}, saved: ['x1']}, {at: 'FAKE_AT', rt: 'FAKE_RT', exp: Date.now() + 3e6, uid: UID});
        await q.route(SB.url + '/rest/v1/rpc/tk_delete_me', route => route.fulfill({status: 500, contentType: 'application/json', body: '{"message":"boom"}'}));
        await q.evaluate(() => { A.tab('me') }); await q.evaluate(s => document.querySelector(s).click(), '.tkdel'); await q.waitForTimeout(300); await q.evaluate(s => document.querySelector(s).click(), '#tkdy'); await q.waitForTimeout(1500);
        const r = await q.evaluate(() => ({s: S.signed, au: !!localStorage.getItem('tk-auth'), saved: S.saved.size}));
        check(r.s && r.au && r.saved === 1, 'delete account: when the server fails nothing is wiped');
        check(!e.length, 'delete (server fails): no script errors' + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
        await c.close() }
      // C: Google Play reviewer test account (email + password) signs straight in with its saved country
      { const {c, q, e, calls} = await authPage(base0);
        await q.evaluate(() => { S.uTerms = {v: uVer(), ts: Date.now()}; A.signin('x') }); await q.evaluate(s => document.querySelector(s).click(), '.scrim .tkmail'); await q.waitForTimeout(300);
        await q.evaluate(() => { document.querySelector('#tkem').value = 'review@gotrekker.app'; document.querySelector('#tkpw').value = 'pw' }); await q.evaluate(s => document.querySelector(s).click(), '#tkgo'); await q.waitForTimeout(1200);
        const r = await q.evaluate(() => ({s: S.signed, n: S.user && S.user.name, h: S.home}));
        const pw = calls.find(x => x.grant === 'password');
        check(!!pw && pw.body && pw.body.email === 'review@gotrekker.app' && r.s && r.n === 'Reviewer' && r.h === 'SA', 'sign-in: reviewer email login signs in with the saved name and country');
        check(!e.length, 'reviewer login: no script errors' + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
        await c.close() }
    }
    // ---- no mixed languages (2026-12-11, Ahmed «تبي تفشلني»): English app showed «عشان نطلع لك Places القريبة منك فعلًا. Now…» and «لاحقًا» ----
    // Strings added without an English entry are translated word by word. Code-only, fixed sample: English mode must show no Arabic on the
    // main screens, the location sheet (all 3 cases), the «قريب منك» note, tabs, a place page and sign-in; Arabic mode must not show half-English text.
    {
      const seen = async (q, ar) => q.evaluate(ar => { const out = new Set(), AR = /[؀-ۿ]/, OKEN = /^(Trekker|GPS|Google|Maps|gotrekker\.app|STAGING|km|Wi-Fi|WhatsApp|KWD)$/;
        const vis = e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
        const bad = t => ar ? AR.test(t) && (t.match(/[A-Za-z][A-Za-z.\-]+/g) || []).some(w => !OKEN.test(w)) : AR.test(t);
        const scope = ar ? document.querySelectorAll('.localert,.nearnote,.scrim .stack,nav,.tabbar') : [document.body];
        scope.forEach(r => { const w = document.createTreeWalker(r, NodeFilter.SHOW_TEXT); let n; while (n = w.nextNode()) { const p = n.parentElement, t = n.nodeValue.trim();
          if (t && p && !/^(SCRIPT|STYLE|TEXTAREA)$/.test(p.nodeName) && !p.closest('[data-noi18n]') && vis(p) && bad(t)) out.add(t.slice(0, 90)) } });
        if (!ar) document.querySelectorAll('[placeholder],[aria-label],[title]').forEach(e => ['placeholder', 'aria-label', 'title'].forEach(a => { const v = e.getAttribute(a); if (v && AR.test(v) && vis(e)) out.add('@' + a + ' ' + v.slice(0, 60)) }));
        return [...out] }, ar);
      for (const L of ['en', 'ar']) {
        const c = await b.newContext({viewport: {width: 390, height: 844}, locale: L === 'en' ? 'en-GB' : 'ar-KW'}), q = await c.newPage(), e = []; q.on('pageerror', x => e.push(x.message));
        await q.addInitScript(([l, v]) => { try { if (!sessionStorage.getItem('sd')) { sessionStorage.setItem('sd', '1'); localStorage.setItem('tk-lang', l); localStorage.setItem('trekker', v) } } catch (_) {} }, [L, JSON.stringify({introDone: true, locSet: 1, locOK: true, home: 'KW', cur: 'KW', dialect: 'KW'})]);
        await mock(q); await q.goto(base + 'index.html');
        for (let i = 0; i < 40; i++) { if (await q.evaluate(() => typeof P !== 'undefined' && P.length > 1000).catch(() => false)) break; await q.waitForTimeout(1000) }
        await q.waitForTimeout(800);
        const steps = [['location sheet (off)', "S.locOK=false;S.gll=null;S.geoBusy=0;S.tab='home';S.scope='near';S.view=null;render(1);LOC_ALERT=0;locAlert(1)"],
          ['location sheet (blocked)', "S.locOK=true;S.geoErr=1;S.gll=null;render(1);LOC_ALERT=0;locAlert(1)"], ['location sheet (no fix)', "S.geoErr=2;render(1);LOC_ALERT=0;locAlert(1)"],
          ['near note (finding)', 'S.geoBusy=1;render(1)'], ['map', "S.geoBusy=0;A.tab('map')"], ['outing', "A.tab('trip')"], ['account', "A.tab('me')"], ['home', "A.tab('home')"],
          ['place page', 'A.open(P.find(p=>p.cc==="KW").id)'], ['sign-in', "A.signin('x')"]];
        /* 2026-12-11 Ahmed «ليش كأن في مربع عند الحواف»: the country/city picker list is see-through, so it must not carry the glass blur (it drew a square box) */
        if (L === 'en') { await q.evaluate(() => { try { A.locStep() } catch (_) {} }); await q.waitForTimeout(500);
          const bf = await q.evaluate(() => { const l = document.querySelector('.list.lpl'); if (!l) return 'no list'; const c = getComputedStyle(l); return (c.backdropFilter || c.webkitBackdropFilter || 'none') });
          check(bf === 'none', `country picker: list has no square glass box behind it (backdrop-filter ${bf})`);
          await q.evaluate(() => { try { let i = 0; while (document.querySelector('.scrim') && i++ < 10) closeTop() } catch (_) {} }) }
        const found = {};
        for (const [k, js] of steps) { await q.evaluate(() => { try { let i = 0; while (document.querySelector('.scrim') && i++ < 10) closeTop() } catch (_) {} }); await q.evaluate(js).catch(() => {}); await q.waitForTimeout(400);
          for (const t of await seen(q, L === 'ar')) (found[t] = found[t] || k) }
        const list = Object.entries(found).map(([t, k]) => `«${t}» (${k})`);
        check(!list.length, L === 'en' ? `languages: English app shows no Arabic${list.length ? ' → ' + list.slice(0, 6).join(' | ') : ''}` : `languages: Arabic location sheet/note/tabs show no half-English text${list.length ? ' → ' + list.slice(0, 6).join(' | ') : ''}`);
        check(!e.length, `languages (${L}): no script errors` + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
        await c.close() }
    }
    // ---- Android back button (2026-12-11, Ahmed «وين اختفت»): target SDK 36 made Android 13+ skip onBackPressed, so back left the app at once ----
    // Must stay: back = previous screen in the app, and on the home screen «تبي تطلع من Trekker؟». Code-only (APK source + page, no device).
    {
      const J = fs.readFileSync(path.join(ROOT, 'android/app/src/main/java/app/gotrekker/trekker/MainActivity.java'), 'utf8');
      const M = fs.readFileSync(path.join(ROOT, 'android/app/src/main/AndroidManifest.xml'), 'utf8');
      check(/registerOnBackInvokedCallback\([^)]*handleBack/.test(J) && /enableOnBackInvokedCallback="true"/.test(M) && /onBackPressed\(\)\s*\{\s*handleBack\(\)/.test(J) && /TK_BACK/.test(J.slice(J.indexOf('void handleBack'))),
        'android back: APK sends the back key to TK_BACK on Android 13-16 (OnBackInvokedCallback) and older (onBackPressed)');
      const c = await b.newContext({viewport: {width: 390, height: 844}}), q = await c.newPage(), e = []; q.on('pageerror', x => e.push(x.message));
      await q.addInitScript(v => { window.TkAndroid = {exit() { window.__exited = 1 }}; try { if (!sessionStorage.getItem('bk')) { sessionStorage.setItem('bk', '1'); localStorage.setItem('trekker', v) } } catch (_) {} }, JSON.stringify({introDone: true, locSet: 1, locOK: true, home: 'KW', cur: 'KW', dialect: 'KW'}));
      await mock(q); await q.goto(base + 'index.html');
      for (let i = 0; i < 40; i++) { if (await q.evaluate(() => typeof P !== 'undefined' && P.length > 1000).catch(() => false)) break; await q.waitForTimeout(1000) }
      await q.waitForTimeout(800);
      const r = await q.evaluate(async () => { const w = t => new Promise(r => setTimeout(r, t)), o = {};
        try { let i = 0; while (document.querySelector('.scrim') && i++ < 10) closeTop() } catch (_) {}
        A.tab('me'); await w(300); o.tab = TK_BACK() && S.tab === 'home' && !document.querySelector('.scrim');
        A.open(P.find(p => p.cc === 'KW').id); await w(400); o.page = TK_BACK() && !S.page && !document.querySelector('#pg');
        o.ask = TK_BACK() && /Trekker/.test((document.querySelector('.scrim .modal') || {}).textContent || '') && !window.__exited;
        o.cancel = TK_BACK() && !document.querySelector('.scrim') && !window.__exited;
        return o });
      check(r.tab, 'android back: from another tab goes back to home');
      check(r.page, 'android back: closes the place page');
      check(r.ask, 'android back: on the home screen asks «تبي تطلع من Trekker؟» (does not close the app)');
      check(r.cancel, 'android back: pressing back again on that question just closes it');
      check(!e.length, 'android back: no script errors' + (e.length ? ' → ' + e.slice(0, 3).join(' | ') : ''));
      await c.close()
    }
    // ---- admin ----
    const a = await b.newPage({viewport: {width: 1280, height: 800}});
    const aerr = []; a.on('pageerror', e => aerr.push(e.message));
    await mock(a);
    await a.goto(base + 'admin/index.html');
    await a.waitForTimeout(6000);
    check(await a.evaluate(() => { const g = document.getElementById('gate'); return !!g && !g.hidden && !!document.querySelector('#gem,#gpw') }), 'admin: login screen shows');
    check(!aerr.length, 'admin: no script errors' + (aerr.length ? ' → ' + aerr.slice(0, 3).join(' | ') : ''));
    await adminSpeed(b, base);
    await adminOneLogin(b, base);
  } finally { await b.close(); srv.close() }
  console.log(fails.length ? `\n${fails.length} check(s) failed` : '\nall checks passed');
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1) });
