#!/usr/bin/env python3
"""Admin speed fixes, applied by tools/build.py and runnable on a built page:
   python3 tools/admin_speed.py staging/admin/index.html [admin/index.html ...]
Each fix is a plain text replacement; a fix already applied (or code that moved on) is skipped, so running it twice changes nothing."""
import base64, re, sys
# 2026-12-10 (Ahmed «صفحة الادمن حنطور»): the app preview inside the admin is an older copy of the app that never got the
# 2026-12-08 speed fixes (PR #64). With 14k places its message handler searched the whole list once per place
# (addq, applyPromo, every pin edit through pl()), ~10 s of frozen page on a laptop and far more on a phone, on every admin open
# and after every sync reload. Same fixes here; tools/smoke.js times the admin start-up so this can't come back silently.
EMB_SPEED = [
    ("const pl=id=>P.find(p=>p.id===id);",
     # id -> index map, rebuilt only when P changes length or the entry moved; every hit is checked against P itself
     "let _plA=null,_plN=-1,_plM=new Map();const _plB=()=>{_plA=P;_plN=P.length;_plM=new Map();for(let i=P.length-1;i>=0;i--)if(P[i])_plM.set(P[i].id,i)};"
     "const pl=id=>{if(_plA!==P||_plN!==P.length)_plB();let i=_plM.get(id);if(i!==undefined&&P[i]&&P[i].id===id)return P[i];_plB();i=_plM.get(id);return i===undefined?undefined:P[i]};"),
    ("P.forEach(p=>{if(!ALLP.some(x=>x.id===p.id))ALLP.unshift(p)});",
     "{const h=new Set(ALLP.map(x=>x.id)),add=[];P.forEach(p=>{if(!h.has(p.id)){h.add(p.id);add.push(p)}});add.reverse();for(let i=0;i<add.length;i+=5000)ALLP.unshift(...add.slice(Math.max(0,add.length-i-5000),add.length-i))}"),
    ("P.length=0;P.push(...top,...vis.filter(p=>!top.includes(p)))}",
     "P.length=0;{const tp=new Set(top);P.push(...top,...vis.filter(p=>!tp.has(p)))}}"),
    ("if(m.t==='addq'){m.ps.forEach(p=>{if(!pl(p.id)&&!(typeof ALLP!=='undefined'&&ALLP.some(x=>x.id===p.id)))P.push(p)});applyPromo();_rr()}",
     "if(m.t==='addq'){const _h=new Set(P.map(x=>x.id));if(typeof ALLP!=='undefined')ALLP.forEach(x=>_h.add(x.id));m.ps.forEach(p=>{if(!_h.has(p.id)){_h.add(p.id);P.push(p)}});applyPromo();_rr()}"),
    ("if(m.t==='uphs'){(m.items||[]).forEach(x=>{[P,typeof ALLP!=='undefined'?ALLP:[]].forEach(L=>L.forEach(p=>{if(p.id!==x.pid)return;",
     "if(m.t==='uphs'){const _by=new Map();[P,typeof ALLP!=='undefined'?ALLP:[]].forEach(L=>L.forEach(p=>{if(!_by.has(p.id))_by.set(p.id,[]);_by.get(p.id).push(p)}));(m.items||[]).forEach(x=>{[_by.get(x.pid)||[]].forEach(L=>L.forEach(p=>{if(p.id!==x.pid)return;"),
]
def speed_embedded(h):
    for a, b in EMB_SPEED:
        if a in h: h = h.replace(a, b)
    return h
def patch(admin):
    m = re.search(r'const APP_B64="([A-Za-z0-9+/=]+)"', admin)
    if m:
        inner = base64.b64decode(m.group(1)).decode('utf8')
        new = speed_embedded(inner)
        if new != inner:
            admin = admin[:m.start(1)] + base64.b64encode(new.encode('utf8')).decode('ascii') + admin[m.end(1):]
    # 2026-12-10: the hourly World files are read on admin open. impK (name key) ran ~30k times per file for the duplicate check and
    # impCC tried all 676 region codes in two languages for every row whose country name was not in the alias list. Both are pure: remember results.
    _IMPK = "const impK=s=>String(s||'')"
    if _IMPK in admin and "_impKM" not in admin:
        admin = admin.replace(_IMPK, "const _impKM=new Map(),impK=s=>{const x=String(s||'');let r=_impKM.get(x);if(r===undefined){r=_impK0(x);if(_impKM.size>300000)_impKM.clear();_impKM.set(x,r)}return r},_impK0=s=>String(s||'')", 1)
    _IMPCC = "function impCC(names){"
    if _IMPCC in admin and "_iccM" not in admin:
        admin = admin.replace(_IMPCC, "const _iccM=new Map();function impCC(names){const ck=JSON.stringify(names);if(_iccM.has(ck))return _iccM.get(ck);const r=_impCC0(names);_iccM.set(ck,r);return r}function _impCC0(names){", 1)
    # 2026-12-10: isFresh() saved the whole «جديد» list (JSON + localStorage + sync timer) once per newly seen place. A device that had
    # not seen thousands of new places yet (other device approved them, fresh device) froze for 30 s+ and the page crashed. One save per burst now.
    _FR = "FRESHT[p.id]=Date.now();frSave()}return Date.now()-FRESHT[p.id]<14*864e5}"
    if _FR in admin:
        admin = admin.replace(_FR, "FRESHT[p.id]=Date.now();clearTimeout(window._frT);window._frT=setTimeout(frSave,0)}return Date.now()-FRESHT[p.id]<14*864e5}", 1)
    return admin
if __name__ == '__main__':
    for f in sys.argv[1:]:
        h = open(f, encoding='utf8').read(); n = patch(h)
        if n != h: open(f, 'w', encoding='utf8').write(n)
        print(f, 'patched' if n != h else 'already up to date')
