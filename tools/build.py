#!/usr/bin/env python3
"""Builds the public site from the two prototype files.

  python3 tools/build.py APP_HTML ADMIN_HTML

writes index.html (the app) and admin/index.html (the admin, behind a Supabase login).
Supabase project URL + publishable key come from tools/sb-config.json (both are public by design).
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = lambda *p: os.path.join(ROOT, *p)
app_src, admin_src = sys.argv[1], sys.argv[2]
cfg = json.load(open(T('tools', 'sb-config.json')))
CFG = '<script>window.TK_SB=' + json.dumps({'url': cfg['url'], 'key': cfg['key']}) + ';</script>\n'

app = open(app_src, encoding='utf8').read()
admin = open(admin_src, encoding='utf8').read()
bridge = open(T('tools', 'bridge.js'), encoding='utf8').read().replace('S.introDone=true;\n', '', 1)

# ---------- app ----------
APP_LOADER = r"""
<script>
/* Published content from the admin (Supabase table docs, row pub/app), applied with the same messages the admin uses. */
(function(){if(typeof REAL==='undefined'||!REAL)return;const C=window.TK_SB||{};if(!C.url||!C.key)return;
 let last=0;const apply=ms=>(ms||[]).forEach(m=>{try{window.postMessage(Object.assign({},m,{src:'trekker-admin'}),'*')}catch(e){}});
 try{const c=JSON.parse(localStorage.getItem('tk-pub')||'null');if(c&&c.msgs){last=c.ts||0;apply(c.msgs)}}catch(e){}
 async function load(){try{const r=await fetch(C.url+'/rest/v1/docs?select=data&path=eq.pub%2Fapp',{headers:{apikey:C.key,Authorization:'Bearer '+C.key}});if(!r.ok)return;
  const j=await r.json();const d=j&&j[0]&&j[0].data;if(!d||d.ts===last)return;last=d.ts;try{localStorage.setItem('tk-pub',JSON.stringify(d))}catch(e){}apply(d.msgs)}catch(e){}}
 load();document.addEventListener('visibilitychange',()=>{if(!document.hidden)load()});setInterval(()=>{if(!document.hidden)load()},120000);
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
open(T('index.html'), 'w', encoding='utf8').write(head + app + tail)

# ---------- admin ----------
GATE_OLD = 'if(!gateOk())gateShow();'
assert admin.count(GATE_OLD) == 1
GATE_NEW = r"""(function(){const sb=window.TK_SBC;if(!sb){if(!gateOk())gateShow();return}
 I18N.word&&I18N.word('البريد أو كلمة المرور غلط','Wrong email or password');
 gateDraw=function(){const c=document.getElementById('gcard');c.innerHTML=gateHead('لوحة الإدارة · دخول المدير')+`
  <form id="gf1" autocomplete="on" novalidate>
   <label for="gem">البريد الإلكتروني</label><input type="email" id="gem" class="lat" dir="ltr" autocomplete="username" value="${GATE.email}">
   <label for="gpw">كلمة المرور</label><div class="gpw"><input type="password" id="gpw" dir="ltr" autocomplete="current-password" placeholder="••••••••"><button type="button" id="gsh">إظهار</button></div>
   <div class="gerr" id="ger"></div>
   <button class="gbtn" type="submit">دخول</button>
  </form>
  <p class="gnote">هذه الصفحة خاصة بإدارة Trekker فقط.</p>`;
  const pw=c.querySelector('#gpw');c.querySelector('#gsh').onclick=e=>{const sh=pw.type==='password';pw.type=sh?'text':'password';e.target.textContent=gT(sh?'إخفاء':'إظهار')};
  c.querySelector('#gf1').onsubmit=async e=>{e.preventDefault();const em=c.querySelector('#gem').value.trim(),er=c.querySelector('#ger'),b=c.querySelector('.gbtn');GATE.email=em;b.disabled=true;
   const {error}=await sb.auth.signInWithPassword({email:em,password:pw.value});b.disabled=false;
   if(error){er.textContent=gT('البريد أو كلمة المرور غلط');return}
   document.getElementById('gate').hidden=true;toast(gT('أهلاً أحمد، تم تسجيل الدخول'))};
  setTimeout(()=>c.querySelector(GATE.email?'#gpw':'#gem').focus(),50)};
 gateOut=function(){sb.auth.signOut().then(()=>location.reload())};
 sb.auth.getSession().then(({data})=>{if(!data||!data.session)gateShow()});
})();"""
admin = admin.replace(GATE_OLD, GATE_NEW)

PUB = r"""
<script>
/* Publishes the app's content (the same messages the admin sends to its app preview) to docs/pub/app. */
(function(){if(!window.TK_SBC||typeof toAppSend!=='function')return;let t=null;const orig=toAppSend;
 window.toAppSend=function(m){orig(m);clearTimeout(t);t=setTimeout(pub,2500)};
 async function pub(){if(typeof DB==='undefined'||!DB)return;const out=[];const keep=window.toAppSend;window.toAppSend=m=>out.push(JSON.parse(JSON.stringify(m)));
  try{sendPromo()}catch(e){console.warn('pub build',e)}window.toAppSend=keep;
  try{await DB.doc('pub/app').set({msgs:out,ts:Date.now()})}catch(e){console.warn('pub',e)}}
 window.TK_PUB=pub;const w=setInterval(()=>{if(typeof DB!=='undefined'&&DB){clearInterval(w);setTimeout(pub,4000);offerImport()}},1000);
 /* first run on the new server: offer to bring in the data exported from the old admin */
 async function offerImport(){try{const a=await DB.doc('promo/state').get(),b=await DB.doc('st/rev').get();if(a.exists||b.exists)return}catch(e){return}
  const en=I18N.lang==='en',d=document.createElement('div');d.id='tkimp';
  d.style.cssText='position:fixed;z-index:9999;inset-inline:16px;bottom:16px;max-width:520px;margin-inline:auto;background:#0f172a;color:#fff;border-radius:16px;padding:16px 18px;box-shadow:0 10px 30px rgba(0,0,0,.3);font:14px/1.6 system-ui,sans-serif';
  d.innerHTML='<b style="display:block;font-size:15px;margin-bottom:4px">'+(en?'Bring in your data from the old admin':'انقل بياناتك من الأدمن القديم')+'</b>'+(en?'Pick the file trekker-admin-data.json.':'اختر ملف trekker-admin-data.json.')+
   '<div style="display:flex;gap:8px;margin-top:10px"><label style="background:#C9B48A;color:#0f172a;font-weight:700;border-radius:10px;padding:8px 14px;cursor:pointer">'+(en?'Choose file':'اختر الملف')+'<input type="file" accept=".json,application/json" hidden></label><button style="background:none;border:1px solid #475569;color:#cbd5e1;border-radius:10px;padding:8px 14px;cursor:pointer">'+(en?'Later':'بعدين')+'</button></div><div class="st" style="margin-top:8px;color:#fca5a5"></div>';
  document.body.appendChild(d);d.querySelector('button').onclick=()=>d.remove();
  d.querySelector('input').onchange=async e=>{const f=e.target.files[0];if(!f)return;const st=d.querySelector('.st');
   try{const j=JSON.parse(await f.text());const docs=j&&j.docs;if(!docs)throw new Error('bad file');const ks=Object.keys(docs);
    for(let i=0;i<ks.length;i++){st.style.color='#cbd5e1';st.textContent=(i+1)+' / '+ks.length;await DB.doc(ks[i]).set(docs[ks[i]])}
    st.style.color='#86efac';st.textContent=en?'Done. Reloading…':'تم. نعيد التحميل…';setTimeout(()=>location.reload(),1200)}
   catch(err){st.textContent=(en?'Could not import: ':'ما قدرنا نستورد: ')+(err&&err.message||err)}}}
})();
</script>
"""
SB = ('<script src="../vendor/supabase-2.45.4.js"></script>\n' + CFG +
      '<script>\n' + open(T('tools', 'sb-admin.js'), encoding='utf8').read() + '\n</script>\n')
admin = ('<!doctype html>\n<html lang="ar" dir="rtl">\n<head>\n<meta charset="utf-8">\n'
         '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
         '<meta name="robots" content="noindex,nofollow">\n'
         '<link rel="icon" type="image/png" sizes="32x32" href="../icons/favicon-32.png">\n'
         '<style>html,body{margin:0;padding:0}*,*::before,*::after{box-sizing:border-box}</style>\n'
         + SB + '</head>\n<body>\n' + admin + PUB + '</body>\n</html>\n')
os.makedirs(T('admin'), exist_ok=True)
open(T('admin', 'index.html'), 'w', encoding='utf8').write(admin)
print('index.html', os.path.getsize(T('index.html')), 'admin/index.html', os.path.getsize(T('admin', 'index.html')))
