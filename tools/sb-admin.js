/* Trekker admin on gotrekker.app: stands in for the Claude artifact database (claude.use('db'|'assets'))
   using Supabase. Data lives in table "docs" (one row per document path) and photos in bucket "assets".
   Nothing secret is in this file: access is enforced by Supabase row-level security and the admin login. */
(function(){
  if (window.claude) return;
  window.TK_RECOVERY = /type=recovery/.test(location.hash);
  const CFG = window.TK_SB || {};
  /* staging: the admin's own saved state lives in memory only, so it can never mix into the live admin
     (both share one browser storage on this site). The login session still uses the real storage. */
  const realLS = window.localStorage;
  if (window.TK_STAGING) {
    const m = new Map();
    const mem = {getItem: k => m.has(String(k)) ? m.get(String(k)) : null, setItem: (k, v) => { m.set(String(k), String(v)) }, removeItem: k => { m.delete(String(k)) },
      clear: () => m.clear(), key: i => [...m.keys()][i] ?? null, get length() { return m.size }};
    try { Object.defineProperty(window, 'localStorage', {value: mem, configurable: true}) } catch (e) { console.warn('staging storage', e) }
  }
  /* 2026-12-10 (Ahmed: sign-in showed «No response. Close the page and open it again»): supabase-js waits for a lock shared by every tab of the
     browser, with no time limit, so one stuck admin tab (or a frozen phone tab) blocked signing in everywhere. Each tab now locks only itself. */
  const sb = window.supabase.createClient(CFG.url, CFG.key, {auth: {persistSession: true, autoRefreshToken: true, storage: realLS, lock: (n, t, fn) => fn()}});
  window.TK_SBC = sb;
  let authed; const authReady = new Promise(r => authed = r);
  /* data is opened only once the session has every check it needs (password, and the authenticator code when set up) */
  async function full(s) { if (!s) return; try { const {data} = await sb.auth.mfa.getAuthenticatorAssuranceLevel(); if (data && data.nextLevel === 'aal2' && data.currentLevel !== 'aal2') return } catch (e) {} authed(s) }
  window.TK_AAL_OK = async () => { try { const {data} = await sb.auth.mfa.getAuthenticatorAssuranceLevel(); return !(data && data.nextLevel === 'aal2' && data.currentLevel !== 'aal2') } catch (e) { return true } };
  /* auto sign-out after 20 minutes with no use (Ahmed 2026-12-01), so an old open tab never works on stale data */
  const IDLE = 20 * 60 * 1000, IK = 'tk-idle';
  /* 2026-12-12 (Ahmed «trust device … بس بال apk»): on a phone trusted in the Android admin app (window.TK_APK, set by the app),
     the app itself locks with fingerprint / face (on every start, after 1 min away, after 20 min without use), so the
     20-minute sign-out is skipped there. Trust ends after 30 days in the app; then this rule applies again. */
  const TRUSTED = () => !!(window.TK_APK && window.TK_APK.trusted);
  const lastUse = () => { try { return +localStorage.getItem(IK) || 0 } catch (e) { return 0 } };
  let _iw = 0; const markUse = () => { const n = Date.now(); if (n - _iw < 15000) return; _iw = n; try { localStorage.setItem(IK, String(n)) } catch (e) {} };
  let _out = false;
  /* sign out that always works: ask the server, then always drop the local session too (a failed server call used to leave you logged in) */
  window.TK_LOGOUT = async (msg) => {
    if (_out) return; _out = true;
    /* 2026-12-12: first send what is still waiting to be saved (approvals etc.), at most 8 s, while this login still works */
    try { if (window.TK_FLUSH_ALL) await Promise.race([TK_FLUSH_ALL(), new Promise(r => setTimeout(r, 8000))]) } catch (e) {}
    /* 2026-12-11 (Ahmed «ادش من جهازي الثالث يفتح و يطردني»): this used signOut() = scope "global", which ends the login on EVERY device,
       so the device that was signing out (kicked, idle 20 min, «خروج») also threw out the device that had just signed in.
       Sign out ONLY this device; the server ends just this login. The keys below are removed anyway (a stuck auth call can hang). */
    try { await Promise.race([sb.auth.signOut({scope: 'local'}), new Promise(r => setTimeout(r, 4000))]) } catch (e) {}
    try { Object.keys(localStorage).filter(k => /^sb-.*-auth-token$/.test(k) || k === IK || k === 'tk-sid' || k === 'tk-sids').forEach(k => localStorage.removeItem(k)) } catch (e) {}
    if (msg) try { sessionStorage.setItem('tk-outmsg', msg) } catch (e) {}
    location.reload();
  };
  const idleOut = () => TK_LOGOUT('سُجّل خروجك تلقائياً بعد 20 دقيقة دون استخدام');
  /* one admin at a time (Ahmed 2026-12-01): a new login signs every other device out */
  const SID = 'tk-sid', mySid = () => { try { return localStorage.getItem(SID) || '' } catch (e) { return '' } };
  /* the login (Supabase session id) the device's claim belongs to: a claim left over from an older login on this device
     (ended from another device while this one was closed) must not kick the fresh login out right after it opens (2026-12-11) */
  const sessOf = s => { try { return JSON.parse(atob(s.access_token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).session_id || '' } catch (e) { return '' } };
  const claimSess = () => { try { return localStorage.getItem('tk-sids') || '' } catch (e) { return '' } };
  /* which kind of device holds the admin (shown in the «signed out» notice, so it is clear where the other login came from) */
  const devName = () => { const u = navigator.userAgent || '';
    return /TrekkerAdminAndroid/.test(u) ? 'تطبيق الأدمن للأندرويد' : /Electron/.test(u) ? 'برنامج الأدمن للابتوب' : /Android/.test(u) ? 'متصفح أندرويد'
      : /iPhone|iPad/.test(u) ? 'متصفح آيفون' : /Windows/.test(u) ? 'متصفح ويندوز' : /Mac OS/.test(u) ? 'متصفح ماك' : 'متصفح' };
  window.TK_CLAIM = async (sess) => {
    if (window.TK_STAGING) return;   /* the read-only staging admin never takes over the live admin's login */
    const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
    try { localStorage.setItem(SID, id); localStorage.setItem('tk-sids', sess || '') } catch (e) {}
    try { await sb.from('docs').upsert({path: 'st/login', coll: 'st', data: {sid: id, ts: Date.now(), dev: devName()}, updated_at: new Date().toISOString()}) } catch (e) {}
    try { await sb.auth.signOut({scope: 'others'}) } catch (e) {}
  };
  const kickMsg = d => 'دخل أحدهم إلى الأدمن من جهاز آخر، فسُجّل خروجك من هنا' + (d && d.dev ? ' (' + d.dev + ')' : '');
  const kickIf = d => { const sid = d && d.sid; if (sid && mySid() && sid !== mySid()) TK_LOGOUT(kickMsg(d)) };
  const loginCheck = async () => { try { const {data} = await sb.from('docs').select('data').eq('path', 'st/login').maybeSingle(); if (data) kickIf(data.data) } catch (e) {} };
  /* when this login was made (newest sign-in step: password or 2-step code), from the session itself */
  const authAt = s => { try { const p = JSON.parse(atob(s.access_token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))); return Math.max(0, ...(p.amr || []).map(a => +a.timestamp || 0)) * 1000 } catch (e) { return 0 } };
  if (!window.TK_STAGING) authReady.then(async s => {
    const ss = sessOf(s);
    /* 2026-12-12 (Ahmed, Android admin app: «يدش ويطلعني … دخل أحدهم»): a device that only REOPENED with an OLDER login
       (its claim lost or from before) claimed the admin again and threw out the login just made elsewhere.
       Now a login older than the current claim is the one signed out; only a newer sign-in takes the admin. */
    if (!mySid() || !ss || claimSess() !== ss) {
      let cur = null; try { const {data} = await sb.from('docs').select('data').eq('path', 'st/login').maybeSingle(); cur = data && data.data } catch (e) {}
      const at = authAt(s);
      if (cur && cur.sid && cur.ts && at && at < cur.ts - 120000) { TK_LOGOUT(kickMsg(cur)); return }
      await TK_CLAIM(ss);
    } else loginCheck();
    sb.channel('tk-login').on('postgres_changes', {event: '*', schema: 'public', table: 'docs', filter: 'path=eq.st/login'}, pl => kickIf(pl.new && pl.new.data)).subscribe();
    setInterval(loginCheck, 60000);
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') loginCheck() });
  });
  const idleCheck = () => sb.auth.getSession().then(({data}) => { if (data && data.session && !TRUSTED() && lastUse() && Date.now() - lastUse() > IDLE) idleOut() });
  ['pointerdown', 'keydown', 'wheel', 'touchstart', 'scroll'].forEach(e => addEventListener(e, markUse, {passive: true, capture: true}));
  /* use inside the embedded app pane counts too */
  const hookFrames = () => { document.querySelectorAll('iframe').forEach(f => { try { const w = f.contentWindow; if (!w || w.__tkIdle) return; w.__tkIdle = 1; ['pointerdown', 'keydown', 'wheel', 'touchstart', 'scroll'].forEach(e => w.addEventListener(e, markUse, {passive: true, capture: true})) } catch (e) {} }) };
  setInterval(() => { hookFrames(); idleCheck() }, 30000); setTimeout(hookFrames, 5000);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') idleCheck() });
  addEventListener('focus', idleCheck);
  sb.auth.getSession().then(({data}) => { if (!(data && data.session)) return; if (!TRUSTED() && lastUse() && Date.now() - lastUse() > IDLE) { idleOut(); return } markUse(); full(data.session) });
  sb.auth.onAuthStateChange((ev, s) => { if (s && !_out) { if (!TRUSTED() && lastUse() && Date.now() - lastUse() > IDLE) return; setTimeout(() => full(s), 0) } });
  window.TK_AUTH = authReady;

  const parent = p => p.split('/').slice(0, -1).join('/');
  const leaf = p => p.split('/').pop();
  const clone = v => JSON.parse(JSON.stringify(v == null ? null : v));
  const cache = new Map();            // path -> data
  const docL = new Map();             // path -> Set(fn)
  const colL = new Map();             // coll -> Set(fn)
  const snap = (path, data) => ({id: leaf(path), exists: data != null, data: () => clone(data), metadata: {hasPendingWrites: false}});
  const colSnap = (coll, changes) => {
    const docs = [...cache.entries()].filter(([p]) => parent(p) === coll).map(([p, d]) => snap(p, d));
    return {docs, size: docs.length, empty: !docs.length, docChanges: () => changes};
  };
  function emit(path, data, type) {
    (docL.get(path) || []).forEach(fn => { try { fn(snap(path, data)) } catch (e) { console.warn(e) } });
    const c = parent(path);
    (colL.get(c) || []).forEach(fn => { try { fn(colSnap(c, [{type, doc: snap(path, data)}])) } catch (e) { console.warn(e) } });
  }
  let live = false;
  function goLive() {
    if (live) return; live = true;
    sb.channel('docs-all').on('postgres_changes', {event: '*', schema: 'public', table: 'docs'}, pl => {
      if (pl.eventType === 'DELETE') { const p = pl.old && pl.old.path; if (!p) return; cache.delete(p); emit(p, null, 'removed'); return }
      const row = pl.new; if (!row || !row.path) return;
      if (!('data' in row) || row.data == null) { if (docL.has(row.path)) catchUp(); return }   // payload too big: fetch it
      if (row.updated_at) ver.set(row.path, row.updated_at);
      const had = cache.has(row.path); cache.set(row.path, row.data); emit(row.path, row.data, had ? 'modified' : 'added');
    }).subscribe();
  }
  const ver = new Map();               // path -> updated_at we last saw
  /* «Last saved» in the sidebar header (Ahmed 2026-12-09): the newest updated_at the admin already knows from its
     normal loads, realtime and catch-up. No extra request, so no extra server load or egress. */
  const _verSet = ver.set.bind(ver);
  ver.set = (k, v) => { const r = _verSet(k, v); clearTimeout(window._tkLsT); window._tkLsT = setTimeout(lastSaveDraw, 300); return r };
  /* 2026-12-09 (Ahmed approved a place and the time did not move): approvals/rejections go to table review_rows and
     published places to table places, not docs, so those saves report here too (TK_SAVED(iso) or TK_SAVED() = now). */
  let extraSave = 0;
  window.TK_SAVED = iso => { const t = iso ? Date.parse(iso) : Date.now(); if (t > extraSave) extraSave = t; clearTimeout(window._tkLsT); window._tkLsT = setTimeout(lastSaveDraw, 300) };
  window.TK_LASTSAVE = () => { let m = extraSave; ver.forEach(v => { const t = Date.parse(v); if (t > m) m = t }); return m };
  function lastSaveDraw() {
    const t = window.TK_LASTSAVE(), sm = document.querySelector('.side .brand small'); if (!t || !sm) return;
    let el = document.getElementById('tkLastSave');
    if (!el) { el = document.createElement('small'); el.id = 'tkLastSave'; el.className = 'lsv'; el.setAttribute('data-noi18n', ''); sm.after(el) }
    const en = !!(window.I18N && I18N.lang === 'en');
    const s = new Date(t).toLocaleString(en ? 'en-GB' : 'ar-KW-u-nu-latn', {day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit'});
    el.textContent = (en ? 'Last saved: ' : 'آخر حفظ: ') + s; el.title = new Date(t).toLocaleString(en ? 'en-GB' : 'ar-KW-u-nu-latn');
  }
  async function loadPrefix(prefix, exact) {
    const q = sb.from('docs').select('path,data,updated_at');
    const {data, error} = exact ? await q.eq('path', prefix) : await q.like('path', prefix + '/%');
    if (error) throw error;
    (data || []).forEach(r => { if (exact || parent(r.path) === prefix) { cache.set(r.path, r.data); ver.set(r.path, r.updated_at) } });
  }
  /* Catch-up (Ahmed 2026-12-01: laptop did not refresh after changes on the phone). Realtime drops big rows
     (free plan message limit) and misses changes while the laptop sleeps, so check the small updated_at column
     of the watched docs every minute and when the tab comes back, and fetch only what changed. */
  let polling = false;
  async function catchUp() {
    if (polling || document.visibilityState !== 'visible' || !docL.size) return; polling = true;
    try {
      const paths = [...docL.keys()];
      const {data, error} = await sb.from('docs').select('path,updated_at').in('path', paths);
      if (error) return;
      for (const r of data || []) {
        if (ver.has(r.path) && Date.parse(ver.get(r.path)) >= Date.parse(r.updated_at)) continue;
        await loadPrefix(r.path, true); emit(r.path, cache.get(r.path), 'modified');
      }
    } catch (e) { console.warn('catchUp', e) } finally { polling = false }
  }
  setInterval(catchUp, 60000);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') setTimeout(catchUp, 800) });
  /* staging admin (…/staging/admin/): shows the real data but never writes, so testing can't touch live places */
  const STAGE = !!window.TK_STAGING;
  async function put(path, data) {
    if (STAGE) { const had = cache.has(path); cache.set(path, clone(data)); emit(path, clone(data), had ? 'modified' : 'added'); return }
    const at = new Date().toISOString();
    const {error} = await sb.from('docs').upsert({path, coll: parent(path), data, updated_at: at});
    if (error) throw error;
    ver.set(path, at);
    const had = cache.has(path); cache.set(path, clone(data)); emit(path, clone(data), had ? 'modified' : 'added');
  }
  const doc = path => ({
    id: leaf(path), path,
    set: v => put(path, clone(v)),
    async update(v) { const cur = cache.has(path) ? cache.get(path) : null; return put(path, Object.assign({}, cur || {}, clone(v))) },
    async delete() { if (!STAGE) { const {error} = await sb.from('docs').delete().eq('path', path); if (error) throw error } cache.delete(path); emit(path, null, 'removed') },
    async get() { await loadPrefix(path, true); return snap(path, cache.has(path) ? cache.get(path) : null) },
    onSnapshot(fn, err) {
      if (!docL.has(path)) docL.set(path, new Set()); docL.get(path).add(fn);
      loadPrefix(path, true).then(() => { goLive(); fn(snap(path, cache.has(path) ? cache.get(path) : null)) }).catch(e => err && err(e));
      return () => docL.get(path).delete(fn);
    }
  });
  const collection = name => ({
    doc: id => doc(name + '/' + id),
    async add(v) { const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 8); await put(name + '/' + id, clone(v)); return doc(name + '/' + id) },
    onSnapshot(fn, err) {
      if (!colL.has(name)) colL.set(name, new Set()); colL.get(name).add(fn);
      loadPrefix(name, false).then(() => {
        goLive();
        const s = colSnap(name, []); s.docChanges = () => s.docs.map(d => ({type: 'added', doc: d})); fn(s);
      }).catch(e => err && err(e));
      return () => colL.get(name).delete(fn);
    }
  });
  const db = Object.freeze({doc, collection});
  const assets = Object.freeze({
    async upload(blob) {
      if (STAGE) return {id: 'stage' + Date.now().toString(36), url: URL.createObjectURL(blob), sizeBytes: blob.size, contentType: blob.type};
      const ext = ((blob.type || '').split('/')[1] || 'bin').replace('jpeg', 'jpg').replace(/[^a-z0-9]/g, '');
      const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
      const path = 'a/' + id + '.' + ext;
      const {error} = await sb.storage.from('assets').upload(path, blob, {contentType: blob.type || undefined, upsert: false});
      if (error) throw error;
      return {id, url: sb.storage.from('assets').getPublicUrl(path).data.publicUrl, sizeBytes: blob.size, contentType: blob.type};
    },
    async list() { return {assets: [], usage: {}} },
    async delete() {}
  });
  window.claude = {use: async name => {
    if (name === 'db') { await authReady; return db }
    if (name === 'assets') { await authReady; return assets }
    return null;
  }};
})();
