/* 2026-12-03: browser storage (about 5 MB per site, shared by the app and the admin) filled up on Ahmed's phone:
   the admin showed 0 pending and could not save. The big keys are now stored compressed (lz-string, about 4-6x smaller).
   Reads and writes stay plain JSON for every other piece of code. */
(function(){if(!window.LZString||!window.Storage||location.pathname.indexOf('/staging/')>=0)return; /* the staging copy must never rewrite the live pages' storage */const Z={'tk-pub':1,'tk-pl':1,'tk-rowsh':1,'tk-rev':1,'tk-imp':1,'tk-man':1,'tk-edits':1,'tk-wsn':1,'trekker':1},M='\u0001lz:',P=Storage.prototype,g=P.getItem,s=P.setItem,memo={};
 P.getItem=function(k){const v=g.call(this,k);if(this!==window.localStorage||!Z[k]||v==null||v.slice(0,4)!==M)return v;const m=memo[k];if(m&&m[0]===v)return m[1];let d=null;try{d=LZString.decompressFromUTF16(v.slice(4))}catch(e){}memo[k]=[v,d];return d};
 P.setItem=function(k,v){if(this!==window.localStorage||!Z[k]||typeof v!=='string'||v.length<2048)return s.call(this,k,v);const c=M+LZString.compressToUTF16(v);memo[k]=[c,v];try{s.call(this,k,c)}catch(e){try{localStorage.removeItem(k);s.call(this,k,c)}catch(e2){throw e2}}};
 /* shrink what is already there, biggest first */
 try{Object.keys(Z).map(k=>[k,g.call(localStorage,k)]).filter(x=>x[1]&&x[1].length>=2048&&x[1].slice(0,4)!==M).sort((a,b)=>b[1].length-a[1].length).forEach(x=>{try{localStorage.setItem(x[0],x[1])}catch(e){console.warn('lz',x[0],e)}})}catch(e){}
})();
