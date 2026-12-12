
/* bridge: lets the Trekker admin panel drive this app (demo only) */
S.introDone=true;
const _rr=()=>{clearTimeout(window._rrT);window._rrT=setTimeout(()=>render(1),40)}; /* one redraw after a burst of admin messages (1000+ on app open) */
const _post=m=>{try{if(parent!==window)parent.postMessage(Object.assign({src:'trekker-app'},m),'*')}catch(e){}};
const _tkW=p=>{if(!p||!window.I18N||I18N.lang==='ar')return;const w=(a,e)=>{const x={};I18N.LANGS.forEach(l=>x[l]=e);I18N.word(a,x)};if(p.en)w(p.n,p.en);if(p.cityEn&&p.city)w(p.city,p.cityEn)};
const _tkI=p=>{if(p&&p.imgUrl){IMG[p.id]=p.imgUrl;p.img=p.id}};
addEventListener('message',e=>{const m=e.data;if(!m||m.src!=='trekker-admin')return;if(m.p){_tkW(m.p);_tkI(m.p)}(m.ps||[]).forEach(p=>{_tkW(p);_tkI(p)});
 if(m.t==='add'){if(!pl(m.p.id)&&!(typeof ALLP!=='undefined'&&ALLP.some(x=>x.id===m.p.id)))P.unshift(m.p);A.closePage();ov.querySelectorAll('.scrim').forEach(x=>x.remove());S.view=null;S.cur=S.home;S.q='';S.cat='all';S.scope=m.p.cc===S.home?'near':'world';S.tab='home';render();$('#scr').scrollTop=0;banner('Trekker',m.msg);clearTimeout(window._addT);window._addT=setTimeout(()=>A.open(m.p.id),900)}
 if(m.t==='addMany'){m.ps.forEach(p=>{if(p.imgData){IMG[p.id]=p.imgData;delete p.imgData}if(!pl(p.id)&&!(typeof ALLP!=='undefined'&&ALLP.some(x=>x.id===p.id)))P.unshift(p)});A.closePage();ov.querySelectorAll('.scrim').forEach(x=>x.remove());S.view=null;S.cur=S.home;S.q='';S.cat='all';S.scope=m.ps[0]&&m.ps[0].cc===S.home?'near':'world';S.tab='home';applyPromo();render();$('#scr').scrollTop=0;banner('Trekker',m.msg)}
 if(m.t==='ublk'){try{const x=(m.items||[]).find(i=>i.id&&i.id===S.uid);if(x&&x.k!=='ok'&&S.signed)tkUserOff(x.k)}catch(e){}return}
 if(m.t==='uphs'){(m.items||[]).forEach(x=>{if(x.un){const _i=(String(x.url).match(/photo-[0-9a-f]+-[0-9a-f]+/)||[])[0];if(_i){window.UNS_U=window.UNS_U||{};UNS_U[_i]=x.un}}[P,typeof ALLP!=='undefined'?ALLP:[]].forEach(L=>L.forEach(p=>{if(p.id!==x.pid)return;const _ph=!p.img||/^ph_/.test(String(p.img));if(!p.gal||!p.gal.length)p.gal=_ph?[]:[p.img||p.id];if(p.gal.includes(x.url))return;p.cr=p.cr||[];while(p.cr.length<p.gal.length)p.cr.push('');p.gal.push(x.url);p.cr.push(String(x.by&&x.by!=='مستخدم'?x.by:'مستخدم · Trekker').replace(/^©\s*/,''));if(_ph){IMG['c_'+p.id]=x.url;p.img='c_'+p.id}}))});_rr()}
 if(m.t==='addq'){/* one id set instead of a search per place (14k places took ~11 s, 2026-12-08) */const _h=new Set(P.map(x=>x.id));if(typeof ALLP!=='undefined')ALLP.forEach(x=>_h.add(x.id));m.ps.forEach(p=>{if(!_h.has(p.id)){_h.add(p.id);P.push(p)}});applyPromo();typeof tkAddC==='function'&&tkAddC();_rr()}
 if(m.t==='newst'){const on=new Set(m.on||[]),off=new Set(m.off||[]);[P,typeof ALLP!=='undefined'?ALLP:[]].forEach(L=>L.forEach(p=>{if((off.has(p.id)||m.all&&!on.has(p.id))&&p.r==='جديد'){p._r0=p.r;p._v0=p.v;p.r='0';if(p.v==='جديد على Trekker')p.v=''}else if(on.has(p.id)&&p._r0){p.r=p._r0;p.v=p._v0;delete p._r0}}));_rr()}
 if(m.t==='recat'){[P,typeof ALLP!=='undefined'?ALLP:[]].forEach(L=>L.forEach(p=>{if(m.ids.includes(p.id))p.cat=m.cat}));_rr()}
 if(m.t==='del'){const i=P.findIndex(p=>p.id===m.id);if(i>=0)P.splice(i,1);if(typeof ALLP!=='undefined'){const j=ALLP.findIndex(p=>p.id===m.id);if(j>=0)ALLP.splice(j,1)}if(S.page===m.id)A.closePage();S.trip=S.trip.filter(x=>x!==m.id);S.saved.delete(m.id);delete S.rated[m.id];_rr();m.q||toast('انحذف مكان من التطبيق','trash-2')}
 if(m.t==='delRate'){delete S.rated[m.id];_rr()}
 if(m.t==='banner'){banner(m.title||'Trekker',m.body)}
 if(m.t==='pay'){banner('Trekker','انقبل طلب «'+m.name+'»! باقي تدفع رسوم النشر');setTimeout(()=>{sheet(`<h2>انقبل مشروعك 🎉</h2><p>«${m.name}» جاهز للنشر. ادفع رسوم النشر مرة وحدة عن طريق Apple.</p><div class="fld" style="justify-content:space-between;margin:12px 0"><span>رسوم النشر</span><b style="font-family:var(--f-latin)">1.000 KWD</b></div><button class="btn ap full" id="payb"><svg viewBox="0 0 24 24" width="18" height="18" fill="#fff"><path d="M16.4 12.6c0-2.6 2.1-3.8 2.2-3.9-1.2-1.8-3.1-2-3.7-2-1.6-.2-3.1.9-3.9.9-.8 0-2-.9-3.4-.9-1.7 0-3.3 1-4.2 2.6-1.8 3.1-.5 7.7 1.3 10.2.8 1.2 1.8 2.6 3.1 2.5 1.2-.1 1.7-.8 3.2-.8s1.9.8 3.2.8c1.3 0 2.2-1.2 3-2.5.9-1.4 1.3-2.7 1.3-2.8 0 0-2.6-1-2.6-4.1zM13.9 4.9c.7-.8 1.1-1.9 1-3-1 0-2.2.7-2.9 1.5-.6.7-1.2 1.8-1 2.9 1.1.1 2.2-.6 2.9-1.4z"/></svg> Pay · ادفع 1 د.ك</button><p style="text-align:center;margin:10px 0 0;font-size:12px">تجربة، ما ينخصم شي · هالشاشة تطلع لصاحب المشروع</p>`);
   document.getElementById('payb').onclick=()=>{closeTop();toast('تم الدفع، مشروعك بينشر الحين','check');_post({t:'paid',id:m.id})}},1300)}
});
const _open=A.open.bind(A);A.open=function(id){_open(id);_post({t:'view',id})};
const _sr=A.sendRate.bind(A);A.sendRate=function(id){const s=S._s,tx=($('#cm')||{}).value||'';_sr(id);if(S.rated[id])_post({t:'rate',id,name:pl(id).n,s,txt:tx.trim(),user:S.user&&S.user.name})};
window.tkAll=()=>P.map(p=>{const o={};for(const k in p){if(/^(gal|logo|_)/.test(k)||(k.startsWith('img')&&k!=='img'&&k!=='imgUrl'))continue;const v=p[k];if(v==null||typeof v==='function')continue;o[k]=v}o.catN=(typeof CN!=='undefined'&&CN[p.cat])||p.cat;o.ccN=(C[p.cc]||{}).n||p.cc;o.photos=(p.gal||[]).length||(p.img&&!/^(ph|lg)_/.test(String(p.img))?1:0);o.hasLogo=p.logo?1:0;return o});
window.tkFull=id=>{const p=pl(id);if(!p)return null;const o=JSON.parse(JSON.stringify(p,(k,v)=>k==='_o'?undefined:v));if(p._o)Object.assign(o,JSON.parse(JSON.stringify(p._o)));if(!o.imgUrl&&IMG[o.img]&&/^https?:/.test(IMG[o.img]))o.imgUrl=IMG[o.img];return o};
window.tkRaw=id=>{const p=pl(id);if(!p)return null;return {n:p.n,en:p.en||'',q:p.q||'',ml:p.ml||'',city:p.city||'',cityEn:p.cityEn||'',mln:p.mln||'',mlnEn:p.mlnEn||'',cc:p.cc||'',chain:p.chain?1:0,multi:(p.multi||p.chain||(p.br&&p.br.length))?1:0}};
window.tkGet=id=>{const p=pl(id);if(!p)return null;return {n:p.n,desc:p.desc||'',gal:p.gal&&p.gal.length?p.gal.slice():(p.img&&!/^(ph|lg)_/.test(String(p.img))&&IMG[p.img]?[IMG[p.img]]:[]),hours:p.hours||null,ll:p.ll||null,ml:p.ml||'',logo:p.logo||'',br:p.br||[],chain:p.chain?1:0,cq:p.cq||'',en:p.en||''}};
const _ED=['الأحد','الإثنين','الثلاثاء','الأربعاء','الخميس','الجمعة','السبت'],_t12=v=>{const [h,m]=v.split(':').map(Number);return (h%12||12)+':'+String(m).padStart(2,'0')+' '+(h<12?'ص':'م')};
function _applyEdit(id,e){const p=pl(id);if(!p)return;if(!p._o)p._o={n:p.n,desc:p.desc,img:String(p.img||'').startsWith('lg_')?p._lgi:p.img,gal:p.gal,hours:p.hours,hrs:p.hrs,ll:p.ll,q:p.q,ml:p.ml,logo:p.logo,br:p.br,multi:p.multi,chain:p.chain,cq:p.cq};
 if(!e){Object.assign(p,p._o);if(typeof tkLogo==='function')tkLogo(p);return}
 if(e.pin){Object.assign(p,p._o);p.ml=e.ml||p._o.ml;if(e.n)p.n=e.n;if(e.ll){p.ll=e.ll}if(typeof tkLogo==='function')tkLogo(p);return} /* 2026-12-04: pin-only edit (📍 ثبّت المواقع) changes only the Maps link */
 p.n=e.n||p._o.n;p.desc=e.desc!=null?e.desc:p._o.desc;
 if(e.gal&&e.gal.length){IMG['e_'+id]=e.gal[0];p.img='e_'+id;p.gal=e.gal}else{p.gal=null;p.img=String(p._o.img).startsWith('ph_')?p._o.img:('ph_'+(p.cat in {food:1,cafe:1,sight:1,souq:1}?p.cat:'sight'))}
 p.hours=e.hours||null;p.hrs=e.hours?e.hours.map((h,i)=>_ED[i]+': '+(h.open?_t12(h.from)+' – '+_t12(h.to):'مغلق')).join('<br>'):'';
 if(e.ll){p.ll=e.ll;p.q=null}else{p.ll=p._o.ll;p.q=p._o.q}p.ml=e.ml||p._o.ml;
 p.logo=e.logo!=null?e.logo:p._o.logo;if(e.br){p.br=e.br.length?e.br:p._o.br;p.multi=e.br.length>1?1:p._o.multi;if(e.brm)p.brm=1}if(e.chain!=null){if(e.chain){p.chain=1;p.multi=1;p.cq=e.cq||p.cq}else{p.chain=p._o.chain;p.cq=p._o.cq;if(!e.br)p.multi=p._o.multi}}if(typeof tkLogo==='function')tkLogo(p)}
addEventListener('message',e=>{const m=e.data;if(!m||m.src!=='trekker-admin')return;
 if(m.t==='edit'){_applyEdit(m.id,m.e);_rr()}
 if(m.t==='edits'){Object.entries(m.e||{}).forEach(([id,x])=>_applyEdit(id,x));_rr()}});
const _gm=A.gmaps.bind(A);A.gmaps=function(id,uu){if(id)_post({t:'dir',id});return _gm(id,uu)};
const _sv=A.save.bind(A);A.save=function(id,inPage){const was=S.saved.has(id);const r=_sv(id,inPage);_post({t:was?'unsave':'save',id});return r};
const _at=A.addTrip.bind(A);A.addTrip=function(id){const was=S.trip.includes(id);const r=_at(id);if(!was&&S.trip.includes(id))_post({t:'trip',id});return r};
const _se=A.search.bind(A);let _seT;A.search=function(v){const r=_se(v);clearTimeout(_seT);const q=(v||'').trim();if(q.length>1)_seT=setTimeout(()=>_post({t:'search',q}),1200);return r};
</script>
<style>
.bzent{display:flex;align-items:center;gap:12px;width:100%;margin:18px 0 4px;padding:14px 16px;border-radius:18px;background:var(--ink);color:var(--on-ink);text-align:start}
.bzent .t{flex:1}.bzent b{display:block;font-size:15px}.bzent small{opacity:.75;font-size:12px}
.bztop{display:flex;justify-content:space-between;align-items:center;padding-top:14px}
.bztag{display:inline-flex;align-items:center;gap:6px;background:var(--ink);color:var(--on-ink);border-radius:999px;padding:6px 12px;font-weight:700;font-size:13px;font-family:var(--f-latin)}
.bzh{font-family:var(--f-head);font-size:28px;margin:22px 0 6px;line-height:1.3}
.bzsub{color:var(--mute);font-size:14px;margin:0 0 18px}
.bzcard{display:flex;align-items:center;gap:14px;border:1px solid var(--line);border-radius:20px;padding:12px;width:100%;text-align:start;margin-bottom:10px;background:var(--bg)}
.bzcard .im{width:64px;height:64px;border-radius:14px;background:#1e293b center/cover;flex:none}
.bzcard .t{flex:1;min-width:0}.bzcard b{display:block;font-size:16px}.bzcard small{color:var(--mute);font-size:13px;display:block;margin-top:2px}
.bzopt{display:flex;align-items:center;gap:14px;border:1px solid var(--line);border-radius:20px;padding:14px;width:100%;text-align:start;margin-bottom:10px}
.bzopt .ii{width:48px;height:48px;border-radius:14px;background:var(--card);display:grid;place-items:center;color:var(--fg);flex:none}
.bzopt .t{flex:1}.bzopt b{display:block;font-size:15px}.bzopt small{color:var(--mute);font-size:13px}
.bzopt .rd{width:22px;height:22px;border-radius:50%;border:2px solid var(--line);flex:none}
.bzopt.on{border-color:var(--acc);background:var(--acc-soft)}.bzopt.on .ii{background:var(--acc-soft);color:var(--acc)}.bzopt.on .rd{border:6px solid var(--acc)}
.bzst{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.bzst div{background:var(--card);border-radius:20px;padding:16px;display:flex;flex-direction:column;gap:6px}
.bzst div.w{grid-column:1/-1}
.bzst svg{color:var(--acc)}.bzst b{font-family:var(--f-latin);font-size:26px;font-weight:800}.bzst span{color:var(--mute);font-size:13px}
.bzup{align-self:flex-start;background:#dcfce7;color:#15803d;border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700;font-family:var(--f-latin)}
.bzlock{position:relative;border:1px solid var(--line);border-radius:20px;height:130px;margin-top:10px;overflow:hidden;display:flex;align-items:flex-end;gap:8px;padding:14px}
.bzlock i{flex:1;background:var(--acc);opacity:.35;border-radius:6px;filter:blur(3px)}
.bzlock .ov{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;font-weight:700;font-size:14px;background:color-mix(in srgb,var(--bg) 35%,transparent)}
.bzlock .ov a{color:var(--acc)}
.bzimg{height:170px;border-radius:22px;background:#1e293b center/cover;position:relative;margin-top:14px}
.bzimg .ft{position:absolute;top:12px;inset-inline-end:12px;background:#F5A524;color:#111;border-radius:999px;padding:3px 10px;font-weight:700;font-size:12px}
.bzplan .pr{font-family:var(--f-latin);font-weight:800;font-size:22px}.bzplan .pr small{font-family:var(--f-body);font-weight:500;color:var(--mute);font-size:13px}
.bzmsg{max-width:82%;padding:10px 14px;border-radius:18px;background:var(--card);font-size:14px;margin-bottom:8px;align-self:flex-start}
.bzmsg.me{align-self:flex-end;background:var(--acc);color:var(--on-acc)}
.bzmsg small{display:block;opacity:.6;font-size:11px;margin-top:2px}
.bzsteps{display:flex;flex-direction:column;gap:12px;margin:6px 0 18px}
.bzsteps div{display:flex;gap:12px;align-items:center;font-size:14px}
.bzsteps i{width:28px;height:28px;border-radius:50%;display:grid;place-items:center;background:var(--card);color:var(--mute);font-style:normal;font-weight:700;flex:none}
.bzsteps .ok i{background:var(--acc);color:var(--on-acc)}.bzsteps .cur i{border:2px solid var(--acc);color:var(--acc);background:var(--acc-soft)}
.bzfeat{display:flex;gap:10px;align-items:center;background:rgba(245,165,36,.14);border-radius:16px;padding:12px 14px;font-size:14px;margin-top:10px}
</style>
<script>
/* ---- Trekker للأعمال: business-owner screens inside the same app (demo) ---- */
const BZ={pid:null,st:null,method:'phone',stats:null,feat:null,plan:'m',msgs:[],q:''};
const PLANS={w:['أسبوع','ظهور بأول الرئيسية',5],m:['شهر','الأكثر طلباً',15],q:['3 شهور','وفّر 50%',30]};
function bzPage(html){document.getElementById('bz')?.remove();const d=document.createElement('div');d.innerHTML=`<div class="page" id="bz" style="animation:none"><div class="pad" style="padding-bottom:140px">${html}</div></div>`;$('#app').insertBefore(d.firstChild,ov)}
function bzClose(){document.getElementById('bz')?.remove()}
const bzHead=(back)=>`<div class="bztop"><span class="bztag">${ic('shopping-bag',15)} Trekker للأعمال</span><button class="rbtn" style="width:38px;height:38px" onclick="${back||'bzClose()'}" aria-label="رجوع">${ic('arrow-right',20)}</button></div>`;
const bzImg=p=>IMG[p.img||p.id];
function BZgo(){if(!BZ.pid)return bzSearch();if(BZ.st==='pending')return bzPending();return bzDash()}
function bzSearch(){const l=P.filter(p=>!BZ.q||(p.n+p.city).includes(BZ.q));
 bzPage(`${bzHead()}<h1 class="bzh">دوّر على مكانك</h1><p class="bzsub">مكانك يمكن موجود بالتطبيق من قبل. اختاره ووثّق ملكيتك.</p>
 <label class="fld">${ic('search',20)}<input id="bzq" placeholder="اسم المكان" value="${BZ.q}" oninput="BZ.q=this.value.trim();bzSearch();const q=document.getElementById('bzq');q.focus();q.setSelectionRange(q.value.length,q.value.length)"></label>
 ${l.map(p=>`<button class="bzcard" onclick="bzClaim('${p.id}')"><span class="im" style="background-image:url(${bzImg(p)})"></span><span class="t"><b>${p.n}</b><small>${CN[p.cat]} · ${p.city}</small></span>${ic('chevron-left',18,'style="color:var(--mute2)"')}</button>`).join('')||'<div class="empty">ما لقينا مكان بهالاسم.</div>'}`)}
function bzClaim(id){const p=pl(id);BZ.cand=id;
 const o=(k,ii,t,s)=>`<button class="bzopt ${BZ.method===k?'on':''}" onclick="BZ.method='${k}';bzClaim('${id}')"><span class="ii">${ic(ii,22)}</span><span class="t"><b>${t}</b><small>${s}</small></span><span class="rd"></span></button>`;
 bzPage(`${bzHead('bzSearch()')}<h1 class="bzh">هذا مكانك؟</h1><p class="bzsub">وثّق ملكيتك وتحكّم بصفحتك وعروضك.</p>
 <div class="bzcard"><span class="im" style="background-image:url(${bzImg(p)})"></span><span class="t"><b>${p.n}</b><small>${CN[p.cat]} · ${p.city}</small><small>${ic('navigation',12)} ${p.k} تقييم بالتطبيق</small></span></div>
 <div style="font-weight:700;margin:18px 0 10px">كيف تبي توثّق؟</div>
 ${o('phone','phone','اتصال على رقم المحل','نتصل ونعطيك كود')}${o('ig','instagram','كود على انستقرام المحل','نرسل رسالة للحساب')}${o('lic','calendar','الرخصة التجارية','ارفع صورة الرخصة')}
 <div class="cta"><button class="btn pri" onclick="bzSend()">كمّل التوثيق</button></div>`)}
const MNAME={phone:'اتصال على رقم المحل',ig:'كود على انستقرام المحل',lic:'الرخصة التجارية'};
function bzSend(){BZ.pid=BZ.cand;BZ.st='pending';const p=pl(BZ.pid);BZ.msgs=[['me','طلبت توثيق «'+p.n+'» عن طريق: '+MNAME[BZ.method],'الحين']];
 _post({t:'claim',id:p.id,name:p.n,img:p.img||p.id,method:MNAME[BZ.method]});toast('طلبك وصل لفريق Trekker','send');bzPending()}
function bzPending(){const p=pl(BZ.pid);
 bzPage(`${bzHead()}<h1 class="bzh">طلبك قيد المراجعة</h1><p class="bzsub">«${p.n}» · فريق Trekker يراجع طلبك وبيوصلك إشعار.</p>
 <div class="bzsteps"><div class="ok"><i>✓</i>اخترت مكانك</div><div class="ok"><i>✓</i>أرسلت طلب التوثيق (${MNAME[BZ.method]})</div><div class="cur"><i>3</i>فريق Trekker يوثّق الطلب</div><div><i>4</i>تشوف إحصائيات مكانك وتقدر تخليه مميز</div></div>
 <button class="btn ghost" style="width:100%;background:var(--card)" onclick="bzChat()">${ic('message-circle',18)} راسل فريق Trekker</button>`)}
function bzDash(){const p=pl(BZ.pid);if(!p){BZ.pid=null;return bzSearch()}const s=BZ.stats||{v:0,sv:0,dir:0};const k=n=>n>=1000?(n/1000).toFixed(1)+'K':n.toLocaleString('en-US');
 bzPage(`<div class="bztop"><button class="rbtn" style="width:38px;height:38px" onclick="bzClose()" aria-label="رجوع">${ic('arrow-right',20)}</button><span class="bztag">${ic('shopping-bag',15)} Trekker للأعمال</span></div>
 <h1 class="bzh">هلا، ${p.n} 👋</h1><p class="bzsub">آخر 30 يوم · <span style="color:var(--acc);font-weight:700">موثّق ✓</span></p>
 <div class="bzst"><div>${ic('globe',22)}<b>${k(s.v)}</b><span>مشاهدة</span></div><div>${ic('navigation',22)}<b>${k(s.dir)}</b><span>فتحوا الاتجاهات</span></div>
  <div class="w">${ic('heart',22)}<div style="display:flex;justify-content:space-between;align-items:center;background:none;padding:0;flex-direction:row"><b>${k(s.sv)}</b><span class="bzup">18% ▲</span></div><span>حفظوا مكانك</span></div></div>
 <div class="bzlock">${[60,25,45,80,55,35,70].map(h=>`<i style="height:${h}%"></i>`).join('')}<div class="ov">🔒 أوقات الذروة ومصادر الزوار<a>اشترك عشان تشوفها</a></div></div>
 ${BZ.feat?`<div class="bzfeat">${ic('sparkles',20)}<span>مكانك <b>مميز</b> (${PLANS[BZ.feat][0]}) ويطلع أول بالرئيسية.</span></div>`:''}
 <button class="btn ghost" style="width:100%;margin-top:12px;background:var(--card)" onclick="bzChat()">${ic('message-circle',18)} راسل فريق Trekker</button>
 <div class="cta"><button class="btn pri" style="background:var(--ink);color:var(--on-ink)" onclick="bzFeat()">${ic('sparkles',20)} ${BZ.feat?'مدّد الإعلان المميز':'خل مكانك مميز'}</button></div>`)}
function bzFeat(){const p=pl(BZ.pid);
 bzPage(`${bzHead('bzDash()')}<div class="bzimg" style="background-image:url(${bzImg(p)})"><span class="ft">✦ مميز</span></div>
 <h1 class="bzh">خل الناس تشوفك أول</h1><p class="bzsub">مكانك يطلع فوق بالرئيسية والخريطة، مع علامة "مميز".</p>
 ${Object.entries(PLANS).map(([k,v])=>`<button class="bzopt bzplan ${BZ.plan===k?'on':''}" onclick="BZ.plan='${k}';bzFeat()"><span class="rd"></span><span class="t"><b>${v[0]}</b><small style="${k==='m'?'color:var(--acc)':''}">${v[1]}</small></span><span class="pr">${v[2]} <small>د.ك</small></span></button>`).join('')}
 <div class="cta"><button class="btn pri" onclick="bzPay()">اشترك الحين</button></div>`)}
function bzPay(){const v=PLANS[BZ.plan];
 sheet(`<h2>Apple Pay</h2><div class="fld" style="justify-content:space-between;margin:14px 0"><span>إعلان مميز · ${v[0]}</span><b style="font-family:var(--f-latin)">${v[2]}.000 KWD</b></div><button class="btn ap full" id="bzpb">تأكيد الدفع</button><p style="text-align:center;margin:10px 0 0;font-size:12px">تجربة، ما ينخصم شي</p>`);
 document.getElementById('bzpb').onclick=()=>{closeTop();BZ.feat=BZ.plan;const i=P.findIndex(x=>x.id===BZ.pid);if(i>0){const [x]=P.splice(i,1);P.unshift(x)}const p=pl(BZ.pid);p.v='مكان مميز ✦ · '+(p.v||'');
  _post({t:'featured',id:p.id,name:p.n,plan:v[0],price:v[2]});render(1);toast('مكانك صار مميز ✦','sparkles');bzDash()}}
function bzChat(){const p=pl(BZ.pid);
 bzPage(`${bzHead(BZ.st==='pending'?'bzPending()':'bzDash()')}<h1 class="bzh" style="font-size:22px">فريق Trekker</h1><p class="bzsub">${p.n}</p>
 <div style="display:flex;flex-direction:column">${BZ.msgs.map(m=>`<div class="bzmsg ${m[0]==='me'?'me':''}">${m[1]}<small>${m[2]}</small></div>`).join('')}</div>
 <div class="cta"><label class="fld" style="flex:1;margin:0"><input id="bzm" placeholder="اكتب رسالتك…" style="flex:1;background:none;border:0;outline:0"></label><button class="btn pri" style="flex:none;width:54px;padding:0" onclick="bzSendMsg()" aria-label="أرسل">${ic('send',20)}</button></div>`);
 const b=document.getElementById('bz');b.scrollTop=b.scrollHeight}
function bzSendMsg(){const i=document.getElementById('bzm');const v=(i.value||'').trim();if(!v)return;BZ.msgs.push(['me',v,'الحين']);_post({t:'bizmsg',id:BZ.pid,txt:v});bzChat()}
addEventListener('message',e=>{const m=e.data;if(!m||m.src!=='trekker-admin')return;
 if(m.t==='verified'&&m.id===BZ.pid){BZ.st='ok';BZ.stats=m.stats;BZ.msgs.push(['them','تم توثيق مكانك ✓ تقدر تشوف إحصائياتك الحين.','الحين']);banner('Trekker للأعمال','تم توثيق «'+pl(m.id).n+'» ✓');if(document.getElementById('bz'))setTimeout(bzDash,600)}
 if(m.t==='bizreply'&&m.id===BZ.pid){BZ.msgs.push(['them',m.txt,'الحين']);banner('Trekker للأعمال','رد من فريق Trekker: '+m.txt.slice(0,50));if(document.getElementById('bzm'))bzChat()}
});

/* Usage numbers (2026-12-01): counts place opens and «ذهاب للموقع» / share presses into Supabase table "events"
   (no personal data: place id, what happened, app language, a random id per device). Only the real app sends
   them: not the claude.ai prototype, not /staging/, not local tests. The admin reads totals for business reports. */
(function(){
  const sb = window.TK_SB; if (!sb || !REAL || window.TK_STAGING || /^(127\.|localhost)/.test(location.hostname)) return;
  let dev = ''; try { dev = localStorage.getItem('tk-dev') || ''; if (!dev) { dev = Math.random().toString(36).slice(2, 12) + Date.now().toString(36); localStorage.setItem('tk-dev', dev) } } catch (e) {}
  const q = [], seen = {};
  function ev(type, pid) {
    if (!pid) return; pid = String(pid).slice(0, 80);
    if (type === 'open') { const k = pid, t = Date.now(); if (seen[k] && t - seen[k] < 10 * 60 * 1000) return; seen[k] = t }
    let lang = ''; try { lang = String(I18N.lang || '').slice(0, 5) } catch (e) {}
    q.push({ev: type, pid, dev: dev.slice(0, 40), lang});
    if (q.length >= 20) flush();
  }
  function flush() {
    if (!q.length) return; const body = JSON.stringify(q.splice(0));
    try { fetch(sb.url + '/rest/v1/events', {method: 'POST', keepalive: true, headers: {apikey: sb.key, 'Content-Type': 'application/json', Prefer: 'return=minimal'}, body}).catch(() => {}) } catch (e) {}
  }
  setInterval(flush, 15000);
  addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flush() });
  addEventListener('pagehide', flush);
  try { const op = window.place; if (typeof op === 'function') window.place = function(id) { try { ev('open', id) } catch (e) {} return op.apply(this, arguments) } } catch (e) {}
  try { const g = A.gmaps; if (typeof g === 'function') A.gmaps = function(id) { try { ev('go', id) } catch (e) {} return g.apply(this, arguments) } } catch (e) {}
  try { const s = A.share; if (typeof s === 'function') A.share = function(id) { try { ev('share', id) } catch (e) {} return s.apply(this, arguments) } } catch (e) {}
  window.TK_EV = ev;
})();
