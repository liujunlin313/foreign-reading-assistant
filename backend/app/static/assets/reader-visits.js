/* 从页面可见性和用户交互计算阅读时段，并将事件送往监控接口。 */
(() => {
  'use strict';
  const account = window.LinguaAccount;
  const queueKey = 'lingua.pending-visits';
  let pending = [];
  try { pending = JSON.parse(sessionStorage.getItem(queueKey)) || []; } catch {}
  let sending = false, material = null, started = 0, lastInteraction = 0, idleTimer;
  let previous = null, scrollTimer;
  const seconds = () => Math.floor(Date.now() / 1000);
  const owner = () => account.user?.id || '';
  const save = () => { try { sessionStorage.setItem(queueKey, JSON.stringify(pending)); } catch {} };
  async function flush() {
    if (sending || !account.monitored || !navigator.onLine) return;
    sending = true;
    try {
      while (pending.length) {
        const item = pending[0];
        if (item.owner === owner()) {
          const response = await fetch('/api/v1/reader/activity', {method:'POST', keepalive:true,
            headers:{'Content-Type':'application/json', ...(item.owner ? {'X-Lingua-User':item.owner} : {'X-Reader-Guest':'1'})},
            body: JSON.stringify(item.data)});
          if (response.status === 429 || response.status >= 500) break;
        }
        pending.shift(); save();
      }
    } catch { /* Retry queued activity after reconnecting. */ }
    finally { sending = false; }
  }
  function record(action, loc, fields={}) {
    if (!account.monitored || !loc?.id) return;
    const data = {event_id:LinguaBookmarks.uuid(), action, occurred_at:seconds(), kind:loc.kind,
      title:loc.title, material_id:String(loc.id), version:loc.version_id,
      section:loc.section || 0, block_no:loc.block_no || 0, ...fields};
    if (pending.length >= 300) return;
    pending.push({owner:owner(), data}); save(); void flush();
  }
  function stop() {
    clearTimeout(idleTimer);
    if (!started || !material) return;
    const end = Math.min(seconds(), lastInteraction + 90);
    const point = window.LinguaReader.location();
    if (end > started) record('interval', point?.kind === material.kind && point.id === material.id ? point : material,
      {started_at:started, occurred_at:end});
    started = 0;
  }
  function wake() {
    if (!material || document.hidden || !document.hasFocus() ||
        (compactDesk.matches && document.querySelector('.reading-app')?.dataset.pane !== 'read')) return;
    if (started && seconds() > lastInteraction + 90) stop();
    if (!started) started = seconds();
    lastInteraction = seconds();
    clearTimeout(idleTimer); idleTimer = setTimeout(stop, 90000);
  }
  document.addEventListener('reader:opened', e => {
    stop(); material = e.detail;
    const moved = material.movement !== 'open' && previous?.id === material.id;
    record(material.movement || 'open', material, moved ? {from_section:previous.section, from_block:previous.block_no} : {});
    wake();
  });
  document.addEventListener('reader:closed', e => { clearTimeout(scrollTimer); stop(); previous=e.detail; material=null; });
  const reader = document.getElementById('readerModal');
  document.getElementById('readerContent').addEventListener('scroll', () => {
    clearTimeout(scrollTimer);
    scrollTimer = setTimeout(() => {
      const point = window.LinguaReader.location();
      if (!material || !point || document.hidden || material.id !== point.id || point.block_no === material.block_no) return;
      record('scroll', point, {from_section:material.section, from_block:material.block_no});
      material = point;
    }, 900);
  }, {passive:true});
  for (const name of ['pointerdown','wheel','scroll','keydown','touchstart']) {
    reader.addEventListener(name, wake, {passive:true, capture:true});
  }
  document.addEventListener('visibilitychange', () => document.hidden ? stop() : wake());
  document.addEventListener('desk:view', () => { stop(); wake(); });
  window.addEventListener('focus', wake);
  window.addEventListener('blur', stop);
  window.addEventListener('pagehide', stop);
  window.addEventListener('online', flush);
  window.LinguaVisits = {word(loc, meaning) { record('word', loc, {term:loc.term, definition:meaning.slice(0,4000)}); }};
  account.ready.then(() => {
    if (!account.monitored) { pending = []; save(); return; }
    const notice = '本站管理员可查看阅读时段、划词释义和 AI 问答原文。';
    for (const id of ['contextForm','accountForm']) {
      const note = document.createElement('p'); note.className = 'status'; note.textContent = notice;
      document.getElementById(id)?.append(note);
    }
    for (const note of document.querySelectorAll('[data-monitor-notice]')) note.hidden = false;
    void flush();
  });
})();
