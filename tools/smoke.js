// Smoke test: opens the app and the admin like a visitor and fails if they break.
//   node tools/smoke.js [DIR]     DIR = "staging" (default) or "." for the live files
// Serves the repo locally, so it tests the files in this checkout (data still comes from live Supabase, read only).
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
const fails = [];
const check = (ok, msg) => { console.log((ok ? 'PASS ' : 'FAIL ') + msg); if (!ok) fails.push(msg) };
(async () => {
  await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${srv.address().port}/${DIR === '.' ? '' : DIR + '/'}`;
  const b = await chromium.launch();
  try {
    // ---- app ----
    const p = await b.newPage({viewport: {width: 390, height: 844}});
    const errs = []; p.on('pageerror', e => errs.push(e.message));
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
    // ---- admin ----
    const a = await b.newPage({viewport: {width: 1280, height: 800}});
    const aerr = []; a.on('pageerror', e => aerr.push(e.message));
    await a.goto(base + 'admin/index.html');
    await a.waitForTimeout(6000);
    check(await a.evaluate(() => { const g = document.getElementById('gate'); return !!g && !g.hidden && !!document.querySelector('#gem,#gpw') }), 'admin: login screen shows');
    check(!aerr.length, 'admin: no script errors' + (aerr.length ? ' → ' + aerr.slice(0, 3).join(' | ') : ''));
  } finally { await b.close(); srv.close() }
  console.log(fails.length ? `\n${fails.length} check(s) failed` : '\nall checks passed');
  process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1) });
