#!/usr/bin/env python3
"""Builds the public site from the two prototype files.

  python3 tools/build.py APP_HTML ADMIN_HTML           -> staging/ (test link, nothing reaches users)
  python3 tools/build.py APP_HTML ADMIN_HTML --live    -> the live site (only the "Publish staging" workflow should do this)

writes index.html (the app) and admin/index.html (the admin, behind a Supabase login).
Staging: https://trekker-app.github.io/trekker-app/staging/ (app) and .../staging/admin/ (admin, read-only:
it shows the real data but never saves anything). Publish to users with the GitHub Actions workflow
"Publish staging to live" (it runs the smoke test first).
Supabase project URL + publishable key come from tools/sb-config.json (both are public by design).
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = lambda *p: os.path.join(ROOT, *p)
args = [a for a in sys.argv[1:] if not a.startswith('--')]
LIVE = '--live' in sys.argv
app_src, admin_src = args[0], args[1]
OUT = ROOT if LIVE else T('staging')
O = lambda *p: os.path.join(OUT, *p)
cfg = json.load(open(T('tools', 'sb-config.json')))
CFG = ('<script>window.TK_SB=' + json.dumps({'url': cfg['url'], 'key': cfg['key']}) + ';' + ('window.TK_GM_KEY=' + json.dumps(cfg['gmaps']) + ';' if cfg.get('gmaps') else '')
       + 'window.TK_STAGING=/\\/staging\\//.test(location.pathname);</script>\n')
# Staging and live files are byte-for-byte the same; the page itself checks whether it runs under /staging/.
# So "Publish staging to live" only copies files, and what you tested is exactly what users get.
def stage_bar(text):
    return ('<script>if(window.TK_STAGING){const d=document.createElement("div");d.id="tk-stage";d.textContent=' + json.dumps(text, ensure_ascii=False) + ';'
            'd.style.cssText="position:fixed;z-index:2147483647;left:6px;top:calc(env(safe-area-inset-top,0px) + 4px);background:#f59e0b;color:#111;font:700 10px system-ui;padding:2px 8px;white-space:nowrap;border-radius:999px;pointer-events:none;opacity:.92";'
            'document.body.appendChild(d)}</script>\n')
app = open(app_src, encoding='utf8').read()
admin = open(admin_src, encoding='utf8').read()
# ---------- photos: embedded base64 images become files in img/ (loaded only when shown) ----------
import base64, hashlib, shutil
IMGDIR = O('img')
shutil.rmtree(IMGDIR, ignore_errors=True); os.makedirs(IMGDIR)
_EXT = {'jpeg': 'jpg', 'jpg': 'jpg', 'png': 'png', 'webp': 'webp', 'gif': 'gif', 'svg+xml': 'svg'}
_IMRX = re.compile(r'"([A-Za-z0-9_]+)": ?"data:image/(jpeg|jpg|png|webp|gif|svg\+xml);base64,([A-Za-z0-9+/=]+)"')
def externalize(html, prefix):
    def rep(m):
        key, typ, b64 = m.group(1), m.group(2), m.group(3)
        if len(b64) < 4000: return m.group(0)
        raw = base64.b64decode(b64); name = key + '.' + hashlib.sha1(raw).hexdigest()[:8] + '.' + _EXT[typ]
        fp = os.path.join(IMGDIR, name)
        if not os.path.exists(fp): open(fp, 'wb').write(raw)
        return '"%s": "%s%s"' % (key, prefix, name)
    return _IMRX.sub(rep, html)
app = externalize(app, 'img/')
_m = re.search(r'const APP_B64="([A-Za-z0-9+/=]+)"', admin)
if _m:
    _inner = externalize(base64.b64decode(_m.group(1)).decode('utf8'), '../img/')
    admin = admin[:_m.start(1)] + base64.b64encode(_inner.encode('utf8')).decode('ascii') + admin[_m.end(1):]
# 2026-12-10 admin speed fixes (embedded app preview + import name keys): tools/admin_speed.py
sys.path.insert(0, T('tools')); import admin_speed
admin = admin_speed.patch(admin)
print('photos', len(os.listdir(IMGDIR)), 'files', sum(os.path.getsize(os.path.join(IMGDIR, f)) for f in os.listdir(IMGDIR)) // 1024, 'KB')

bridge = open(T('tools', 'bridge.js'), encoding='utf8').read().replace('S.introDone=true;\n', '', 1)

# ---------- app ----------
APP_LOADER = r"""
<script>
/* Published content from the admin (Supabase table docs, row pub/app), applied with the same messages the admin uses. */
(function(){if(typeof REAL==='undefined'||!REAL)return;const C=window.TK_SB||{};if(!C.url||!C.key)return;
 let last=0;const apply=ms=>(ms||[]).forEach(m=>{try{window.postMessage(Object.assign({},m,{src:'trekker-admin'}),'*')}catch(e){}});
 /* 2026-12-03: places come from their own table (one row each); pub/app holds a {t:'pl'} marker where they go. Only places changed since the last visit are downloaded. */
 /* 2026-12-08: the places cache lives in IndexedDB. 14k places no longer fit in localStorage (shared ~5 MB with the admin): the save failed silently and the app showed only its built-in places. */
 const idb=()=>new Promise((ok,no)=>{try{const q=indexedDB.open('tk',1);q.onupgradeneeded=()=>q.result.createObjectStore('kv');q.onsuccess=()=>ok(q.result);q.onerror=()=>no(q.error)}catch(e){no(e)}});
 const idbGet=k=>idb().then(d=>new Promise((ok,no)=>{const q=d.transaction('kv').objectStore('kv').get(k);q.onsuccess=()=>{ok(q.result);d.close()};q.onerror=()=>{no(q.error);d.close()}}));
 const idbPut=(k,v)=>idb().then(d=>new Promise((ok,no)=>{const t=d.transaction('kv','readwrite');t.objectStore('kv').put(v,k);t.oncomplete=()=>{ok(true);d.close()};t.onerror=t.onabort=()=>{no(t.error);d.close()}}));
 const plN=c=>Object.keys(c.r).length;
 let plP=null;const plGet=()=>plP||(plP=(async()=>{try{const c=await idbGet('pl');if(c&&c.r&&plN(c))return c}catch(e){}
  try{const c=JSON.parse(localStorage.getItem('tk-pl')||'null');if(c&&c.r)return c}catch(e){}return {s:'',r:{}}})());
 async function plSave(c){try{await idbPut('pl',c);try{localStorage.removeItem('tk-pl')}catch(e){}return true}catch(e){}
  try{localStorage.setItem('tk-pl',JSON.stringify(c));return true}catch(e){}return false}
 const plExp=(ms,c)=>(ms||[]).map(m=>m&&m.t==='pl'?{t:'addq',ps:Object.values(c.r).sort((a,b)=>a[0]-b[0]).map(x=>x[1])}:m);
 let plSaved=true;
 async function plLoad(H,n){let c=await plGet();if(n&&plN(c)<n*0.8)c={s:'',r:{}}; /* cache far below the published count: download everything again */
  const since=c.s?new Date(new Date(c.s).getTime()-120000).toISOString():'';
  const Q=C.url+'/rest/v1/places?select=id,data,o,del,updated_at&order=updated_at.asc,id.asc&limit=1000&offset=';
  const take=a=>a.forEach(x=>{if(x.del)delete c.r[x.id];else c.r[x.id]=[x.o,x.data];if(!c.s||x.updated_at>c.s)c.s=x.updated_at});
  /* full download (first open): 4 pages at a time instead of one by one (~18 s → ~5 s, 2026-12-08) */
  if(!since&&n>2000){const pages=Math.ceil(n*1.05/1000)+1,res=[];let i=0;const w=async()=>{while(i<pages){const k=i++;const r=await fetch(Q+k*1000+'&del=eq.false',H);if(!r.ok)throw new Error('places '+r.status);res[k]=await r.json()}};
   await Promise.all([w(),w(),w(),w()]);res.forEach(a=>a&&take(a));
   if(res[pages-1]&&res[pages-1].length)for(let off=pages*1000;;off+=1000){const r=await fetch(Q+off+'&del=eq.false',H);if(!r.ok)throw new Error('places '+r.status);const a=await r.json();take(a);if(a.length<1000)break}
   plP=Promise.resolve(c);plSaved=await plSave(c);return c}
  for(let off=0;;off+=1000){const r=await fetch(C.url+'/rest/v1/places?select=id,data,o,del,updated_at&order=updated_at.asc,id.asc&limit=1000&offset='+off+(since?'&updated_at=gt.'+encodeURIComponent(since):''),H);if(!r.ok)throw new Error('places '+r.status);const a=await r.json();
   a.forEach(x=>{if(x.del)delete c.r[x.id];else c.r[x.id]=[x.o,x.data];if(!c.s||x.updated_at>c.s)c.s=x.updated_at});if(a.length<1000)break}
  plP=Promise.resolve(c);plSaved=await plSave(c);return c}
 let pub0=null;try{pub0=JSON.parse(localStorage.getItem('tk-pub')||'null')}catch(e){}
 const hasPl=d=>(d&&d.msgs||[]).find(m=>m&&m.t==='pl');
 const boot=(async()=>{try{if(pub0&&pub0.msgs){last=pub0.ts||0;const pm=hasPl(pub0);const c=await plGet();
   if(pm&&!plN(c)){last=0;try{localStorage.removeItem('tk-pubu')}catch(e){}return} /* no places cached: let load() fetch them */
   if(pm&&pm.n&&plN(c)<pm.n*0.8){last=0;try{localStorage.removeItem('tk-pubu')}catch(e){}}
   apply(plExp(pub0.msgs,c))}}catch(e){}})();
 async function load(){try{await boot;const H={headers:{apikey:C.key,Authorization:'Bearer '+C.key}};
  /* cheap check first (Disk IO, 2026-12-01): download the big content only when the admin published something new */
  try{const u=await fetch(C.url+'/rest/v1/docs?select=updated_at&path=eq.pub%2Fapp',H);if(u.ok){const uj=await u.json(),ua=uj&&uj[0]&&uj[0].updated_at;if(ua&&ua===localStorage.getItem('tk-pubu')&&last)return;if(ua)window._tkPubU=ua}}catch(e){}
  const r=await fetch(C.url+'/rest/v1/docs?select=data&path=eq.pub%2Fapp',H);if(!r.ok)return;
  const j=await r.json();const d=j&&j[0]&&j[0].data;const mark=()=>{try{if(window._tkPubU&&plSaved)localStorage.setItem('tk-pubu',window._tkPubU)}catch(e){}};if(!d)return;if(d.ts===last){mark();return}let ms=d.msgs;const pm=hasPl(d);if(pm)ms=plExp(ms,await plLoad(H,pm.n));last=d.ts;try{localStorage.setItem('tk-pub',JSON.stringify(d));mark()}catch(e){}apply(ms)}catch(e){}}
 load();document.addEventListener('visibilitychange',()=>{if(!document.hidden)load()});setInterval(()=>{if(!document.hidden)load()},300000);
 /* pull down at the top of a screen to refresh */
 const ind=document.createElement('div');ind.style.cssText='position:fixed;left:50%;top:0;z-index:95;width:40px;height:40px;margin-left:-20px;border-radius:50%;background:var(--card,#fff);box-shadow:0 4px 14px rgba(0,0,0,.18);display:grid;place-items:center;transform:translateY(-50px);transition:transform .2s;pointer-events:none';
 ind.innerHTML='<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="var(--acc,#1E3A5F)" stroke-width="2.4" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></svg>';
 document.body.appendChild(ind);const st=document.createElement('style');st.textContent='@keyframes tkspin{to{rotate:360deg}}';document.head.appendChild(st);
 let y0=null,dy=0,busy=false;const top=e=>{const s=e.target.closest&&e.target.closest('#scr,.page,#pg');return !s||s.scrollTop<=0};
 addEventListener('touchstart',e=>{if(busy||e.touches.length!==1||document.querySelector('.scrim,.sheet,#lmap:hover'))return;if(e.target.closest&&e.target.closest('#lmap,.leaflet-container'))return;y0=top(e)?e.touches[0].clientY:null;dy=0},{passive:true});
 addEventListener('touchmove',e=>{if(y0==null)return;dy=e.touches[0].clientY-y0;if(dy<=0){ind.style.transform='translateY(-50px)';return}const d=Math.min(dy*.5,80);ind.style.transition='none';ind.style.transform='translateY('+(d-10)+'px) rotate('+d*4+'deg)'},{passive:true});
 addEventListener('touchend',async()=>{if(y0==null)return;y0=null;ind.style.transition='transform .2s';
  if(dy*.5<60){ind.style.transform='translateY(-50px)';return}
  busy=true;ind.style.transform='translateY(50px)';ind.firstChild.style.animation='tkspin .8s linear infinite';last=-1;
  await Promise.all([load(),new Promise(r=>setTimeout(r,700))]);
  ind.firstChild.style.animation='';ind.style.transform='translateY(-50px)';busy=false;try{toast(I18N.lang==='ar'?'تحدّث':'Updated','check')}catch(e){}});
})();
</script>
"""
_LZSRC = open(T('tools','lz-string.min.js'),encoding='utf8').read()
LZ = '<script>' + _LZSRC + '\nwindow.__LZSRC=' + json.dumps(_LZSRC).replace('</','<\\/') + ';\n' + open(T('tools','ls-compress.js'),encoding='utf8').read() + '</script>\n'
head = '''<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="description" content="Trekker: وين نروح اليوم؟ الجواب عندنا.">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" type="image/png" sizes="32x32" href="icons/favicon-32.png">
<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">
<meta name="apple-mobile-web-app-title" content="Trekker">
<meta name="mobile-web-app-capable" content="yes">
<style>html,body{margin:0;padding:0}*,*::before,*::after{box-sizing:border-box}</style>
''' + CFG + '</head>\n<body>\n'
tail = ('\n<script>\n' + bridge + '\n</script>\n' + APP_LOADER +
        "<script>if('serviceWorker' in navigator&&location.protocol==='https:'){addEventListener('load',()=>navigator.serviceWorker.register('sw.js').catch(()=>{}))}</script>\n</body>\n</html>\n")
open(O('index.html'), 'w', encoding='utf8').write(head.replace('<meta charset="utf-8">\n','<meta charset="utf-8">\n'+LZ,1) + app + stage_bar('نسخة تجريبية · STAGING') + tail)

# ---------- admin ----------
GATE_OLD = 'if(!gateOk())gateShow();'
assert admin.count(GATE_OLD) == 1
GATE_NEW = r"""(function(){const sb=window.TK_SBC;if(!sb){if(!gateOk())gateShow();return}
 I18N.word&&I18N.word('البريد أو كلمة المرور غير صحيحة','Wrong email or password');
 /* phone (Ahmed 2026-12-01): tapping «دخول»/«تأكيد» with the keyboard open closed the keyboard, the card moved and the tap missed; submit on the press itself */
 (function(){const g=document.getElementById('gate');if(!g||g._tkPd)return;g._tkPd=1;g.addEventListener('pointerdown',e=>{const b=e.target.closest&&e.target.closest('.gbtn');if(!b||b.disabled)return;const f=b.closest('form');if(!f)return;e.preventDefault();f.requestSubmit()})})();
 gateDraw=function(){const c=document.getElementById('gcard');c.innerHTML=gateHead('لوحة الإدارة · دخول المدير')+`
  <form id="gf1" autocomplete="on" novalidate>
   <label for="gem">البريد الإلكتروني</label><input type="email" id="gem" class="lat" dir="ltr" autocomplete="username" value="${GATE.email}">
   <label for="gpw">كلمة المرور</label><div class="gpw"><input type="password" id="gpw" dir="ltr" autocomplete="current-password" placeholder="••••••••"><button type="button" id="gsh">إظهار</button></div>
   <div class="gerr" id="ger"></div>
   <button class="gbtn" type="submit">دخول</button>
  </form>
  <p style="text-align:center;margin:12px 0 0"><a href="#" id="gfg" style="color:inherit;opacity:.8;font-size:13.5px">نسيت كلمة المرور؟</a></p>
  <p class="gnote">هذه الصفحة خاصة بإدارة Trekker فقط.</p>`;
  c.querySelector('#gfg').onclick=async e=>{e.preventDefault();const em=c.querySelector('#gem').value.trim(),er=c.querySelector('#ger');
   if(!em){er.textContent=gT('اكتب بريدك الإلكتروني أولاً');return}
   const {error}=await sb.auth.resetPasswordForEmail(em,{redirectTo:location.origin+location.pathname});
   er.style.color=error?'':'#16a34a';er.textContent=gT(error?'تعذّر إرسال الرابط، حاول بعد قليل':'أرسلنا رابط تغيير كلمة المرور إلى بريدك')};
  const pw=c.querySelector('#gpw');c.querySelector('#gsh').onclick=e=>{const sh=pw.type==='password';pw.type=sh?'text':'password';e.target.textContent=gT(sh?'إخفاء':'إظهار')};
  c.querySelector('#gf1').onsubmit=async e=>{e.preventDefault();const em=c.querySelector('#gem').value.trim(),er=c.querySelector('#ger'),b=c.querySelector('.gbtn');GATE.email=em;b.disabled=true;
   let error;try{({error}=await Promise.race([sb.auth.signInWithPassword({email:em,password:pw.value}),new Promise((_,j)=>setTimeout(()=>j('timeout'),15000))]))}catch(x){b.disabled=false;er.textContent=gT('لم يصل رد، أغلق الصفحة وافتحها من جديد');/* 2026-12-10: an old saved login on this device can keep the sign-in waiting; drop it and reload once */try{if(!sessionStorage.getItem('tk-lgfix')){sessionStorage.setItem('tk-lgfix','1');Object.keys(localStorage).filter(k=>/^sb-.*-auth-token/.test(k)).forEach(k=>localStorage.removeItem(k));setTimeout(()=>location.reload(),1200)}}catch(e){}return}b.disabled=false;
   if(error){er.textContent=gT('البريد أو كلمة المرور غير صحيحة');return}
   if(!(await TK_AAL_OK())){mfaDraw();return}
   document.getElementById('gate').hidden=true;toast(gT('أهلاً أحمد، تم تسجيل الدخول'))};
  setTimeout(()=>c.querySelector(GATE.email?'#gpw':'#gem').focus(),50)};
 /* second step: the 6-digit code from the authenticator app */
 function mfaDraw(){const g=document.getElementById('gate');g.hidden=false;const c=document.getElementById('gcard');c.innerHTML=gateHead(gT('التحقق بخطوتين'))+`
  <form id="gf2" novalidate><p style="text-align:center;font-size:14.5px">${gT('اكتب الرمز من تطبيق المصادقة في هاتفك')}</p>
   <div class="gotp"><input id="gcode" inputmode="numeric" autocomplete="one-time-code" maxlength="6" style="max-width:220px;letter-spacing:8px" placeholder="000000"></div>
   <div class="gerr" id="ger"></div><button class="gbtn" type="submit">${gT('تأكيد')}</button></form>
  <p style="text-align:center;margin:12px 0 0"><a href="#" id="gback" style="color:inherit;opacity:.8;font-size:13.5px">${gT('رجوع')}</a></p>`;
  const i=c.querySelector('#gcode');i.oninput=()=>{i.value=i.value.replace(/\D/g,'').slice(0,6);if(i.value.length===6)c.querySelector('#gf2').requestSubmit()};
  c.querySelector('#gback').onclick=e=>{e.preventDefault();gateOut()};
  c.querySelector('#gf2').onsubmit=async e=>{e.preventDefault();const er=c.querySelector('#ger'),b=c.querySelector('.gbtn');if(i.value.length!==6)return;b.disabled=true;
   /* never hang on a dead session (Ahmed 2026-12-01: phone stuck on «تأكيد» after the laptop signed it out): 12 s limit, and an expired login goes back to the password screen */
   const TO=(p,ms)=>Promise.race([p,new Promise((_,j)=>setTimeout(()=>j('timeout'),ms))]);
   try{const {data:ss}=await TO(sb.auth.getSession(),8000);if(!ss||!ss.session){gateOut();return}
    const {data:fl,error:fe}=await TO(sb.auth.mfa.listFactors(),12000);if(fe&&/jwt|session|token|401|403/i.test(fe.message||''))throw 'expired';const f=fl&&fl.totp&&fl.totp[0];if(!f)throw 'expired';
    const {error}=await TO(sb.auth.mfa.challengeAndVerify({factorId:f.id,code:i.value}),12000);if(error)throw(/jwt|session|token|expired|401|403/i.test(error.message||'')&&!/code|invalid totp/i.test(error.message||'')?'expired':error);
    g.hidden=true;toast(gT('أهلاً أحمد، تم تسجيل الدخول'))}catch(x){if(x==='expired'||x==='timeout'){er.textContent=gT('انتهت جلسة الدخول، سجّل الدخول بالبريد الإلكتروني وكلمة المرور من جديد');setTimeout(gateOut,1800);return}er.textContent=gT('الرمز خاطئ، حاول مرة ثانية');i.value='';i.focus()}finally{b.disabled=false}};
  setTimeout(()=>i.focus(),50)}
 window.TK_MFA_GATE=mfaDraw;
 gateOut=function(){if(window.TK_LOGOUT)TK_LOGOUT();else sb.auth.signOut({scope:'local'}).finally(()=>location.reload())};
 try{const om=sessionStorage.getItem('tk-outmsg');if(om){sessionStorage.removeItem('tk-outmsg');let _k=0;const _w=setInterval(()=>{const c=document.getElementById('gcard');if(++_k>50)clearInterval(_w);if(c&&c.querySelector('form')&&!c.querySelector('.goutm')){clearInterval(_w);const d=document.createElement('p');d.className='goutm';d.textContent=om;d.style.cssText='text-align:center;font-size:13.5px;background:#fff3cd;color:#7a5b00;border-radius:10px;padding:8px 10px;margin:0 0 10px';c.prepend(d)}},100)}}catch(e){}
 sb.auth.getSession().then(async({data})=>{if(!data||!data.session)gateShow();else if(window.TK_RECOVERY)setTimeout(()=>window.TK_CHPW&&TK_CHPW(true),300);else if(!(await TK_AAL_OK()))mfaDraw()});
})();"""
admin = admin.replace(GATE_OLD, GATE_NEW)
LOGOUT = '<button class="logout" onclick="gateOut()">تسجيل الخروج</button>'
assert admin.count(LOGOUT) == 1
admin = admin.replace(LOGOUT, '<button class="logout" onclick="TK_CHPW()">تغيير كلمة المرور</button><button class="logout" onclick="TK_2FA()">التحقق بخطوتين</button>' + LOGOUT)


NOTES = r"""
<script>
/* 2026-12-03 (Ahmed «التنبيهات… لونها نفس لون الخلفية السودا و صغيرة»): every admin notice now shows at the TOP, large and in a clear colour,
   newest first, and stays until its ✕ is pressed. Notices with an id (publishing, saving…) update in place instead of piling up.
   Ahmed «اذا صار اكثر من تنبيه بيغطي الشاشه كلها؟»: only the newest 2 show; the rest fold into «+N تنبيهات» (tap to open). Phone sizes too. */
(function(){const C={info:['#C9B48A','#111'],ok:['#16a34a','#fff'],warn:['#f59e0b','#111'],err:['#dc2626','#fff']},SHOW=2;let open=false;
 const en=()=>window.I18N&&I18N.lang==='en';
 try{const st=document.createElement('style');st.textContent='#toast{display:none!important}'+
  '#tknotes{position:fixed;top:10px;left:50%;transform:translateX(-50%);z-index:10050;display:flex;flex-direction:column;gap:8px;width:min(560px,calc(100vw - 24px));max-height:60vh;overflow:auto;pointer-events:none;overscroll-behavior:contain}'+
  '#tknotes .tkn{pointer-events:auto;display:flex;align-items:center;gap:10px;padding:12px 14px;border-radius:14px;box-shadow:0 8px 28px rgba(0,0,0,.45);font:600 15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;word-break:break-word}'+
  '#tknotes .tkn.hid{display:none}#tknotes .tkt{flex:1;min-width:0}'+
  '#tknotes .tkx{flex:none;background:rgba(0,0,0,.18);color:inherit;border:0;border-radius:999px;width:32px;height:32px;font-size:15px;cursor:pointer}'+
  '#tknotes .tkbar{pointer-events:auto;align-self:center;display:flex;gap:8px}'+
  '#tknotes .tkbar button{background:#0f172a;color:#fff;border:1px solid #475569;border-radius:999px;padding:6px 14px;font:600 13px system-ui,sans-serif;cursor:pointer}'+
  '@media(max-width:600px){#tknotes{top:calc(6px + env(safe-area-inset-top));width:calc(100vw - 16px);max-height:45vh;gap:6px}#tknotes .tkn{font-size:14px;padding:10px 12px;border-radius:12px}#tknotes .tkx{width:34px;height:34px}}';
  document.head.appendChild(st)}catch(e){}
 function box(){let b=document.getElementById('tknotes');if(!b){b=document.createElement('div');b.id='tknotes';b.setAttribute('role','status');b.setAttribute('aria-live','polite');document.body.appendChild(b)}return b}
 function lay(){const b=box(),ns=[...b.querySelectorAll('.tkn')],n=ns.length;if(n<=SHOW)open=false;
  ns.forEach((d,i)=>d.classList.toggle('hid',!open&&i>=SHOW));
  let bar=b.querySelector('.tkbar');if(n>SHOW){if(!bar){bar=document.createElement('div');bar.className='tkbar';b.appendChild(bar)}
   bar.innerHTML='';const more=document.createElement('button');more.textContent=open?(en()?'Show less':'إخفاء القديمة'):(en()?'+'+(n-SHOW)+' more':'+'+(n-SHOW)+' تنبيهات');more.onclick=()=>{open=!open;lay()};
   const clr=document.createElement('button');clr.textContent=en()?'Clear all':'احذف الكل';clr.onclick=()=>{ns.forEach(x=>x.remove());open=false;lay()};bar.append(more,clr);b.appendChild(bar)}
  else if(bar)bar.remove()}
 window.tkNote=function(id,text,kind,busy){const b=box();let d=id?b.querySelector('.tkn[data-id="'+id+'"]'):null;
  if(!text){if(d)d.remove();lay();return}
  if(!d){d=document.createElement('div');d.className='tkn';if(id)d.dataset.id=id;
   const t=document.createElement('span');t.className='tkt';const x=document.createElement('button');x.className='tkx';x.textContent='✕';x.setAttribute('aria-label','close');x.onclick=()=>{d.remove();lay()};d.append(t,x);b.prepend(d)}
  else if(d!==b.firstChild)b.prepend(d);
  const c=C[kind]||C.info;d.style.background=c[0];d.style.color=c[1];d.querySelector('.tkt').textContent=text;d.style.opacity=busy?'.95':'1';clearTimeout(d._t);if(kind==='ok'&&!busy)d._t=setTimeout(()=>{if(d.isConnected){d.remove();lay()}},7000);lay()}; /* 2026-12-03: a stale «انتشر بالتطبيق ✓» looked like the next action (a paste) had published. Success notices close by themselves after 7 s; warnings/errors stay until ✕. */
 if(typeof toast==='function'){toast=function(m){if(!m)return;const ok=/✓|✅|تم |تمت |انحفظ|انشر|انتشر|نُشر|حُفظ|أُضيف|نجح|Done|Saved|Published/.test(m),bad=/ما قدر|تعذّر|لم |خطأ|خاطئ|غلط|فشل|error|failed|could not/i.test(m);tkNote(null,m,bad?'err':ok?'ok':'info')};window.toast=toast}
 if(typeof stWarn==='function'){stWarn=function(t){tkNote('stw',t,'err')};window.stWarn=stWarn}
})();
</script>
"""
GLASS = r"""
<style id="tkglass">
/* 2026-12-04 review: keep «رفض» well away from «موافقة ونشر» on phones */@media (max-width:700px){.rvrej{margin-top:22px!important;margin-inline-start:auto!important}}
/* 2026-12-03 (Ahmed «سو الويب قلاس ستايل»): frosted-glass look for the whole admin, light + dark. */
:root{--gl:rgba(255,255,255,.58);--gl2:rgba(255,255,255,.66);--glb:rgba(255,255,255,.78);--glh:rgba(255,255,255,.95);--gls:0 10px 34px rgba(15,23,42,.08);--glside:rgba(15,23,42,.86);
 --glbg:radial-gradient(900px 600px at 100% -10%,rgba(29,95,180,.20),transparent 60%),radial-gradient(800px 600px at -10% 30%,rgba(201,180,138,.22),transparent 60%),radial-gradient(900px 700px at 60% 110%,rgba(124,58,237,.12),transparent 60%),#eef1f6}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--gl:rgba(23,27,38,.55);--gl2:rgba(255,255,255,.05);--glb:rgba(255,255,255,.09);--glh:rgba(255,255,255,.07);--gls:0 10px 34px rgba(0,0,0,.35);--glside:rgba(8,10,15,.62);
 --glbg:radial-gradient(900px 600px at 100% -10%,rgba(201,180,138,.16),transparent 60%),radial-gradient(800px 600px at -10% 40%,rgba(29,95,180,.18),transparent 60%),radial-gradient(900px 700px at 60% 110%,rgba(124,58,237,.10),transparent 60%),#07090d}}
:root[data-theme="dark"]{--gl:rgba(23,27,38,.55);--gl2:rgba(255,255,255,.05);--glb:rgba(255,255,255,.09);--glh:rgba(255,255,255,.07);--gls:0 10px 34px rgba(0,0,0,.35);--glside:rgba(8,10,15,.62);
 --glbg:radial-gradient(900px 600px at 100% -10%,rgba(201,180,138,.16),transparent 60%),radial-gradient(800px 600px at -10% 40%,rgba(29,95,180,.18),transparent 60%),radial-gradient(900px 700px at 60% 110%,rgba(124,58,237,.10),transparent 60%),#07090d}
html,body{background:var(--glbg)!important;background-attachment:fixed!important}
.card,.gcard,.qdd,.lgdd{background:var(--gl)!important;-webkit-backdrop-filter:blur(22px) saturate(180%);backdrop-filter:blur(22px) saturate(180%);border:1px solid var(--glb)!important;box-shadow:inset 0 1px 0 var(--glh),var(--gls)!important;border-radius:18px}
.qi,.upht,.pc{background:var(--gl2)!important;border-color:var(--glb)!important;box-shadow:inset 0 1px 0 var(--glh)}
.btn:not(.ok,.pri,.gold,.bad,.trn,.ghost),.inp,.qwarn,.qcap:not(.on,.act,.active),.rchip:not(.on,.act,.active),.qcc button:not(.on,.act,.active),.chips button:not(.on,.act,.active),.ib,select.inp,textarea.inp{background:var(--gl2)!important;border-color:var(--glb)!important;box-shadow:inset 0 1px 0 var(--glh)}
.seg{background:var(--gl2)!important}
.side{background:var(--glside)!important;-webkit-backdrop-filter:blur(26px) saturate(170%);backdrop-filter:blur(26px) saturate(170%);border-inline-end:1px solid rgba(255,255,255,.08)!important}
.modal{background:rgba(10,12,18,.32)!important;-webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px)}
.gate{background:var(--glbg)!important}
.modal .card{background:var(--gl)!important;-webkit-backdrop-filter:blur(30px) saturate(190%);backdrop-filter:blur(30px) saturate(190%)}
table tr:hover td{background:rgba(127,127,127,.06)}
/* 2026-12-04 (Ahmed «عدل الالوان… الادمن بطيء»): on phones the blur behind every card made text look washed out and slowed scrolling. Phones get solid frosted colours, no live blur */
@media (max-width:860px),(hover:none){html,body{background-attachment:scroll!important}
 .card,.gcard,.qdd,.lgdd,.modal .card{-webkit-backdrop-filter:none!important;backdrop-filter:none!important;background:linear-gradient(160deg,rgba(255,255,255,.78),rgba(255,255,255,.52))!important;border:1px solid rgba(255,255,255,.85)!important;box-shadow:0 10px 30px rgba(15,23,42,.08),inset 0 1px 0 rgba(255,255,255,.9)!important}
 html,body{background:transparent!important}body::after{content:'';position:fixed;inset:0;z-index:-1;pointer-events:none;background:var(--glbg)}html{background:#eef1f6!important}
 .qi,.upht,.pc,.btn:not(.ok,.pri,.gold,.bad,.trn,.ghost),.inp,.qwarn,.qcap:not(.on,.act,.active),.rchip:not(.on,.act,.active),.qcc button:not(.on,.act,.active),.chips button:not(.on,.act,.active),.ib,select.inp,textarea.inp,.seg{background:rgba(255,255,255,.6)!important}
 .modal{-webkit-backdrop-filter:none!important;backdrop-filter:none!important;background:rgba(10,12,18,.55)!important}}
@media (max-width:860px) and (prefers-color-scheme:dark),(hover:none) and (prefers-color-scheme:dark){html:not([data-theme="light"]){background:#07090d!important}:root:not([data-theme="light"]) :is(.card,.gcard,.qdd,.lgdd,.modal .card){background:linear-gradient(160deg,rgba(30,35,48,.72),rgba(18,21,30,.55))!important;border-color:rgba(255,255,255,.10)!important;box-shadow:0 10px 30px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.07)!important}:root:not([data-theme="light"]) :is(.qi,.upht,.pc,.btn:not(.ok,.pri,.gold,.bad,.trn,.ghost),.inp,.qwarn,.qcap:not(.on,.act,.active),.rchip:not(.on,.act,.active),.qcc button:not(.on,.act,.active),.chips button:not(.on,.act,.active),.ib,select.inp,textarea.inp,.seg){background:rgba(255,255,255,.06)!important}}
@media (max-width:860px),(hover:none){html[data-theme="dark"]{background:#07090d!important}:root[data-theme="dark"] :is(.card,.gcard,.qdd,.lgdd,.modal .card){background:linear-gradient(160deg,rgba(30,35,48,.72),rgba(18,21,30,.55))!important;border-color:rgba(255,255,255,.10)!important;box-shadow:0 10px 30px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.07)!important}:root[data-theme="dark"] :is(.qi,.upht,.pc,.btn:not(.ok,.pri,.gold,.bad,.trn,.ghost),.inp,.qwarn,.qcap:not(.on,.act,.active),.rchip:not(.on,.act,.active),.qcc button:not(.on,.act,.active),.chips button:not(.on,.act,.active),.ib,select.inp,textarea.inp,.seg){background:rgba(255,255,255,.06)!important}}
/* coloured buttons keep their colour (approve green, primary, reject red) */
.btn.ok{background:var(--ok)!important;color:#fff!important}.btn.pri,.btn.gold{background:var(--a-acc)!important;color:var(--on-acc)!important}.btn.bad{background:var(--bad-soft)!important;color:var(--bad)!important}
/* menu sheet: the page behind stays still and the sheet itself does not slide */
html:has(#mmenu.on),html:has(#mmenu.on) body{overflow:hidden!important;overscroll-behavior:none}
#mmenu.on{touch-action:none;overscroll-behavior:contain}
#mmenu.on .mm{touch-action:pan-y;overscroll-behavior:contain;animation:none}

/* 2026-12-04 Ahmed: review top row overflowed on phones (page wobbled sideways/up-down) + selected segment invisible in dark */
@media (max-width:600px){.rvtop{flex-wrap:wrap!important}.rvtop>.impcaps{flex:1 1 100%!important}.rvtop .rvbulk{flex:1 1 0!important;justify-content:center;min-width:0}
 html,body{overflow-x:hidden!important}.main{overflow-x:clip}}
.seg button.on{background:#fff!important;color:#0f172a!important;box-shadow:0 2px 8px rgba(15,23,42,.12)!important}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .seg button.on{background:rgba(201,180,138,.24)!important;color:#fff!important}}
:root[data-theme="dark"] .seg button.on{background:rgba(201,180,138,.24)!important;color:#fff!important}

/* 2026-12-04 Ahmed «ليش في بار للتحريك»: hide the scrollbar inside the menu sheet (it still scrolls if needed) */
#mmenu .mm{scrollbar-width:none;-ms-overflow-style:none}#mmenu .mm::-webkit-scrollbar{display:none;width:0;height:0}

/* 2026-12-04 Ahmed «خل القائمه ثابته نسق الايقونات»: compact menu sheet that fits the screen without scrolling */
#mmenu .mm{padding:12px!important;max-height:calc(100dvh - 24px)!important}
#mmenu .mm h3{margin:0 4px 8px!important;font-size:1.05rem!important}
#mmenu .mm .tkz{margin:0 0 8px!important;padding:4px 10px!important;min-height:0!important}
#mmenu .mm .tkz button{padding:4px 12px!important}
#mmenu .mmg{grid-template-columns:repeat(4,minmax(0,1fr))!important;gap:6px!important}
#mmenu .mmg a{padding:9px 2px 8px!important;gap:4px!important;border-radius:14px!important;font-size:.68rem!important;line-height:1.25;min-height:62px;justify-content:center}
#mmenu .mmg a svg{width:20px!important;height:20px!important}
#mmenu .mmg .ninf{font-size:.6rem!important}
#mmenu .mmg .cnt{top:4px!important;inset-inline-end:4px!important;min-width:16px;height:16px;line-height:16px;font-size:.6rem}
#mmenu .mmrow{margin-top:8px!important;gap:6px!important}
#mmenu .mmrow button{padding:9px 6px!important;font-size:.76rem!important;border-radius:12px!important}

/* 2026-12-04 Ahmed «ليش مو قلاس ستايل» (phone): stronger colour blobs behind the see-through cards so the glass look shows without live blur */
@media (max-width:860px),(hover:none){
 body::after{background:radial-gradient(420px 380px at 90% 6%,rgba(29,95,180,.30),transparent 70%),radial-gradient(460px 420px at 0% 48%,rgba(201,180,138,.38),transparent 70%),radial-gradient(460px 420px at 85% 96%,rgba(124,58,237,.22),transparent 70%),#eef1f6!important}
 html[data-theme="dark"] body::after{background:radial-gradient(420px 380px at 90% 6%,rgba(201,180,138,.22),transparent 70%),radial-gradient(460px 420px at 0% 50%,rgba(29,95,180,.26),transparent 70%),radial-gradient(460px 420px at 85% 96%,rgba(124,58,237,.18),transparent 70%),#07090d!important}}
@media (max-width:860px) and (prefers-color-scheme:dark),(hover:none) and (prefers-color-scheme:dark){html:not([data-theme="light"]) body::after{background:radial-gradient(420px 380px at 90% 6%,rgba(201,180,138,.22),transparent 70%),radial-gradient(460px 420px at 0% 50%,rgba(29,95,180,.26),transparent 70%),radial-gradient(460px 420px at 85% 96%,rgba(124,58,237,.18),transparent 70%),#07090d!important}}

/* 2026-12-04 Ahmed: pop-up windows must be SOLID (glass made the page behind show through) and lock the page behind */
html:has(#modal .modal),html:has(#modal .modal) body{overflow:hidden!important;overscroll-behavior:none}
#modal .modal{overscroll-behavior:contain;touch-action:none}
#modal .modal>.card{touch-action:pan-y;overscroll-behavior:contain;overflow:auto;max-height:calc(100dvh - 32px)}
#modal .modal>.card,.modal .card{background:#fff!important;border:1px solid rgba(15,23,42,.08)!important;box-shadow:0 24px 60px rgba(0,0,0,.35)!important;-webkit-backdrop-filter:none!important;backdrop-filter:none!important}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) :is(#modal .modal>.card,.modal .card){background:#161a24!important;border-color:rgba(255,255,255,.10)!important}}
:root[data-theme="dark"] :is(#modal .modal>.card,.modal .card){background:#161a24!important;border-color:rgba(255,255,255,.10)!important}

:root{--mtile:#f2f4f8;--mline:rgba(15,23,42,.08)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--mtile:rgba(255,255,255,.06);--mline:rgba(255,255,255,.10)}}
:root[data-theme="dark"]{--mtile:rgba(255,255,255,.06);--mline:rgba(255,255,255,.10)}
#modal .card :is(.qi,.upht,.pc,.btn:not(.ok,.pri,.gold,.bad,.trn,.ghost),.inp,.ib,select.inp,textarea.inp,.qwarn){background:var(--mtile)!important;border:1px solid var(--mline)!important}

/* 2026-12-04 Ahmed «خل المربعات مرتبه»: published-places buttons in an even 2-column grid on phones */
@media (max-width:700px){.sec-h:has(.pacts){flex-direction:column;align-items:stretch!important;gap:10px}.sec-h:has(.pacts)>h2{text-align:start}
 .pacts{display:grid!important;grid-template-columns:repeat(2,minmax(0,1fr));width:100%;gap:8px!important}
 .pacts>.btn{width:100%;justify-content:center;white-space:nowrap;min-height:46px;margin:0!important;overflow:hidden;text-overflow:ellipsis}
 .pacts>.btn.pri:first-child,.pacts>.btn.bad:nth-child(even){grid-column:1/-1}
 .pacts>:not(.btn){grid-column:1/-1;max-width:none!important;width:100%}}
</style>
"""

LOADER = r"""
<div id="tkload" aria-label="جارٍ التحميل"><div class="tkl-in"><div class="tkl-ring"></div><svg viewBox="0 0 120 120" class="tkl-globe"><g fill="none" stroke="#C9B48A" stroke-width="1.1"><circle cx="60" cy="60" r="50" stroke-opacity=".55"/><g stroke-opacity=".28"><ellipse cx="60" cy="60" rx="50" ry="17"/><line x1="10" y1="60" x2="110" y2="60"/><path d="M17 35H103M17 85H103" /></g></g></svg><i class="tkl-mer" style="animation-delay:-0.0s"></i><i class="tkl-mer" style="animation-delay:-1.5s"></i><i class="tkl-mer" style="animation-delay:-3.0s"></i><i class="tkl-mer" style="animation-delay:-4.5s"></i><svg viewBox="0 0 100 100" class="tkl-ai"><defs><linearGradient id="tklg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#F3E3B5"/><stop offset=".55" stop-color="#C9B48A"/><stop offset="1" stop-color="#8E7647"/></linearGradient></defs><path class="s1" d="M46 14C49 36 56 43 78 46C56 49 49 56 46 78C43 56 36 49 14 46C36 43 43 36 46 14Z" fill="url(#tklg)"/><path class="s2" d="M78 12C79 20 81 22 89 23C81 24 79 26 78 34C77 26 75 24 67 23C75 22 77 20 78 12Z" fill="#F3E3B5"/><path class="s3" d="M76 64C77 70 78 71 84 72C78 73 77 74 76 80C75 74 74 73 68 72C74 71 75 70 76 64Z" fill="#C9B48A"/></svg></div><div class="tkl-t">Trekker</div><div class="tkl-p"><div class="tkl-bar"><i id="tklbar"></i></div><div class="tkl-n"><b id="tklpct" dir="ltr">0%</b><span id="tklstep"></span></div></div></div>
<style>#tkload{position:fixed;inset:0;z-index:100000;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;background:#000;transition:opacity .9s ease}#tkload.out{opacity:0;pointer-events:none}.tkl-in,.tkl-t{z-index:1}.tkl-in{position:relative;width:168px;height:168px;display:grid;place-items:center}.tkl-globe{position:absolute;inset:9px;width:150px;height:150px;filter:drop-shadow(0 0 10px rgba(201,180,138,.18))}.tkl-ai{position:relative}.tkl-mer{position:absolute;inset:21.5px;border-radius:50%;border:1.2px solid rgba(201,180,138,.32);animation:tklmer 6s ease-in-out infinite;will-change:transform}@keyframes tklmer{0%,100%{transform:scaleX(1)}50%{transform:scaleX(0)}}.tkl-ai{width:60px;height:60px;overflow:visible;filter:drop-shadow(0 0 14px rgba(201,180,138,.45))}.tkl-ai path{transform-box:fill-box;transform-origin:center}.tkl-ai .s1{animation:tklpulse 1.6s ease-in-out infinite}.tkl-ai .s2{animation:tkltw 1.6s ease-in-out infinite .4s}.tkl-ai .s3{animation:tkltw 1.6s ease-in-out infinite .9s}.tkl-ring{position:absolute;inset:0;border-radius:50%;border:3px solid rgba(201,180,138,.12);border-top-color:#C9B48A;animation:tklspin 1.1s linear infinite}.tkl-t{color:#e8e1d2;font:700 20px/1 Inter,system-ui,sans-serif;letter-spacing:.5px;opacity:.9}@keyframes tklspin{to{transform:rotate(360deg)}}@keyframes tklpulse{0%,100%{transform:scale(.86) rotate(0)}50%{transform:scale(1.06) rotate(45deg)}}@keyframes tkltw{0%,100%{transform:scale(.3);opacity:.2}50%{transform:scale(1.1);opacity:1}}html.tkl-on,html.tkl-on body{background:#000}.tkl-p{z-index:1;width:200px;display:flex;flex-direction:column;align-items:center;gap:8px;margin-top:-4px}.tkl-bar{width:100%;height:3px;border-radius:3px;background:rgba(201,180,138,.16);overflow:hidden}.tkl-bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#8E7647,#F3E3B5);border-radius:3px;transition:width .25s linear}.tkl-n{display:flex;flex-direction:column;align-items:center;gap:4px;color:#bfb39a;font:500 12.5px/1.3 Inter,system-ui,sans-serif;text-align:center;min-height:36px}.tkl-n b{color:#e8e1d2;font:600 15px/1 Inter,system-ui,sans-serif;font-variant-numeric:tabular-nums}@media (prefers-reduced-motion:reduce){.tkl-ring,.tkl-ai path{animation-duration:3s}}</style>
<script>

/* 2026-12-04 (Ahmed «شيل عيون القطو… والدائرة اللي تدور خلها تدور على رسم الكرة الأرضيه وبنص الكرة الأرضي شعار ال ai»): cat eyes removed; the spinning ring now circles a turning globe with the AI mark in its centre */
/* 2026-12-04 (Ahmed «حط لوقو البرنامج ودائرة تدور تبين ان قام يسوي loading»): splash until the login screen shows or the data has loaded */
/* 2026-12-08 (Ahmed «ليش الموقع يفتح بعدين لودنق و بعدين يفتح و يرجع لودنق خله مايبطل الا لما كلشي ينتهي وحط عداد تحت يمشي»):
   the splash used to hide as soon as the page drew, then the first sync from the server found newer data and reloaded the page (splash again).
   Now it stays until everything has loaded: sign-in, every synced admin list, the review rows, the page, and a quiet network (background jobs
   such as pins / photos / descriptions finished). A sync reload during start-up happens behind the splash, at most 3 times, and the counter carries on. */
(function(){const t0=Date.now(),SS=sessionStorage,EN=(()=>{try{return localStorage.getItem('tk-lang')==='en'}catch(e){return false}})();
 const H=document.documentElement;H.classList.add('tkl-on');
 let B=null;try{B=JSON.parse(SS.getItem('tk-boot')||'null');if(B&&Date.now()-B.t>120000)B=null}catch(e){B=null}
 const p0=B?Math.min(75,B.p||0):0;let shown=p0,fin=false,bootRl=false,quietAt=0,baseAt=0,orig=null;
 const L=(a,e)=>EN?e:a;
 const done=()=>{if(fin)return;fin=true;try{SS.removeItem('tk-boot')}catch(e){}paint(100,'');const e=document.getElementById('tkload');H.classList.remove('tkl-on');
  if(!e||e.classList.contains('out'))return;setTimeout(()=>{e.classList.add('out');setTimeout(()=>e.remove(),950)},250);
  if(bootRl&&orig)orig()};
 function paint(p,txt){const b=document.getElementById('tklbar'),n=document.getElementById('tklpct'),t=document.getElementById('tklstep');if(b)b.style.width=p.toFixed(1)+'%';if(n)n.textContent=Math.floor(p)+'%';if(t&&txt!=null)t.textContent=txt}
 /* a reload asked for while the splash is up waits until everything has loaded, then runs once behind the splash */
 function hook(){if(orig||typeof stReload!=='function')return;orig=stReload;window.stReload=function(){if(fin)return orig.apply(this,arguments);bootRl=true}}
 function bootReload(){let n=B?B.n||0:0;if(n>=3){done();return}
  try{SS.setItem('tk-boot',JSON.stringify({n:n+1,p:shown,t:Date.now()}));SS.setItem('tk-rs',JSON.stringify({h:location.hash,r:(typeof S!=='undefined'&&S.rSel)||null,y:scrollY}))}catch(e){}
  fin=true;paint(shown,L('جارٍ تطبيق آخر التحديثات…','Applying the latest updates…'));setTimeout(()=>location.reload(),150)}
 const tick=()=>{if(fin)return;hook();const g=document.getElementById('gate'),v=document.getElementById('view'),el=Date.now()-t0;
  const gateOn=g&&!g.hidden&&getComputedStyle(g).display!=='none'&&g.offsetHeight>0;
  if(gateOn&&el>300||el>90000)return done();
  let keys=[],ready=0;
  const signed=typeof DB!=='undefined'&&!!DB;
  try{keys=SYNCK.filter(k=>!(typeof stRowsK==='function'&&stRowsK(k)));ready=keys.filter(k=>_stReady[k]).length}catch(e){}
  const rows=!!window.TK_ROWS_OK,page=!!(v&&v.children.length>0),net=window.TK_NET?TK_NET.n:0;
  const base=signed&&keys.length&&ready===keys.length&&rows&&page;
  if(base&&!baseAt)baseAt=Date.now();if(base&&net===0){if(!quietAt)quietAt=Date.now()}else quietAt=0;
  /* background jobs get up to 25 s after the page is ready; a request that never settles cannot hold the splash forever */
  const quiet=base&&(quietAt&&Date.now()-quietAt>1200&&el>1500||Date.now()-baseAt>25000);
  let f=(signed?.12:0)+(keys.length?.38*ready/keys.length:0)+(rows?.18:0)+(page?.14:0)+(base?.08:0)+(quiet?.1:0);
  const target=p0+(100-p0)*f;shown=Math.min(99,Math.max(shown+.06,shown+(target-shown)*.18));
  const txt=!signed?L('التحقق من تسجيل الدخول','Checking sign-in'):ready<keys.length?L('تحميل بيانات الإدارة ','Loading admin data ')+'\u2066'+ready+' / '+keys.length+'\u2069':!rows?L('مزامنة قائمة المراجعة','Syncing the review list'):!page?L('تجهيز الصفحة','Preparing the page'):L('إنهاء المهام الخلفية','Finishing background tasks')+(net?' · '+net:'');
  paint(shown,(bootRl?L('تحديثات جديدة · ','New updates · '):'')+txt);
  if(quiet){if(bootRl)return bootReload();return done()}
  setTimeout(tick,120)};
 paint(p0,'');setTimeout(tick,150)})();
</script>
"""
ZOOM = r"""
<script>
/* 2026-12-03 (Ahmed «خل اقدر اسوي زوم… وزوم اوت»): − / + to zoom the admin, remembered per device.
   2026-12-04 (Ahmed «الزوم خله بالقائمة… ليش لما اسوي زوم اوت تختفي الازرار»): the control lives in the menu (phone: «القائمة» sheet, desktop: sidebar foot),
   and only the page content (.main + popups) is zoomed. The bottom bar, menu and sidebar keep their size, so nothing disappears. */
(function(){const K='tk-zoom',S=[.7,.8,.9,1,1.1,1.25,1.4,1.6];let z=1;try{z=parseFloat(localStorage.getItem(K))||1}catch(e){}
 const css=document.createElement('style');document.head.appendChild(css);
 const paint=()=>document.querySelectorAll('.tkz .zv').forEach(t=>t.textContent=Math.round(z*100)+'%');
 const set=v=>{z=Math.min(1.6,Math.max(.7,Math.round(v*100)/100));try{localStorage.setItem(K,String(z))}catch(e){}css.textContent=z===1?'':'.main,#modal>*{zoom:'+z+'}';paint()};
 const step=d=>{const i=S.findIndex(x=>x>=z-.001);set(S[Math.min(S.length-1,Math.max(0,(i<0?3:i)+d))])};
 window.tkZoom=d=>d===0?set(1):step(d);
 const st=document.createElement('style');st.textContent='.tkz{display:flex;align-items:center;justify-content:space-between;gap:6px;direction:ltr;border-radius:14px;padding:4px;margin-top:8px;border:1px solid var(--line,#475569);background:var(--panel,rgba(255,255,255,.06))}.tkz button{width:40px;height:36px;border:0;border-radius:10px;background:transparent;color:inherit;font-size:20px;line-height:1;cursor:pointer}.tkz button:hover{background:rgba(127,127,127,.15)}.tkz .zv{flex:1;text-align:center;font:600 13px system-ui,sans-serif;cursor:pointer}.side-foot .tkz{border-color:rgba(255,255,255,.18);background:rgba(255,255,255,.06);color:#fff}';document.head.appendChild(st);
 const box=()=>{const d=document.createElement('div');d.className='tkz';d.innerHTML='<button type="button" aria-label="Zoom out" title="تصغير" onclick="tkZoom(-1)">−</button><span class="zv" title="أعِد الحجم الطبيعي" onclick="tkZoom(0)"></span><button type="button" aria-label="Zoom in" title="تكبير" onclick="tkZoom(1)">+</button>';return d};
 const sf=document.querySelector('.side-foot');if(sf)sf.insertBefore(box(),sf.firstChild);
 if(typeof mmOpen==='function'){const o=mmOpen;window.mmOpen=function(){o.apply(this,arguments);const mm=document.querySelector('#mmenu .mm');if(mm&&!mm.querySelector('.tkz')){const b=box();b.style.margin='0 0 10px';const h=mm.querySelector('h3');h?h.after(b):mm.prepend(b)}paint()}}
 set(z);
})();
</script>
"""
PUB = r"""
<script>
/* Publishes the app's content (the same messages the admin sends to its app preview) to docs/pub/app. */
(function(){if(!window.TK_SBC||typeof toAppSend!=='function')return;let t=null;const orig=toAppSend;
 window.toAppSend=function(m){orig(m);clearTimeout(t);t=setTimeout(pub,2500)};
 async function pub(){if(typeof DB==='undefined'||!DB)return;const out=[];const keep=window.toAppSend;window.toAppSend=m=>out.push(m); /* 2026-12-03: no deep copy of every message (7,800 places) — lighter on phones */
  /* 2026-12-03: a device with stale local state published 22 places over 2,168. Publish only once the synced state has loaded. */
  if(typeof _stReady!=='undefined'&&!['tk-rev','tk-man','tk-del','tk-imp'].every(k=>_stReady[k])){_wait=_wait||Date.now();if(Date.now()-_wait>8000)pubSt(4,['tk-rev','tk-man','tk-del','tk-imp'].filter(k=>!_stReady[k]).join(', '));clearTimeout(t);t=setTimeout(pub,3000);return}_wait=0;
  try{sendPromo()}catch(e){console.warn('pub build',e)}window.toAppSend=keep;
  /* 2026-12-07 (bulk pin fix of ~13,600 places): pin-only edits (exact Google place link + coordinates) are written into the place rows of the
     places table instead of the edits message, so pub/app (downloaded on every app start) stays small. Admin state is not changed. */
  try{const E=out.find(m=>m&&m.t==='edits'&&m.e);if(E){const PK={pin:1,ml:1,ll:1,n:1},rest={},fold={};let nf=0;
   Object.keys(E.e).forEach(id=>{const e=E.e[id];if(e&&e.pin&&Object.keys(e).every(k=>PK[k]))fold[id]=e;else rest[id]=e});
   out.forEach(m=>{if(m&&m.t==='addq'&&m.ps)m.ps=m.ps.map(p=>{const e=p&&fold[p.id];if(!e)return p;nf++;const q=Object.assign({},p);if(e.ml)q.ml=e.ml;if(e.ll)q.ll=e.ll;if(e.n)q.n=e.n;delete fold[p.id];return q})});
   Object.assign(rest,fold);/* places not in the list keep their edit */E.e=rest;}}catch(e){console.warn('pin fold',e)}
  /* 2026-12-07 (thousands of Wikipedia photos): approved photos without an Unsplash username are written into the place rows (gal + cr, imgUrl when the
     place had no photo) instead of the uphs message, so pub/app stays small. Same result as bridge.js «uphs». */
  try{const U=out.find(m=>m&&m.t==='uphs'&&m.items);if(U){const by={};const keep=[];U.items.forEach(x=>{if(x&&x.pid&&x.url&&!x.un)(by[x.pid]=by[x.pid]||[]).push(x);else keep.push(x)});
   out.forEach(m=>{if(m&&m.t==='addq'&&m.ps)m.ps=m.ps.map(p=>{const L=p&&by[p.id];if(!L)return p;delete by[p.id];const q=Object.assign({},p);const ph=!q.imgUrl&&(!q.img||/^ph_/.test(String(q.img)));
    let gal=(q.gal&&q.gal.length)?q.gal.slice():(ph?[]:[q.imgUrl||q.img||q.id]);let cr=(q.cr||[]).slice();while(cr.length<gal.length)cr.push('');
    L.forEach(x=>{if(gal.includes(x.url))return;gal.push(x.url);cr.push(String(x.by&&x.by!=='مستخدم'?x.by:'مستخدم · Trekker').replace(/^©\s*/,''))});
    q.gal=gal;q.cr=cr;if(ph&&gal.length)q.imgUrl=gal[0];return q})});
   Object.values(by).forEach(L=>L.forEach(x=>keep.push(x)));U.items=keep;}}catch(e){console.warn('photo fold',e)}
  /* Disk IO budget ran out on 2026-12-01: the multi-MB row was rewritten on every admin load. Write only when the content really changed. */
  const js=JSON.stringify(out);let h;if(js===_lastJs)h=_lastH;else{h=0;for(let i=0;i<js.length;i++)h=(h*31+js.charCodeAt(i))|0;h=js.length+':'+h;_lastJs=js;_lastH=h}
  let same=false,plok=false;try{same=localStorage.getItem('tk-pubh')===h;plok=!!localStorage.getItem('tk-plok')}catch(e){}if(same&&plok)return;
  if(_busy&&Date.now()-_busy<90000){clearTimeout(t);t=setTimeout(pub,5000);return}_busy=Date.now();pubSt(1);try{
  /* 2026-12-03 (Ahmed «ابدأ الحين»): places live in their own table, one row per place; only new/changed places are uploaded. pub/app keeps the rest (small). Falls back to the old single file until the table exists. */
  let msgs=out,pl=null;try{pl=await Promise.race([plSync(out),new Promise((_,j)=>setTimeout(()=>j('timeout'),80000))])}catch(e){console.warn('places',e);plBar('');pubSt(3);clearTimeout(t);t=setTimeout(pub,30000);return}
  if(pl==='blocked'){pubSt(0);return}
  if(pl)msgs=pl.msgs;else{if(same)return;
  /* and never shrink the app by a lot without Ahmed saying so */
  const cnt=ms=>(ms||[]).reduce((n,m)=>n+(m&&m.t==='addq'&&m.ps?m.ps.length:0),0),n1=cnt(out);
  if(!window.TK_PUBOK){try{const d=await DB.doc('pub/app').get(),n0=d&&d.exists?cnt((d.data()||{}).msgs):0;
   if(n0>50&&n1<n0*0.8){pubBlock(n0,n1);return}}catch(e){clearTimeout(t);t=setTimeout(pub,30000);return}}}
  try{await DB.doc('pub/app').set({msgs,ts:Date.now()});pubSt(2);try{localStorage.setItem('tk-pubh',h);if(pl)localStorage.setItem('tk-plok','1')}catch(e){}}catch(e){console.warn('pub',e);pubSt(3);clearTimeout(t);t=setTimeout(pub,30000)}}finally{_busy=false;{const pn=document.querySelector('.tkn[data-id="pub"]');if(pn&&/جار[يٍ] النشر|Publishing/.test(pn.textContent))pubSt(0)}}}
 /* 2026-12-03 (Ahmed: an edit never reached the app and nothing said so): small status pill 1 = publishing, 2 = published ✓, 3 = failed (retrying), 0 = hide */
 function pubSt(k,why){if(!k){tkNote('pub','');return}const en=window.I18N&&I18N.lang==='en';tkNote('pub',k===4?(en?'Waiting for data to load before publishing… ':'بانتظار تحميل البيانات قبل النشر… ')+(why||''):k===1?(en?'Publishing to the app…':'جارٍ النشر في التطبيق…'):k===2?(en?'Published to the app ✓':'نُشر في التطبيق ✓'):(en?'Not published yet, retrying…':'لم يُنشر بعد، سنحاول مرة ثانية…'),k===2?'ok':k===1?'info':'warn',k===1||k===4)}
 let _busy=0,_wait=0,_lastJs='',_lastH='';
 const CJ=v=>v===null||typeof v!=='object'?(v===undefined||typeof v==='function'?'null':JSON.stringify(v)):Array.isArray(v)?'['+v.map(CJ).join(',')+']':'{'+Object.keys(v).sort().filter(k=>v[k]!==undefined&&typeof v[k]!=='function').map(k=>JSON.stringify(k)+':'+CJ(v[k])).join(',')+'}'; /* 2026-12-03: key order does not count (the server's jsonb reorders keys), so a place is re-sent only when its content really changed */
 const plH=s=>{let a=0,b=0;for(let i=0;i<s.length;i++){const c=s.charCodeAt(i);a=(a*31+c)|0;b=(b*131+c)|0}return s.length.toString(36)+'.'+(a>>>0).toString(36)+(b>>>0).toString(36)};
 const PLC=new Map(); /* 2026-12-04: place hashes are remembered; only places whose content changed are re-hashed (re-hashing ~8,600 places froze phones after each approve) */
 function plBar(txt){tkNote('pl',txt||'','info',1)}
 async function plSync(out){const sb=window.TK_SBC;if(!sb)return null;
  const pr=await sb.from('places').select('id').limit(1);if(pr.error){if(/PGRST205|42P01|does not exist|schema cache/i.test(String(pr.error.code||'')+' '+String(pr.error.message||'')))return null;throw pr.error}
  const seen=new Set(),L=[];out.forEach(m=>{if(m&&m.t==='addq'&&m.ps)m.ps.forEach(p=>{if(p&&p.id&&!seen.has(p.id)){seen.add(p.id);L.push(p)}})});
  const srv=new Map();let mx=-1;for(let a=0;;a+=1000){const r=await sb.from('places').select('id,h,del,o').order('id').range(a,a+999);if(r.error)throw r.error;r.data.forEach(x=>{srv.set(x.id,x);if(x.o>mx)mx=x.o});if(r.data.length<1000)break}
  const live=[...srv.values()].filter(x=>!x.del).length;
  if(!window.TK_PUBOK&&live>50&&L.length<live*0.8){pubBlock(live,L.length);return 'blocked'}
  const up=[];L.forEach((p,i)=>{const j=JSON.stringify(p),c=PLC.get(p.id);let h;if(c&&c[0]===j)h=c[1];else{h='2'+plH(CJ(p));PLC.set(p.id,[j,h])}const x=srv.get(p.id);if(!x||x.h!==h||x.del)up.push({id:p.id,data:p,h,del:false,o:x?x.o:++mx})});
  const gone=[...srv.values()].filter(x=>!x.del&&!seen.has(x.id)).map(x=>x.id);
  const en=window.I18N&&I18N.lang==='en';
  for(let i=0;i<up.length;i+=250){if(up.length>250)plBar((en?'Publishing places ':'جارٍ نشر الأماكن ')+Math.min(i+250,up.length)+' / '+up.length);const r=await sb.from('places').upsert(up.slice(i,i+250));if(r.error)throw r.error}
  for(let i=0;i<gone.length;i+=200){const r=await sb.from('places').update({del:true}).in('id',gone.slice(i,i+200));if(r.error)throw r.error}
  if((up.length||gone.length)&&window.TK_SAVED)TK_SAVED();
  plBar('');const msgs=[];let put=false;out.forEach(m=>{if(m&&m.t==='addq'){if(!put){msgs.push({t:'pl',n:L.length});put=true}}else msgs.push(m)});if(!put)msgs.unshift({t:'pl',n:L.length});
  return {msgs,n:L.length,up:up.length,gone:gone.length}}
 function pubBlock(n0,n1){if(document.getElementById('tkpubb'))return;const en=I18N.lang==='en',d=document.createElement('div');d.id='tkpubb';
  d.style.cssText='position:fixed;left:12px;right:12px;bottom:12px;z-index:9999;background:#7a1f1f;color:#fff;padding:12px 14px;border-radius:12px;font-size:14px;box-shadow:0 6px 24px #0006';
  d.innerHTML=(en?'Not published: the app has '+n0+' places and this page would leave '+n1+'. Reload the page first.':'لم أنشر: في التطبيق '+n0+' مكان وهذه الصفحة ستجعلها '+n1+'. حدّث الصفحة أولاً.')+' <button style="margin-inline-start:8px">'+(en?'Publish anyway':'انشر رغم ذلك')+'</button> <button>✕</button>';
  const b=d.querySelectorAll('button');b[0].onclick=()=>{window.TK_PUBOK=1;d.remove();pub()};b[1].onclick=()=>d.remove();document.body.appendChild(d)}
 window.TK_PUB=pub;window.TK_PLSYNC=plSync;const w=setInterval(()=>{if(typeof DB!=='undefined'&&DB){clearInterval(w);setTimeout(pub,4000);offerImport()}},1000);
 /* first run on the new server: offer to bring in the data exported from the old admin */
 async function offerImport(){try{const a=await DB.doc('promo/state').get(),b=await DB.doc('st/rev').get();if(a.exists||b.exists)return}catch(e){return}
  const en=I18N.lang==='en',d=document.createElement('div');d.id='tkimp';
  d.style.cssText='position:fixed;z-index:9999;inset-inline:16px;bottom:16px;max-width:520px;margin-inline:auto;background:#0f172a;color:#fff;border-radius:16px;padding:16px 18px;box-shadow:0 10px 30px rgba(0,0,0,.3);font:14px/1.6 system-ui,sans-serif';
  d.innerHTML='<b style="display:block;font-size:15px;margin-bottom:4px">'+(en?'Bring in your data from the old admin':'انقل بياناتك من الأدمن القديم')+'</b>'+(en?'Pick the file trekker-admin-data.json.':'اختر ملف trekker-admin-data.json.')+
   '<div style="display:flex;gap:8px;margin-top:10px"><label style="background:#C9B48A;color:#0f172a;font-weight:700;border-radius:10px;padding:8px 14px;cursor:pointer">'+(en?'Choose file':'اختر الملف')+'<input type="file" accept=".json,application/json" hidden></label><button style="background:none;border:1px solid #475569;color:#cbd5e1;border-radius:10px;padding:8px 14px;cursor:pointer">'+(en?'Later':'لاحقاً')+'</button></div><div class="st" style="margin-top:8px;color:#fca5a5"></div>';
  document.body.appendChild(d);d.querySelector('button').onclick=()=>d.remove();
  d.querySelector('input').onchange=async e=>{const f=e.target.files[0];if(!f)return;const st=d.querySelector('.st');
   try{const j=JSON.parse(await f.text());const docs=j&&j.docs;if(!docs)throw new Error('bad file');const ks=Object.keys(docs);
    for(let i=0;i<ks.length;i++){st.style.color='#cbd5e1';st.textContent=(i+1)+' / '+ks.length;await DB.doc(ks[i]).set(docs[ks[i]])}
    st.style.color='#86efac';st.textContent=en?'Done. Reloading…':'تم. جارٍ إعادة التحميل…';setTimeout(()=>location.reload(),1200)}
   catch(err){st.textContent=(en?'Could not import: ':'تعذّر الاستيراد: ')+(err&&err.message||err)}}}
})();
</script>
"""
ROWS = r"""
<script>
/* 2026-12-03 (Ahmed «سوه»): the review list (tk-imp) and the approved/rejected places (tk-rev) live in table review_rows, one row per place.
   A change uploads only the rows that changed; other devices download only rows changed since their last visit.
   Until the table exists (tools/supabase-setup-10-review.sql) the old st/rev and st/imp files keep working. */
(function(){const sb=window.TK_SBC;if(!sb||window.TK_STAGING){window.TK_ROWS_OK=1;return}
 const T='review_rows',LS=localStorage,K2=['tk-rev','tk-imp'],on=()=>{try{return LS.getItem('tk-rows')==='1'}catch(e){return false}};
 const H=s=>{let a=0,b=0;for(let i=0;i<s.length;i++){const c=s.charCodeAt(i);a=(a*31+c)|0;b=(b*131+c)|0}return s.length.toString(36)+'.'+(a>>>0).toString(36)+(b>>>0).toString(36)};
 const CJ=v=>v===null||typeof v!=='object'?(v===undefined||typeof v==='function'?'null':JSON.stringify(v)):Array.isArray(v)?'['+v.map(CJ).join(',')+']':'{'+Object.keys(v).sort().filter(k=>v[k]!==undefined&&typeof v[k]!=='function').map(k=>JSON.stringify(k)+':'+CJ(v[k])).join(',')+'}'; /* 2026-12-03: key order does not count (the server's jsonb reorders keys), so a place is re-sent only when its content really changed */
 const en=()=>window.I18N&&I18N.lang==='en',missing=e=>/PGRST205|42P01|does not exist|schema cache/i.test(String(e&&e.code||'')+' '+String(e&&e.message||''));
 let B={},ts='',busy=false,again=false,mine=false,pt=null;const JC=new Map();
 const ldB=()=>{try{B=JSON.parse(LS.getItem('tk-rowsh')||'{}')||{}}catch(e){B={}}try{ts=LS.getItem('tk-rowsts')||''}catch(e){ts=''}};
 const svB=()=>{try{LS.setItem('tk-rowsh',JSON.stringify(B));LS.setItem('tk-rowsts',ts||'')}catch(e){console.warn('rows base',e)}mirror()};
 /* 2026-12-09 (Ahmed's phone showed 94 places and «did not load all review data»): the phone's storage was full, so the review lists
    were lost on reload while the sync baseline stayed, and only changes were downloaded. Now a full copy (lists + baseline) is kept in
    IndexedDB, and a page whose lists are missing restores them from that copy, or downloads everything again, before anything else runs. */
 const idb=(m,v)=>new Promise((ok,no)=>{try{const q=indexedDB.open('tk-admin',1);q.onupgradeneeded=()=>q.result.createObjectStore('kv');q.onerror=()=>no(q.error);
  q.onsuccess=()=>{const d=q.result,t=d.transaction('kv',m==='get'?'readonly':'readwrite'),st=t.objectStore('kv'),r=m==='get'?st.get('rows'):st.put(v,'rows');
   t.oncomplete=()=>{d.close();ok(r.result)};t.onerror=t.onabort=()=>{d.close();no(t.error)}}}catch(e){no(e)}});
 const shrunk=cur=>{let okGone=0,okB=0,nB=0;Object.keys(B).forEach(key=>{nB++;if(key.slice(0,3)==='ok|'){okB++;if(!cur.has(key))okGone++}});
  return nB>20&&!cur.size||nB>100&&(cur.size<nB*0.5||okGone>50&&okGone>okB*0.3)};
 let mt=null,msig='';const copy=async()=>{clearTimeout(mt);try{const sig=ts+'|'+Object.keys(B).length;if(!ts||sig===msig||shrunk(rows()))return;msig=sig;
  await idb('put',{ts,B:JSON.stringify(B),rev:JSON.stringify(REVST),imp:JSON.stringify(IMPS),n:Object.keys(B).length,at:Date.now()})}catch(e){console.warn('rows copy',e)}};
 function mirror(){clearTimeout(mt);mt=setTimeout(copy,3000)}
 async function heal(){let n=0;try{n=+(sessionStorage.getItem('tk-heal')||0)}catch(e){}
  if(n>=2){bar('');window.TK_HEALFAIL=1;stWarn(en()?'This browser\'s storage is full, so the review list cannot be kept on this device. Do not press «Publish anyway». Use the laptop and tell Claude.':'ذاكرة المتصفح في هذا الجهاز ممتلئة، فلا يمكن حفظ المراجعة فيه. لا تضغط «انشر رغم ذلك». استخدم اللابتوب وأخبر Claude.');return true}
  try{sessionStorage.setItem('tk-heal',String(n+1))}catch(e){}
  bar(en()?'Restoring the review list on this device…':'جارٍ استرجاع المراجعة على هذا الجهاز…');
  try{const m=await idb('get');if(m&&m.rev&&m.B&&m.n>=Object.keys(B).length*0.9){REVST=JSON.parse(m.rev);IMPS=JSON.parse(m.imp||'[]');B=JSON.parse(m.B);ts=m.ts;
    if(!shrunk(rows())){await pull(false);saveLocal();svB();await copy();bar('');stReload();return true}}}catch(e){console.warn('rows restore',e)}
  return false}
 function bar(t){tkNote('rows',t||'',/ما قدرت|ما نجح|امتلت|تعذّر|لم تنجح|امتلأت|failed|full|Could not/i.test(t||'')?'err':'info',1)}
 /* the local lists as rows: ok|pid, no|pid, rx|setting, imp|id */
 function rows(){const m=new Map(),R=REVST||{};Object.keys(R.ok||{}).forEach(id=>m.set('ok|'+id,{k:'ok',id,v:R.ok[id]}));
  (R.no||[]).forEach(id=>m.set('no|'+id,{k:'no',id:String(id),v:1}));
  Object.keys(R).forEach(x=>{if(x!=='ok'&&x!=='no')m.set('rx|'+x,{k:'rx',id:x,v:R[x]})});
  (IMPS||[]).forEach((it,i)=>{if(it&&it.id!=null)m.set('imp|'+it.id,{k:'imp',id:String(it.id),v:it,o:i})});return m}
 function saveLocal(){mine=true;_stApplying=true;try{revSaveNow();impSaveNow()}finally{_stApplying=false;mine=false}}
 function apply(list,full){
  if(full){const R={},ok={},no=[],imp=[];B={};list.forEach(r=>{if(r.del||r.k==='meta')return;B[r.k+'|'+r.id]=r.h;
    if(r.k==='ok')ok[r.id]=r.v;else if(r.k==='no')no.push(r.id);else if(r.k==='rx')R[r.id]=r.v;else if(r.k==='imp')imp.push(r)});
   imp.sort((a,b)=>a.o-b.o);R.ok=ok;R.no=no;const I=imp.map(r=>r.v);
   const ch=JSON.stringify(R)!==JSON.stringify(REVST)||JSON.stringify(I)!==JSON.stringify(IMPS);REVST=R;IMPS=I;return ch}
  const cur=rows();let ch=0;
  list.forEach(r=>{if(r.k==='meta')return;const key=r.k+'|'+r.id;
   if(r.del){delete B[key];if(!cur.has(key))return;ch++;
    if(r.k==='ok')delete REVST.ok[r.id];else if(r.k==='no')REVST.no=REVST.no.filter(x=>String(x)!==r.id);else if(r.k==='rx')delete REVST[r.id];else if(r.k==='imp')IMPS=IMPS.filter(x=>String(x.id)!==r.id);return}
   if(B[key]===r.h)return;B[key]=r.h;const c=cur.get(key);if(c&&'2'+H(CJ(c.v))===r.h)return;ch++;
   if(r.k==='ok')(REVST.ok=REVST.ok||{})[r.id]=r.v;else if(r.k==='no'){REVST.no=REVST.no||[];if(!REVST.no.some(x=>String(x)===r.id))REVST.no.push(r.id)}
   else if(r.k==='rx')REVST[r.id]=r.v;else if(r.k==='imp'){const i=IMPS.findIndex(x=>String(x.id)===r.id);if(i>=0)IMPS[i]=r.v;else IMPS.push(r.v)}});
  return ch>0}
 async function pull(full){let a=0,list=[],mx=full?'':ts;
  for(;;){let q=sb.from(T).select('k,id,v,h,o,del,updated_at');if(!full&&ts)q=q.gt('updated_at',new Date(Date.parse(ts)-120000).toISOString());
   const r=await q.order('k').order('id').range(a,a+999);if(r.error)throw r.error;list=list.concat(r.data);r.data.forEach(x=>{if(!mx||x.updated_at>mx)mx=x.updated_at});
   if(full&&list.length>1000)bar((en()?'Loading the review list ':'جارٍ تحميل المراجعة ')+list.length);if(r.data.length<1000)break;a+=1000}
  bar('');const ch=apply(list,full);ts=mx||ts;if(ts&&window.TK_SAVED)TK_SAVED(ts);svB();if(ch)saveLocal();return ch}
 async function push(){const cur=rows(),up=[],gone={};let okGone=0,okB=0,nB=0;
  /* 2026-12-04 (Ahmed: rejecting places felt slow): hashing every approved place (~8,000) after each tap froze the phone; now only rows whose JSON changed are re-hashed */cur.forEach((r,key)=>{const j=JSON.stringify(r.v),c=JC.get(key);let h;if(c&&c[0]===j)h=c[1];else{h='2'+H(CJ(r.v));JC.set(key,[j,h])}if(B[key]!==h)up.push({k:r.k,id:r.id,v:r.v,h,o:r.o||0,del:false,key})});
  Object.keys(B).forEach(key=>{nB++;if(key.slice(0,3)==='ok|')okB++;if(!cur.has(key)){const i=key.indexOf('|'),k=key.slice(0,i);(gone[k]=gone[k]||[]).push(key.slice(i+1));if(k==='ok')okGone++}});
  if(!up.length&&!Object.keys(gone).length)return;
  /* a page that could not load its lists must never wipe the server */
  if(!window.TK_STOK&&(nB>20&&!cur.size||nB>100&&(cur.size<nB*0.5||okGone>50&&okGone>okB*0.3))){stWarn(en()?'This page did not load all review data, so nothing was saved. Reload the page.':'هذه الصفحة لم تحمّل كل بيانات المراجعة، لذلك لم أحفظ شيئاً. حدّث الصفحة.');return}
  try{for(let i=0;i<up.length;i+=250){const b=up.slice(i,i+250);if(up.length>250)bar((en()?'Saving review ':'جارٍ حفظ المراجعة ')+Math.min(i+250,up.length)+' / '+up.length);
    const r=await sb.from(T).upsert(b.map(x=>({k:x.k,id:x.id,v:x.v,h:x.h,o:x.o,del:false})));if(r.error)throw r.error;b.forEach(x=>{B[x.key]=x.h})}
   for(const k in gone)for(let i=0;i<gone[k].length;i+=200){const ids=gone[k].slice(i,i+200);const r=await sb.from(T).update({del:true}).eq('k',k).in('id',ids);if(r.error)throw r.error;ids.forEach(id=>{delete B[k+'|'+id]})}if(window.TK_SAVED)TK_SAVED()}
  finally{bar('');svB()}}
 async function sync(){if(!on()||!_stReady['tk-rev']||!(await signed()))return;if(busy){again=true;return}busy=true;
  try{await push();if(await pull(false))stReload()}catch(e){console.warn('rows',e);clearTimeout(pt);pt=setTimeout(sync,30000)}
  finally{busy=false;if(again){again=false;setTimeout(sync,500)}}}
 window.TK_ROWSYNC=sync;
 /* 2026-12-12: before this device is signed out, send the waiting review changes now (see TK_FLUSH_ALL) */
 window.TK_ROWS_FLUSH=async()=>{clearTimeout(pt);for(let i=0;i<40&&busy;i++)await new Promise(r=>setTimeout(r,200));await sync()};
 const so=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){so.call(this,k,v);try{if(this===LS&&K2.includes(k)&&!mine&&!_stApplying&&on()&&_stReady[k]){clearTimeout(pt);pt=setTimeout(sync,2500)}}catch(e){}}; /* 2026-12-04: wait for a pause in tapping, so 10 quick rejects save once */
 /* 2026-12-04 (Ahmed saw «permission denied for table review_rows» on the login screen): sync only while signed in */
 const signed=async()=>{try{const {data}=await sb.auth.getSession();return !!(data&&data.session)}catch(e){return false}};
 async function start(){if(!(await signed())){bar('');setTimeout(start,3000);return}ldB();
  if(on()){let full=!ts||!Object.keys(B).length;
   if(!full&&shrunk(rows())){if(await heal())return;full=true}else try{sessionStorage.removeItem('tk-heal')}catch(e){}
   /* 2026-12-03: this device's lists were synced before, so the page (and publishing) can work at once; uploading/downloading changes runs behind */
   if(!full)K2.forEach(k=>{_stReady[k]=true});
   try{if(!full)await push();const ch=await pull(full);K2.forEach(k=>{_stReady[k]=true});bar('');window.TK_ROWS_OK=1;if(ch){if(full)await copy();stReload();return}}
   catch(e){console.warn('rows start',e);if(missing(e)){try{LS.removeItem('tk-rows')}catch(x){}location.reload();return}
    window.TK_ROWS_OK=1;bar((en()?'Review sync failed, retrying: ':'لم تنجح مزامنة المراجعة، سأحاول مرة ثانية: ')+String(e&&(e.message||e.code)||e).slice(0,90));setTimeout(start,20000);return}
   setInterval(()=>{if(document.visibilityState==='visible')sync()},30000);addEventListener('focus',()=>sync());return}
  window.TK_ROWS_OK=1;
  /* first time on this device: once the old lists have loaded, check the table; the first device copies the lists into it */
  const w=setInterval(async()=>{if(typeof DB==='undefined'||!DB||!K2.every(k=>_stReady[k]))return;clearInterval(w);
   try{const pr=await sb.from(T).select('id').eq('k','meta').eq('id','mig').maybeSingle();if(pr.error){if(missing(pr.error))return;throw pr.error}
    if(!pr.data){if(window._stBroken){bar(en()?'Browser storage is full; reload the page to move the review list':'امتلأت ذاكرة المتصفح، حدّث الصفحة لأنقل المراجعة');return}try{svFlush()}catch(e){}B={};
     const n=rows().size;bar((en()?'Moving the review list to the server… ':'جارٍ نقل المراجعة إلى الخادم… ')+n);await push();
     const r=await sb.from(T).upsert({k:'meta',id:'mig',v:{at:Date.now(),n},h:'m'});if(r.error)throw r.error}
    LS.setItem('tk-rows','1');LS.removeItem('tk-rowsh');LS.removeItem('tk-rowsts');try{toast(en()?'Review list now syncs row by row':'أصبحت المراجعة تُحفظ على الخادم مكاناً مكاناً')}catch(e){}setTimeout(()=>location.reload(),800)}
   catch(e){console.warn('rows move',e);bar((en()?'Could not move the review list, retrying in a minute: ':'تعذّر نقل المراجعة، سأحاول بعد دقيقة: ')+String(e&&(e.message||e.code)||e).slice(0,80));setTimeout(()=>{bar('');start()},60000)}},1000)}
 start()})();
</script>
"""
CHPW = r"""
<script>
/* Change password (signed in), or set a new one after the email reset link (recovery=true). */
(function(){const sb=window.TK_SBC;if(!sb)return;const T=x=>{try{return gT(x)}catch(e){return x}};
 [['تغيير كلمة المرور','Change password'],['كلمة المرور الحالية','Current password'],['كلمة المرور الجديدة','New password'],['أعد كتابة كلمة المرور الجديدة','Repeat the new password'],['حفظ','Save'],['إلغاء','Cancel'],
  ['كلمة المرور الحالية غير صحيحة','Current password is wrong'],['يجب أن تكون كلمة المرور 8 أحرف أو أكثر','Password must be 8 characters or more'],['كلمتا المرور غير متطابقتين','The passwords don\'t match'],
  ['تم تغيير كلمة المرور','Password changed'],['تعذّر تغييرها: ','Could not change it: '],['نسيت كلمة المرور؟','Forgot password?'],['اكتب بريدك الإلكتروني أولاً','Type your email first'],
  ['أرسلنا رابط تغيير كلمة المرور إلى بريدك','We sent a password reset link to your email'],['الرمز من تطبيق المصادقة','Code from the authenticator app'],['التحقق بخطوتين','Two-step verification'],['اكتب الرمز من تطبيق المصادقة في هاتفك','Enter the code from the authenticator app on your phone'],['تأكيد','Confirm'],['رجوع','Back'],['الرمز خاطئ، حاول مرة ثانية','Wrong code, try again'],
  ['التحقق بخطوتين مفعّل','Two-step verification is on'],['إيقاف التحقق بخطوتين','Turn off two-step verification'],['إغلاق','Close'],['تفعيل','Turn on'],
  ['1. نزّل تطبيق Google Authenticator أو Microsoft Authenticator على هاتفك.','1. Install Google Authenticator or Microsoft Authenticator on your phone.'],['2. افتحه واضغط + وصوّر هذا الرمز.','2. Open it, tap + and scan this code.'],['أو اكتب هذا المفتاح يدوياً:','Or type this key manually:'],['3. اكتب الرمز الذي يظهر لك (6 أرقام).','3. Enter the 6-digit code it shows.'],
  ['تم تفعيل التحقق بخطوتين','Two-step verification turned on'],['تم إيقاف التحقق بخطوتين','Two-step verification turned off'],['من الآن، كل دخول إلى الأدمن يطلب كلمة المرور والرمز من التطبيق.','From now on every admin sign-in asks for your password and the code from the app.'],['تعذّر ذلك: ','Could not: '],['تعذّر إرسال الرابط، حاول بعد قليل','Could not send the link, try again shortly'],['اختر كلمة مرور جديدة','Choose a new password']
 ].forEach(w=>{try{I18N.word(w[0],w[1])}catch(e){}});
 window.TK_CHPW=function(rec){document.getElementById('tkpw')?.remove();const d=document.createElement('div');d.id='tkpw';
  d.style.cssText='position:fixed;inset:0;z-index:10000;background:rgba(15,23,42,.55);display:grid;place-items:center;padding:16px;font:15px/1.6 inherit';
  const inp=(id,ph,ac)=>'<label style="display:block;font-size:13.5px;margin:10px 0 4px;color:#475569">'+T(ph)+'</label><input type="password" id="'+id+'" dir="ltr" autocomplete="'+ac+'" style="width:100%;padding:11px 12px;border:1px solid #cbd5e1;border-radius:10px;font:15px system-ui">';
  d.innerHTML='<form style="background:#fff;color:#0f172a;border-radius:18px;padding:20px 20px 16px;width:100%;max-width:400px;box-shadow:0 20px 50px rgba(0,0,0,.3)"><b style="font-size:18px">'+T(rec?'اختر كلمة مرور جديدة':'تغيير كلمة المرور')+'</b>'+
   (rec?'':inp('pw0','كلمة المرور الحالية','current-password'))+inp('pw1','كلمة المرور الجديدة','new-password')+inp('pw2','أعد كتابة كلمة المرور الجديدة','new-password')+
   '<div class="mf" hidden>'+inp('pwc','الرمز من تطبيق المصادقة','one-time-code')+'</div>'+
   '<div class="er" style="color:#dc2626;min-height:22px;font-size:13.5px;margin-top:8px"></div><div style="display:flex;gap:8px"><button type="submit" style="flex:1;background:#1E3A5F;color:#fff;border:0;border-radius:12px;padding:12px;font-weight:700;cursor:pointer">'+T('حفظ')+'</button><button type="button" class="cx" style="background:none;border:1px solid #cbd5e1;border-radius:12px;padding:12px 16px;cursor:pointer">'+T('إلغاء')+'</button></div></form>';
  document.body.appendChild(d);const f=d.querySelector('form'),er=d.querySelector('.er'),v=id=>(d.querySelector('#'+id)||{}).value||'';
  d.querySelector('.cx').onclick=()=>d.remove();setTimeout(()=>f.querySelector('input').focus(),50);
  let fac=null;sb.auth.mfa.listFactors().then(({data})=>{fac=data&&data.totp&&data.totp[0];if(fac){const m=d.querySelector('.mf');m.hidden=false;const x=m.querySelector('input');x.type='text';x.inputMode='numeric';x.maxLength=6}}).catch(()=>{});
  f.onsubmit=async e=>{e.preventDefault();er.textContent='';const b=f.querySelector('[type=submit]');
   if(v('pw1').length<8){er.textContent=T('يجب أن تكون كلمة المرور 8 أحرف أو أكثر');return}
   if(v('pw1')!==v('pw2')){er.textContent=T('كلمتا المرور غير متطابقتين');return}
   b.disabled=true;try{
    if(!rec){const {data}=await sb.auth.getSession();const em=data&&data.session&&data.session.user.email;
     const r=await sb.auth.signInWithPassword({email:em,password:v('pw0')});if(r.error){er.textContent=T('كلمة المرور الحالية غير صحيحة');return}}
    if(fac){const r=await sb.auth.mfa.challengeAndVerify({factorId:fac.id,code:v('pwc').trim()});if(r.error){er.textContent=T('الرمز خاطئ، حاول مرة ثانية');return}}
    const {error}=await sb.auth.updateUser({password:v('pw1')});if(error){er.textContent=T('تعذّر تغييرها: ')+error.message;return}
    d.remove();try{toast(T('تم تغيير كلمة المرور'))}catch(e){}if(rec){try{history.replaceState(null,'',location.pathname)}catch(e){}document.getElementById('gate').hidden=true}
   }finally{b.disabled=false}}};
 /* 2026-12-03: re-check the password (+ 2-step code when on) before a big delete. Resolves true/false. */
 window.TK_REAUTH=function(title,msg){return new Promise(res=>{document.getElementById('tkpw')?.remove();const d=document.createElement('div');d.id='tkpw';
  d.style.cssText='position:fixed;inset:0;z-index:10060;background:rgba(15,23,42,.6);display:grid;place-items:center;padding:16px';
  const inp=(id,ph,ac,t)=>'<label style="display:block;font-size:13.5px;margin:10px 0 4px;color:#475569">'+T(ph)+'</label><input type="'+(t||'password')+'" id="'+id+'" dir="ltr" autocomplete="'+ac+'" style="width:100%;padding:11px 12px;border:1px solid #cbd5e1;border-radius:10px;font:15px system-ui">';
  const e=x=>String(x||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  d.innerHTML='<form style="background:#fff;color:#0f172a;border-radius:18px;padding:20px 20px 16px;width:100%;max-width:420px;box-shadow:0 20px 50px rgba(0,0,0,.35);font:15px/1.7 system-ui,sans-serif"><b style="font-size:18px;color:#b91c1c">'+e(title)+'</b><p style="margin:8px 0 0;font-size:14px">'+e(msg)+'</p>'+
   inp('ra0','كلمة المرور الحالية','current-password')+'<div class="mf" hidden>'+inp('rac','الرمز من تطبيق المصادقة','one-time-code','text')+'</div>'+
   '<div class="er" style="color:#dc2626;min-height:22px;font-size:13.5px;margin-top:8px"></div><div style="display:flex;gap:8px"><button type="submit" style="flex:1;background:#dc2626;color:#fff;border:0;border-radius:12px;padding:12px;font-weight:700;cursor:pointer">'+T('تأكيد')+'</button><button type="button" class="cx" style="background:none;border:1px solid #cbd5e1;border-radius:12px;padding:12px 16px;cursor:pointer">'+T('إلغاء')+'</button></div></form>';
  document.body.appendChild(d);const f=d.querySelector('form'),er=d.querySelector('.er'),v=id=>(d.querySelector('#'+id)||{}).value||'';
  const done=x=>{d.remove();res(x)};d.querySelector('.cx').onclick=()=>done(false);setTimeout(()=>d.querySelector('#ra0').focus(),50);
  let fac=null;sb.auth.mfa.listFactors().then(({data})=>{fac=data&&data.totp&&data.totp[0];if(fac){d.querySelector('.mf').hidden=false;const x=d.querySelector('#rac');x.inputMode='numeric';x.maxLength=6}}).catch(()=>{});
  f.onsubmit=async ev=>{ev.preventDefault();er.textContent='';const b=f.querySelector('[type=submit]');if(!v('ra0')){er.textContent=T('كلمة المرور الحالية غير صحيحة');return}b.disabled=true;try{
    const {data}=await sb.auth.getSession();const em=data&&data.session&&data.session.user.email;if(!em){er.textContent=T('تعذّر ذلك: ')+'session';return}
    const r=await sb.auth.signInWithPassword({email:em,password:v('ra0')});if(r.error){er.textContent=T('كلمة المرور الحالية غير صحيحة');return}
    if(fac){const c=await sb.auth.mfa.challengeAndVerify({factorId:fac.id,code:v('rac').trim()});if(c.error){er.textContent=T('الرمز خاطئ، حاول مرة ثانية');return}}
    done(true)}catch(x){er.textContent=T('تعذّر ذلك: ')+(x&&x.message||x)}finally{b.disabled=false}}})};
 /* two-step verification with an authenticator app (TOTP) */
 const box=html=>{document.getElementById('tkpw')?.remove();const d=document.createElement('div');d.id='tkpw';
  d.style.cssText='position:fixed;inset:0;z-index:10000;background:rgba(15,23,42,.55);display:grid;place-items:center;padding:16px;overflow:auto';
  d.innerHTML='<form style="background:#fff;color:#0f172a;border-radius:18px;padding:20px 20px 16px;width:100%;max-width:420px;box-shadow:0 20px 50px rgba(0,0,0,.3);font:15px/1.7 system-ui,sans-serif">'+html+'</form>';document.body.appendChild(d);return d};
 const btns=(ok)=>'<div class="er" style="color:#dc2626;min-height:22px;font-size:13.5px;margin-top:8px"></div><div style="display:flex;gap:8px">'+(ok?'<button type="submit" style="flex:1;background:#1E3A5F;color:#fff;border:0;border-radius:12px;padding:12px;font-weight:700;cursor:pointer">'+T(ok)+'</button>':'')+'<button type="button" class="cx" style="'+(ok?'':'flex:1;')+'background:none;border:1px solid #cbd5e1;border-radius:12px;padding:12px 16px;cursor:pointer">'+T(ok?'إلغاء':'إغلاق')+'</button></div>';
 /* 2026-12-12 (Ahmed «trust device وياخذ بصمتي او الفيس ايدي ويفتح على طول بس بال apk»): only in the Android admin app.
    After a full login (password + 2-step code) the phone can be trusted; the app then opens with fingerprint / face. */
 [['ثق بهذا الجهاز (البصمة)','Trust this device (fingerprint)'],['إيقاف الفتح بالبصمة','Turn off fingerprint unlock'],['ثق بهذا الجهاز؟','Trust this device?'],
  ['افتح الأدمن من هذا الهاتف ببصمتك أو وجهك بدل تسجيل الدخول كل مرة. يُقفل التطبيق عند الخروج منه، وتنتهي الثقة بعد 30 يوماً.','Open the admin on this phone with your fingerprint or face instead of signing in every time. The app locks when you leave it, and trust ends after 30 days.'],
  ['نعم، ثق به','Yes, trust it'],['ليس الآن','Not now'],['هذا الجهاز موثوق: يفتح بالبصمة','This device is trusted: it opens with your fingerprint'],['تم إيقاف الفتح بالبصمة','Fingerprint unlock turned off'],['لم يكتمل التحقق','Verification not completed']
 ].forEach(w=>{try{I18N.word(w[0],w[1])}catch(e){}});
 (function(){const APK=window.TK_APK,M=window.TkAdmin;if(!APK||!APK.bio||!M)return;
  const lbl=()=>T(APK.trusted?'إيقاف الفتح بالبصمة':'ثق بهذا الجهاز (البصمة)');let btn=null;
  M.onmessage=e=>{let d;try{d=JSON.parse(e.data)}catch(x){return}APK.trusted=!!d.trusted;APK.bio=!!d.bio;if(btn)btn.textContent=lbl();
   try{toast(T(d.t==='trust'?(d.ok?'هذا الجهاز موثوق: يفتح بالبصمة':'لم يكتمل التحقق'):'تم إيقاف الفتح بالبصمة'))}catch(x){}};
  const ask=()=>{const d=box('<b style="font-size:18px">'+T('ثق بهذا الجهاز؟')+'</b><p style="margin:8px 0 0">'+T('افتح الأدمن من هذا الهاتف ببصمتك أو وجهك بدل تسجيل الدخول كل مرة. يُقفل التطبيق عند الخروج منه، وتنتهي الثقة بعد 30 يوماً.')+'</p>'+btns('نعم، ثق به'));
   const cx=d.querySelector('.cx');cx.textContent=T('ليس الآن');cx.onclick=()=>{try{localStorage.setItem('tk-trust-no','1')}catch(x){}d.remove()};
   d.querySelector('form').onsubmit=e=>{e.preventDefault();d.remove();M.postMessage(JSON.stringify({t:'trust'}))}};
  window.TK_TRUST=()=>{if(APK.trusted)M.postMessage(JSON.stringify({t:'untrust'}));else ask()};
  const b2=document.querySelector('button[onclick="TK_2FA()"]');if(b2){btn=document.createElement('button');btn.type='button';btn.className='logout';btn.onclick=()=>TK_TRUST();btn.textContent=lbl();b2.after(btn)}
  /* offered once after a full login; «not now» is remembered, and it can still be turned on from the menu */
  (window.TK_AUTH||new Promise(()=>{})).then(async()=>{if(APK.trusted)return;try{if(localStorage.getItem('tk-trust-no'))return}catch(x){}
   try{if(window.TK_AAL_OK&&!(await TK_AAL_OK()))return}catch(x){}setTimeout(ask,1500)})})();
 window.TK_2FA=async function(){const {data}=await sb.auth.mfa.listFactors();const all=(data&&data.all)||[],on=(data&&data.totp)||[];
  if(on.length){const d=box('<b style="font-size:18px">'+T('التحقق بخطوتين مفعّل')+' ✅</b><p style="color:#475569;margin:8px 0 0">'+T('من الآن، كل دخول إلى الأدمن يطلب كلمة المرور والرمز من التطبيق.')+'</p>'+btns('إيقاف التحقق بخطوتين'));
   d.querySelector('.cx').onclick=()=>d.remove();d.querySelector('form').onsubmit=async e=>{e.preventDefault();const {error}=await sb.auth.mfa.unenroll({factorId:on[0].id});
    if(error){d.querySelector('.er').textContent=T('تعذّر ذلك: ')+error.message;return}await sb.auth.refreshSession().catch(()=>{});d.remove();try{toast(T('تم إيقاف التحقق بخطوتين'))}catch(e){}};return}
  for(const f of all)if(f.factor_type==='totp'&&f.status!=='verified')await sb.auth.mfa.unenroll({factorId:f.id}).catch(()=>{});
  const {data:en,error}=await sb.auth.mfa.enroll({factorType:'totp',friendlyName:'Trekker admin '+Date.now().toString(36)});
  if(error){const d=box('<b>'+T('التحقق بخطوتين')+'</b><p>'+T('تعذّر ذلك: ')+String(error.message).replace(/</g,'&lt;')+'</p>'+btns());d.querySelector('.cx').onclick=()=>d.remove();return}
  const d=box('<b style="font-size:18px">'+T('التحقق بخطوتين')+'</b><p style="margin:8px 0 0">'+T('1. نزّل تطبيق Google Authenticator أو Microsoft Authenticator على هاتفك.')+'</p><p style="margin:4px 0 0">'+T('2. افتحه واضغط + وصوّر هذا الرمز.')+'</p>'+
   '<div style="display:grid;place-items:center;margin:10px 0"><img alt="QR" style="width:190px;height:190px;background:#fff" src="'+en.totp.qr_code+'"></div>'+
   '<p style="margin:0;font-size:13px;color:#475569">'+T('أو اكتب هذا المفتاح يدوياً:')+'</p><div dir="ltr" style="font:600 14px ui-monospace,monospace;word-break:break-all;background:#f1f5f9;border-radius:8px;padding:8px 10px;user-select:all">'+en.totp.secret+'</div>'+
   '<p style="margin:10px 0 4px">'+T('3. اكتب الرمز الذي يظهر لك (6 أرقام).')+'</p><input id="mfc" inputmode="numeric" maxlength="6" autocomplete="one-time-code" dir="ltr" placeholder="000000" style="width:100%;padding:11px 12px;border:1px solid #cbd5e1;border-radius:10px;font:20px ui-monospace,monospace;letter-spacing:6px;text-align:center">'+btns('تفعيل'));
  d.querySelector('.cx').onclick=()=>{sb.auth.mfa.unenroll({factorId:en.id}).catch(()=>{});d.remove()};
  d.querySelector('form').onsubmit=async e=>{e.preventDefault();const code=d.querySelector('#mfc').value.replace(/\D/g,'');
   const {error}=await sb.auth.mfa.challengeAndVerify({factorId:en.id,code});if(error){d.querySelector('.er').textContent=T('الرمز خاطئ، حاول مرة ثانية');return}
   d.remove();try{toast(T('تم تفعيل التحقق بخطوتين'))}catch(e){}}};
})();
</script>
"""
NET = ('<script>/* 2026-12-08: counts requests in flight, so the splash can wait for a quiet network */(function(){const f=window.fetch;if(!f)return;const N=window.TK_NET={n:0};'
       'window.fetch=function(){N.n++;let p;try{p=f.apply(this,arguments)}catch(e){N.n--;throw e}let d=0;const end=()=>{if(!d){d=1;N.n--}};setTimeout(end,20000);return p.then(r=>{end();return r},e=>{end();throw e})}})();</script>\n')
SB = (NET + '<script src="../vendor/supabase-2.45.4.js"></script>\n' + CFG +
      '<script>\n' + open(T('tools', 'sb-admin.js'), encoding='utf8').read() + '\n</script>\n')
admin = ('<!doctype html>\n<html lang="ar" dir="rtl">\n<head>\n<meta charset="utf-8">\n'
         + LZ + '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
         '<meta name="robots" content="noindex,nofollow">\n'
         '<link rel="icon" type="image/png" sizes="32x32" href="../icons/favicon-32.png">\n'
         '<style>html,body{margin:0;padding:0}*,*::before,*::after{box-sizing:border-box}</style>\n'
         + SB + '</head>\n<body>\n' + LOADER + admin + NOTES + ZOOM + GLASS + PUB + ROWS + CHPW + '</body>\n</html>\n')
# admin under /staging/ reads the real World inbox files of the live site (no change on the live admin)
INB = "const inboxBase=()=>location.pathname.replace(/\\/(index\\.html)?$/,'')+'/inbox/';"
assert admin.count(INB) == 1, 'inboxBase changed'
admin = admin.replace(INB, "const inboxBase=()=>location.pathname.replace(/\\/(index\\.html)?$/,'').replace('/staging/admin','/admin')+'/inbox/';")
# 2026-12-12 security (Ahmed: security first): the admin page is public before login, so the old built-in review rows
# must not name the social accounts a place came from (the real review list loads from the server after login)
_m = re.search(r'\n review:\[\{.*', admin)
if _m:
    admin = admin[:_m.start()] + re.sub(r'"src": "[^"]*"', '"src": ""', _m.group(0)) + admin[_m.end():]
admin = admin.replace('</body>\n</html>\n', stage_bar('نسخة تجريبية · للمشاهدة فقط، لا يُحفظ شيء') + '</body>\n</html>\n')
if not LIVE:
    # static files the pages need, copied next to them
    for f in ('sw.js', 'manifest.webmanifest'):
        shutil.copy(T(f), O(f))
    for d in ('icons', 'vendor'):
        shutil.rmtree(O(d), ignore_errors=True); shutil.copytree(T(d), O(d))
os.makedirs(O('admin'), exist_ok=True)
open(O('admin', 'index.html'), 'w', encoding='utf8').write(admin)
print('LIVE site' if LIVE else 'STAGING (test link only)', '| index.html', os.path.getsize(O('index.html')), 'admin/index.html', os.path.getsize(O('admin', 'index.html')))
