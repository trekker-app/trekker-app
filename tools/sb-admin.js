/* Trekker admin on gotrekker.app: stands in for the Claude artifact database (claude.use('db'|'assets'))
   using Supabase. Data lives in table "docs" (one row per document path) and photos in bucket "assets".
   Nothing secret is in this file: access is enforced by Supabase row-level security and the admin login. */
(function(){
  if (window.claude) return;
  window.TK_RECOVERY = /type=recovery/.test(location.hash);
  const CFG = window.TK_SB || {};
  const sb = window.supabase.createClient(CFG.url, CFG.key, {auth: {persistSession: true, autoRefreshToken: true}});
  window.TK_SBC = sb;
  let authed; const authReady = new Promise(r => authed = r);
  /* data is opened only once the session has every check it needs (password, and the authenticator code when set up) */
  async function full(s) { if (!s) return; try { const {data} = await sb.auth.mfa.getAuthenticatorAssuranceLevel(); if (data && data.nextLevel === 'aal2' && data.currentLevel !== 'aal2') return } catch (e) {} authed(s) }
  window.TK_AAL_OK = async () => { try { const {data} = await sb.auth.mfa.getAuthenticatorAssuranceLevel(); return !(data && data.nextLevel === 'aal2' && data.currentLevel !== 'aal2') } catch (e) { return true } };
  sb.auth.getSession().then(({data}) => { if (data && data.session) full(data.session) });
  sb.auth.onAuthStateChange((ev, s) => { if (s) setTimeout(() => full(s), 0) });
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
      const had = cache.has(row.path); cache.set(row.path, row.data); emit(row.path, row.data, had ? 'modified' : 'added');
    }).subscribe();
  }
  async function loadPrefix(prefix, exact) {
    const q = sb.from('docs').select('path,data');
    const {data, error} = exact ? await q.eq('path', prefix) : await q.like('path', prefix + '/%');
    if (error) throw error;
    (data || []).forEach(r => { if (exact || parent(r.path) === prefix) cache.set(r.path, r.data) });
  }
  async function put(path, data) {
    const {error} = await sb.from('docs').upsert({path, coll: parent(path), data, updated_at: new Date().toISOString()});
    if (error) throw error;
    const had = cache.has(path); cache.set(path, clone(data)); emit(path, clone(data), had ? 'modified' : 'added');
  }
  const doc = path => ({
    id: leaf(path), path,
    set: v => put(path, clone(v)),
    async update(v) { const cur = cache.has(path) ? cache.get(path) : null; return put(path, Object.assign({}, cur || {}, clone(v))) },
    async delete() { const {error} = await sb.from('docs').delete().eq('path', path); if (error) throw error; cache.delete(path); emit(path, null, 'removed') },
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
