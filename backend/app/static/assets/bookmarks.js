/* 协调本机书签、服务器版本和位置冲突，分享链接保留明确的段落位置。 */
(() => {
  'use strict';
  const account=window.LinguaAccount;
  const busy=new Map();
  const key=t=>account.key('position.'+t.kind+'.'+t.id);
  const path=t=>API+'/sync/bookmarks/'+t.kind+'/'+encodeURIComponent(t.id);
  const box=document.getElementById('syncConflict');
  let conflictTarget;
  function state(t){return account.read(key(t))||{revision:0,location:null};}
  function write(t,value){account.save(key(t),value);}
  function uuid(){return crypto.randomUUID?.() || 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>{
    const n=crypto.getRandomValues(new Uint8Array(1))[0]&15; return (c==='x'?n:(n&3)|8).toString(16);
  });}
  function showConflict(t){
    const current=window.LinguaReader?.location();
    if(current && (String(current.id)!==String(t.id)||current.kind!==t.kind))return;
    conflictTarget=t;box.hidden=false;
  }
  async function upload(t){
    const k=key(t); if(!k||busy.has(k)||!navigator.onLine)return;
    const owner=account.user.id;
    async function send(){
      const before=state(t), event=before.pending;
      if(!event||before.conflict)return;
      try{
        const res=await fetch(path(t),{method:'PUT',headers:{'Content-Type':'application/json','X-Lingua-User':owner},body:JSON.stringify(event),keepalive:true});
        if(account.user?.id!==owner)return;
        const data=await res.json();const now=state(t);
        if(res.status===409&&Number.isInteger(data.detail?.revision)){
          now.conflict=data.detail;write(t,now);showConflict(t);return;
        }
        if(!res.ok)return;
        now.revision=data.revision;
        if(now.pending?.event_id===event.event_id)delete now.pending;
        else if(now.pending)now.pending.base_revision=data.revision;
        write(t,now);
        if(now.pending)await send();
      }catch{/* Persisted until connectivity returns. */}
    }
    busy.set(k,true);
    try{await send();}finally{busy.delete(k);}
  }
  function stage(t){
    if(!t||!account.user)return;
    const saved=state(t);
    if(JSON.stringify(saved.location)!==JSON.stringify(t)){
      saved.location=t;
      const {kind,id,version_id,title,section,block_no,paragraph_id}=t;
      saved.pending={base_revision:saved.revision,event_id:uuid(),read_at_ms:Date.now(),location:{kind,id:String(id),version_id,title,section,block_no,paragraph_id}};
      write(t,saved);
    }
    if(saved.conflict){showConflict(t);return;}
    void upload(t);
  }
  async function resolve(t){
    await account.ready;
    if(!account.user)return null;
    const saved=state(t);box.hidden=true;
    if(saved.pending){if(saved.conflict)showConflict(t);else void upload(t);return saved.location;}
    try{
      const res=await fetch(path(t),{cache:'no-store',headers:{'X-Lingua-User':account.user.id}});
      if(!res.ok)return saved.location;
      const remote=await res.json();
      if(!state(t).pending)write(t,remote);
      return state(t).location;
    }catch{return saved.location;}
  }
  document.getElementById('useRemoteMark').onclick=()=>{
    const t=conflictTarget,s=state(t);if(!s.conflict)return;
    const loc=s.conflict.location;
    // Closing may stage the current local position. Apply the explicit choice afterwards.
    LinguaReader.close();write(t,s.conflict);box.hidden=true;if(loc)LinguaReader.open(loc);
  };
  document.getElementById('keepLocalMark').onclick=()=>{
    const t=conflictTarget,s=state(t);if(!s.pending||!s.conflict)return;
    s.revision=s.conflict.revision;s.pending={...s.pending,base_revision:s.revision,event_id:uuid()};
    delete s.conflict;write(t,s);box.hidden=true;void upload(t);
  };
  function retryPending(){
    const prefix=account.key('position.');if(!prefix)return;
    for(const k of Object.keys(localStorage))if(k.startsWith(prefix)){
      const data=account.read(k);if(data?.pending&&!data.conflict)void upload(data.location);
    }
  }
  account.ready.then(retryPending);window.addEventListener('online',retryPending);
  document.getElementById('shareReading').onclick=async()=>{
    const loc=window.LinguaReader?.location();if(!loc)return;
    const link=new URL(location.pathname,location.origin);
    for(const k of ['kind','id','version_id','section','block_no','paragraph_id'])if(loc[k]!=null)link.searchParams.set(k,String(loc[k]));
    try{
      if(navigator.share)await navigator.share({title:loc.title,url:link.href});
      else if(navigator.clipboard){await navigator.clipboard.writeText(link.href);document.getElementById('readerStatus').textContent='续读链接已复制。';}
      else window.prompt('复制续读链接',link.href);
    }catch(error){if(error.name!=='AbortError')window.prompt('复制续读链接',link.href);}
  };
  function sharedTarget() {
    const params = new URLSearchParams(window.location.search);
    const kind = params.get('kind'), id = params.get('id');
    if (!['book', 'article'].includes(kind) || !id) return null;
    const target = {kind, id};
    for (const field of ['version_id', 'paragraph_id']) {
      if (params.get(field)) target[field] = params.get(field);
    }
    for (const field of ['section', 'block_no']) {
      if (params.has(field) && /^\d+$/.test(params.get(field))) target[field] = Number(params.get(field));
    }
    return target;
  }
  window.LinguaBookmarks={resolve,stage,uuid,sharedTarget};
})();
