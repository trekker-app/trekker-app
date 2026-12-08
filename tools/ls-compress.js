/* 2026-12-03: browser storage (about 5 MB per site, shared by the app and the admin) filled up on Ahmed's phone:
   the admin showed 0 pending and could not save. The big keys are now stored compressed (lz-string, about 4-6x smaller).
   Reads and writes stay plain JSON for every other piece of code.
   2026-12-08: tk-pins (14,000 pin results) and tk-locs added: they are large, and a full phone storage would silently drop Location review approvals. */
(function(){if(!window.LZString||!window.Storage||location.pathname.indexOf('/staging/')>=0)return; /* the staging copy must never rewrite the live pages' storage */const Z={'tk-pub':1,'tk-uph':1,'tk-pl':1,'tk-rowsh':1,'tk-rev':1,'tk-imp':1,'tk-man':1,'tk-edits':1,'tk-wsn':1,'trekker':1,'tk-pins':1,'tk-locs':1},M='\u0001lz:',P=Storage.prototype,g=P.getItem,s=P.setItem,memo={};
 P.getItem=function(k){const v=g.call(this,k);if(this!==window.localStorage||!Z[k]||v==null||v.slice(0,4)!==M)return v;const m=memo[k];if(m&&m[0]===v)return m[1];let d=null;try{d=LZString.decompressFromUTF16(v.slice(4))}catch(e){}memo[k]=[v,d];return d};
 const put=(k,c,v)=>{memo[k]=[c,v];try{s.call(localStorage,k,c)}catch(e){try{localStorage.removeItem(k);s.call(localStorage,k,c)}catch(e2){console.warn('lz put',k,e2)}}};
 /* 2026-12-04 (Ahmed: the admin froze between two approvals): compressing the 5 MB approved list took several seconds on the phone and blocked every tap.
    Big values are now compressed in a background worker; until it answers, reads return the new value from memory, and a page close finishes the job. */
 const pend={};let W=null,seq=0;
 try{if(window.Worker&&window.__LZSRC){W=new Worker(URL.createObjectURL(new Blob([window.__LZSRC+';onmessage=function(e){postMessage({k:e.data.k,n:e.data.n,c:LZString.compressToUTF16(e.data.v)})}'],{type:'text/javascript'})));
  W.onmessage=e=>{const d=e.data,q=pend[d.k];if(!q||q.n!==d.n)return;delete pend[d.k];put(d.k,M+d.c,q.v)};W.onerror=()=>{W=null;flush()}}}catch(e){W=null}
 function flush(){Object.keys(pend).forEach(k=>{const q=pend[k];delete pend[k];put(k,M+LZString.compressToUTF16(q.v),q.v)})}
 addEventListener('pagehide',flush);
 P.setItem=function(k,v){if(this!==window.localStorage||!Z[k]||typeof v!=='string'||v.length<2048)return s.call(this,k,v);
  if(W&&v.length>=200000){const n=++seq;pend[k]={v,n};W.postMessage({k,v,n});return}
  delete pend[k];put(k,M+LZString.compressToUTF16(v),v)};
 const gi=P.getItem;P.getItem=function(k){if(this===window.localStorage&&pend[k])return pend[k].v;return gi.call(this,k)};
 const ri=P.removeItem;P.removeItem=function(k){if(this===window.localStorage)delete pend[k];return ri.call(this,k)};
 /* shrink what is already there, biggest first */
 try{Object.keys(Z).map(k=>[k,g.call(localStorage,k)]).filter(x=>x[1]&&x[1].length>=2048&&x[1].slice(0,4)!==M).sort((a,b)=>b[1].length-a[1].length).forEach(x=>{try{localStorage.setItem(x[0],x[1])}catch(e){console.warn('lz',x[0],e)}})}catch(e){}
})();
