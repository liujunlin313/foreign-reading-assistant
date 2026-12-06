/* 把阅读时长归入学习日历，按天打开读过的材料。 */
(() => {
  "use strict";
  const endpoint = "/api/v1/learning/";
  const eventPrefix = () => LinguaAccount.key("reading-event.");
  const unsaved = new Map();
  let flushing = null, location = null, since = 0, lastAction = 0;

  function node(tag, text = "", className = "") {
    const n = document.createElement(tag);
    n.textContent = text;
    if (className) n.className = className;
    return n;
  }
  function btn(text, callback) {
    const b = node("button", text, "study-button");
    b.type = "button"; b.onclick = callback;
    return b;
  }
  const pad = n => String(n).padStart(2,"0");
  const localDate = d => [d.getFullYear(), pad(d.getMonth()+1), pad(d.getDate())].join("-");
  function timestamp(d) {
    const offset = -d.getTimezoneOffset();
    return localDate(d) + "T" + [pad(d.getHours()),pad(d.getMinutes()),pad(d.getSeconds())].join(":")
      + (offset < 0 ? "-" : "+") + pad(Math.floor(Math.abs(offset)/60)) + ":" + pad(Math.abs(offset)%60);
  }
  const duration = seconds => seconds < 60 ? seconds + " 秒" : Math.round(seconds/60) + " 分钟";

  function enqueue(payload) {
    const prefix=eventPrefix(); if(!prefix)return;
    const key = prefix + payload.event_id;
    unsaved.set(key, payload);
    try { localStorage.setItem(key, JSON.stringify(payload)); } catch { /* in-memory queue still uploads */ }
  }
  function flush() {
    if (!flushing && navigator.onLine) {
      flushing = upload().finally(() => { flushing = null; });
    }
    return flushing;
  }
  async function upload() {
    const prefix=eventPrefix();if(!prefix)return;
    try {
      try {
        for (let i=0; i<localStorage.length; ++i) {
          const key = localStorage.key(i);
          if (key?.startsWith(prefix) && !unsaved.has(key)) unsaved.set(key, JSON.parse(localStorage.getItem(key)));
        }
      } catch { /* storage may be unavailable in private mode */ }
      for (const [key,payload] of unsaved) {
        const response = await fetch(endpoint+"events",{method:"POST",headers:{"Content-Type":"application/json","X-Lingua-User":LinguaAccount.user.id},
          body:JSON.stringify(payload),keepalive:true});
        if (!response.ok && response.status !== 404 && response.status !== 422) break;
        unsaved.delete(key);
        try {localStorage.removeItem(key);} catch {}
      }
    } catch { /* retry on the next heartbeat or network recovery */ }

  }
  function snapshot(fallback) {
    const now = window.LinguaReader?.location();
    const value = now?.id === fallback?.id && now?.kind === fallback?.kind ? now : fallback;
    if (!value?.id || !value?.version_id) return null;
    return {kind:value.kind, id:String(value.id), title:value.title || String(value.id), version_id:value.version_id,
      section:Number(value.section||0), block_no:Number(value.block_no||0), paragraph_id:value.paragraph_id || null};
  }
  function checkpoint(completed=false) {
    if (!location) return;
    const now=Date.now(), end=Math.min(now,lastAction+90000);
    const seconds=since ? Math.min(60,Math.max(0,Math.floor((end-since)/1000))) : 0;
    const anchor=snapshot(location);
    if (anchor && (seconds || completed)) {
      enqueue({event_id:LinguaBookmarks.uuid(), ended_at:timestamp(new Date(completed && !seconds ? now : end)),
        seconds, completed, location:anchor});
    }
    if (since) since = end < now ? 0 : end - ((end-since)%1000);
  }
  function wake() {
    if (!location || document.hidden || dialog.open || (compactDesk.matches && desk.dataset.pane !== 'read')) return;
    const now = Date.now();
    if (now > lastAction+90000) {checkpoint(); since=now;}
    if (!since) since=now;
    lastAction=now;
  }
  document.addEventListener("desk:view", () => { if (compactDesk.matches && desk.dataset.pane !== "read") pause(); else wake(); });
  function pause() { checkpoint(); since=0; void flush(); }
  document.addEventListener("reader:opened", e => {
    checkpoint(); location=e.detail; since=0; wake();
    complete.hidden=!location?.id; complete.textContent="标记读完";
  });
  document.addEventListener("reader:closed", () => { pause(); location=null; complete.hidden=true; });
  for (const name of ["pointerdown","keydown","wheel","touchstart","scroll"]) {
    document.querySelector("#readerModal").addEventListener(name,wake,{passive:true,capture:true});
  }
  document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); else wake(); });
  window.addEventListener("pagehide",pause);
  window.addEventListener("blur",pause);
  window.addEventListener("focus",wake);
  window.addEventListener("online",flush);
  setInterval(() => { checkpoint(); void flush(); },10000);
  const complete = btn("标记读完", () => {
    if (!LinguaAccount.user) { LinguaAccount.show(); return; }
    checkpoint(true); void flush(); complete.textContent="今日已读完";
  });
  complete.hidden=true;
  document.querySelector(".reader-foot").prepend(complete);

  const dialog=node("dialog","","study-dialog calendar-dialog");
  dialog.setAttribute("aria-label","学习日历");
  const titlebar=node("header","","study-row");
  titlebar.append(node("h2","学习日历"),btn("关闭",()=>dialog.close()));
  const nav=node("div","","study-row calendar-month");
  const monthLabel=node("strong");
  let showing=new Date(), chosen=localDate(showing), sequence=0;
  const days=node("div","","calendar-grid"), details=node("section","","calendar-details");
  const status=node("p"); status.setAttribute("role","status");
  nav.append(btn("上个月",()=>advance(-1)),monthLabel,btn("下个月",()=>advance(1)));
  dialog.append(titlebar,nav,days,status,details);
  document.body.append(dialog);
  dialog.addEventListener("close",wake);
  const launcher=btn("学习日历", async () => {
    if (!LinguaAccount.user) { LinguaAccount.show(); return; }
    pause(); dialog.showModal(); await flush(); await render();
  });
  document.querySelector(".topbar").append(launcher);
  function advance(n) {
    showing=new Date(showing.getFullYear(),showing.getMonth()+n,1);
    chosen=localDate(showing);
    void render();
  }
  async function render() {
    const run=++sequence, month=localDate(showing).slice(0,7);
    monthLabel.textContent=month; status.textContent="正在读取…";
    days.replaceChildren(); details.replaceChildren();
    try {
      const response=await fetch(endpoint+"calendar?month="+month);
      if (!response.ok) throw new Error("无法读取学习记录，请重试。");
      const result=await response.json();
      if (run!==sequence) return;
      status.textContent=result.days.length ? "本月阅读 "+result.days.length+" 天" : "这个月还没有学习记录。";
      const byDate=new Map(result.days.map(d=>[d.date,d]));
      const y=showing.getFullYear(), m=showing.getMonth(), n=new Date(y,m+1,0).getDate();
      for (const name of ["一","二","三","四","五","六","日"]) days.append(node("span",name,"calendar-weekday"));
      const blanks=(new Date(y,m,1).getDay()+6)%7;
      for(let i=0;i<blanks;i++) days.append(node("span"));
      function select(date) {
        chosen=date;
        for(const b of days.querySelectorAll("button")) b.setAttribute("aria-pressed",String(b.dataset.date===date));
        const row=byDate.get(date);
        details.replaceChildren(node("h3",date+" · "+duration(row?.seconds||0)));
        if (!row) {details.append(node("p","当天暂无阅读记录")); return;}
        for(const material of row.materials) {
          const entry=node("div","","calendar-material");
          const loc=material.location;
          entry.append(node("strong",loc.title),node("small",duration(material.seconds)+(material.completed?" · 已读完":"")),
            btn("继续阅读",async ()=>{
              dialog.close();
              try {await window.LinguaReader.open(loc);}
              catch(error) {dialog.showModal(); status.textContent=error.message;}
            }));
          details.append(entry);
        }
      }
      for(let d=1;d<=n;d++) {
        const date=month+"-"+pad(d), active=byDate.has(date);
        const b=btn(String(d),()=>select(date));
        b.dataset.date=date; b.classList.toggle("has-reading",active);
        b.setAttribute("aria-label",date+(active?" 有阅读记录":""));
        days.append(b);
      }
      select(chosen);
    } catch(error) {if(run===sequence)status.textContent=error.message;}
  }
  LinguaAccount.ready.then(flush);
})();
