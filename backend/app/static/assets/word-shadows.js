/* 按当前读者的查词历史给正文做淡色标注，并报告读到的新位置。 */
(() => {
  'use strict';
  const area = document.querySelector('#readerContent');
  const store = window.LinguaAccount;
  const prefix = () => store.key('word-encounter.');
  const actor = () => store.user?.id;
  let reader, profile = [], matches = [], loading = 0, timer, flushing = false;
  const observed = new Set();
  const since = new Map();

  function clearRanges() {
    for (const level of [1,2,3]) window.CSS?.highlights?.delete('word-shadow-'+level);
    matches = [];
    since.clear();
    clearTimeout(timer);
  }

  function display() {
    clearRanges();
    if (!reader || !actor()) return;
    const highlights = [[],[],[],[]];
    const byForm = new Map();
    const language = reader.language || 'en';
    for (const item of profile.filter(word => word.language === language)) {
      for (const form of item.forms) {
        if (!form) continue;
        const folded = form.toLocaleLowerCase(language);
        if (!byForm.has(folded)) byForm.set(folded, []);
        byForm.get(folded).push(item);
      }
    }
    if (!byForm.size) return;
    const escape = text => text.replace(/[.*+?^$\x7b\x7d()|[\]\\]/g, '\\$&');
    const forms = [...byForm.keys()].sort((a,b) => b.length-a.length).map(escape).join('|');
    const boundaries = !/^(ja|zh)(-|$)/.test(language);
    const regex = new RegExp((boundaries?'(?<![\\p{L}\\p{M}\\p{N}])':'')+'(?:'+forms+')'+
      (boundaries?'(?![\\p{L}\\p{M}\\p{N}])':''), 'giu');
    for (const block of area.querySelectorAll('p[data-block-no]')) {
      const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
      let base = 0;
      while (walker.nextNode()) {
        const node = walker.currentNode;
        let offset = 0, codepoints = base;
        for (const result of node.data.matchAll(regex)) {
          codepoints += Array.from(node.data.slice(offset,result.index)).length;
          const start = codepoints, surface = result[0];
          offset = result.index + surface.length;
          codepoints += Array.from(surface).length;
          const entries = byForm.get(surface.toLocaleLowerCase(language)) || [];
          const item = entries.find(w => w.acronym && w.forms.includes(surface)) ||
            entries.find(w => !w.acronym);
          if (!item) continue;
          const range = document.createRange();
          range.setStart(node,result.index); range.setEnd(node,offset);
          highlights[item.level].push(range);
          const hit = {word_id:item.id,generation:item.generation,kind:reader.kind,id:String(reader.id),
            version_id:reader.version_id,section:reader.section || 0,block_no:Number(block.dataset.blockNo),start,end:codepoints};
          matches.push({range, hit, key:JSON.stringify(hit)});
        }
        base = codepoints + Array.from(node.data.slice(offset)).length;
      }
    }
    if (window.CSS?.highlights && window.Highlight) {
      for (const level of [1,2,3]) CSS.highlights.set('word-shadow-'+level,new Highlight(...highlights[level]));
    }
    schedule();
  }

  async function refresh(useCache=true) {
    const serial = ++loading, owner = actor();
    if (!owner) { profile=[]; clearRanges(); return; }
    if (useCache) {
      profile = store.read(store.key('word-shadows')) || [];
      display();
    }
    try {
      const rows = await request(API+'/word-memory/active',{headers:{'X-Lingua-User':owner},cache:'no-store'});
      if (serial !== loading || actor() !== owner) return;
      if (JSON.stringify(profile) === JSON.stringify(rows)) return;
      profile = rows;
      store.save(store.key('word-shadows'),rows);
      display();
    } catch { /* Downloaded chapters retain the last confirmed personal cues. */ }
  }

  function schedule() {
    clearTimeout(timer);
    if (!document.hidden && matches.length) timer = setTimeout(visible,160);
  }
  function visible() {
    if (!reader || !actor() || document.hidden || !matches.length) return;
    const bounds = area.getBoundingClientRect();
    const now = performance.now();
    let waiting = false, queued = false;
    for (const {range,hit,key} of matches) {
      if (observed.has(key)) continue;
      const rect = range.getBoundingClientRect();
      const x = (rect.left+rect.right)/2, y = (rect.top+rect.bottom)/2;
      if (!rect.width || x < Math.max(0,bounds.left) || x > Math.min(innerWidth,bounds.right) ||
          y < Math.max(0,bounds.top) || y > Math.min(innerHeight,bounds.bottom) ||
          !area.contains(document.elementFromPoint(x,y))) { since.delete(key); continue; }
      if (!since.has(key)) since.set(key,now);
      if (now-since.get(key) < 1600) { waiting=true; continue; }
      // Keep a durable per-position receipt. Tabs can safely submit the same key.
      try { store.save(prefix()+key,hit); observed.add(key); queued=true; }
      catch { since.delete(key); }
    }
    if (queued) void flush();
    if (waiting) timer=setTimeout(visible,350);
  }
  async function flush() {
    const owner = actor(), base = prefix();
    if (flushing || !owner || !navigator.onLine) return;
    flushing=true;
    let changed=false;
    try {
      while (actor()===owner) {
        const keys=Object.keys(localStorage).filter(k=>k.startsWith(base)).slice(0,128);
        if (!keys.length) break;
        const result=await request(API+'/word-memory/encounters',{method:'POST',
          headers:{'Content-Type':'application/json','X-Lingua-User':owner},
          body:JSON.stringify({occurrences:keys.map(k=>store.read(k)).filter(Boolean)})});
        keys.forEach(k=>localStorage.removeItem(k));
        changed ||= result.changed;
      }
    } catch { /* Retry on the next connection or open. */ }
    finally { flushing=false; }
    if (changed && actor()===owner) void refresh();
  }
  document.addEventListener('reader:sentence-markup',display);
  document.addEventListener('reader:opened',e=>{
    reader=e.detail; observed.clear(); void refresh(); void flush();
  });
  document.addEventListener('reader:closed',()=>{ reader=null; observed.clear(); clearRanges(); });
  document.addEventListener('wordbook:changed',()=>{ if(reader) void refresh(); });
  area.addEventListener('scroll',()=>{ since.clear(); schedule(); },{passive:true});
  window.addEventListener('resize',schedule);
  window.addEventListener('storage',event=>{
    if(reader && event.key===store.key('word-shadows')) {
      profile=store.read(event.key) || []; display();
    }
  });
  setInterval(()=>{if(reader && !document.hidden && navigator.onLine)void refresh(false);},30000);
  window.addEventListener('online',()=>{ if(reader) void refresh(); void flush(); });
  document.addEventListener('visibilitychange',()=>{
    since.clear(); if(!document.hidden && reader) { void refresh(); void flush(); }
  });
})();
