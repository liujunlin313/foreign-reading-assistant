/* 按账号保存可离线重开的材料，恢复连接时同步待提交的学习操作。 */
(() => {
  'use strict';
  const account=LinguaAccount;
  const dialog=document.getElementById('downloadsDialog');
  const list=document.getElementById('downloadsList');
  const download=document.getElementById('downloadChapter');
  let storage;
  function database(){
    if(!storage)storage=new Promise((resolve,reject)=>{
      const open=indexedDB.open('lingua-offline',2);
      open.onupgradeneeded=()=>{
        const db=open.result;
        if(!db.objectStoreNames.contains('chapters'))db.createObjectStore('chapters',{keyPath:['owner','kind','id','version','section']}).createIndex('owner','owner');
        if(!db.objectStoreNames.contains('words'))db.createObjectStore('words',{keyPath:['owner','key']}).createIndex('owner','owner');
      };
      open.onerror=()=>reject(open.error);open.onsuccess=()=>resolve(open.result);
    });
    return storage;
  }
  async function operation(mode,fn,name='chapters'){
    const db=await database();
    return new Promise((resolve,reject)=>{
      const tx=db.transaction(name,mode);
      const req=fn(tx.objectStore(name));
      tx.oncomplete=()=>resolve(req?.result);
      tx.onerror=()=>reject(tx.error);
      tx.onabort=()=>reject(tx.error||Error('离线存储已中止'));
    });
  }
  async function clearUser(owner){
    await Promise.all(['chapters','words'].map(name=>operation('readwrite',store=>{
      const rows=store.index('owner').openCursor(IDBKeyRange.only(owner));
      rows.onsuccess=()=>{const cursor=rows.result;if(cursor){cursor.delete();cursor.continue();}};
    },name)));
  }
  function owner(){return account.user?.id;}
  async function cached(target){
    if(!owner()||!target.version_id)return null;
    return operation('readonly',s=>s.get([owner(),target.kind,String(target.id),target.version_id,Number(target.section||0)])).catch(()=>null);
  }
  async function prepareLexicon(record,language,status){
    if(!['en','ja','zh'].includes(language.split('-')[0]))return null;
    const packets={coverage:null,entries:Object.create(null),spans:Object.create(null)};
    let batch=[],size=0;
    async function flush(){
      if(!batch.length)return;
      const data=await request(API+'/dictionary/offline',{method:'POST',headers:{'Content-Type':'application/json','X-Lingua-User':record.owner},
        body:JSON.stringify({language,paragraphs:batch})});
      packets.coverage=data.coverage;
      Object.assign(packets.entries,data.entries);
      for(const row of data.paragraphs){
        const spans=packets.spans[row.block_no]??=[];
        for(const span of row.spans)spans.push(span);
      }
      batch=[];size=0;
    }
    status.textContent='正在准备本章的离线词典…';
    const paragraphs=record.blocks?.map(b=>[b.block_no,b.body])||record.article.paragraphs.map(p=>[p.paragraph_index,p.content]);
    for(const [block_no,body] of paragraphs){
      const chars=Array.from(body);
      for(let start=0;start<chars.length;start+=7900){
        const text=chars.slice(start,start+8000).join('');
        if(batch.length>=40||size+text.length>45000)await flush();
        batch.push({block_no,offset:start,text});size+=text.length;
        if(start+8000>=chars.length)break;
      }
    }
    await flush();
    return packets;
  }
  async function selection(word){
    const lexicon=(await cached(word))?.lexicon;
    if(!lexicon)return null;
    const seen=new Set(),options=[];
    for(const [start,end,lemma,kind,entryKey] of lexicon.spans[word.block_no]||[]){
      if(start>word.start||end<word.end)continue;
      const key=JSON.stringify([start,end,lemma]);
      if(seen.has(key))continue;
      seen.add(key);
      const surface=Array.from(word.text).slice(start,end).join('');
      // Previously downloaded chapters may contain a lowercased or stemmed acronym.
      if (/^(?:[A-Z][A-Z0-9]{1,11}|(?:[A-Z]\.){2,8}|PLoS)$/.test(surface) && kind !== 'acronym') continue;
      options.push({...lexicon.entries[entryKey || lemma],surface,lemma,kind,start,end});
    }
    if(!options.some(o=>o.start===word.start&&o.end===word.end)){
      options.unshift({start:word.start,end:word.end,surface:word.term,kind:'selected',term_language:word.language});
    }
    return {options,coverage:lexicon.coverage};
  }
  function sameActor(id){return id&&id===owner()&&localStorage.getItem('lingua.actor')===id;}
  async function queueWord(word){
    const actor=owner();
    if(!sameActor(actor))throw Error('请登录后收藏。');
    const key=word.event_id || JSON.stringify([word.kind,word.id,word.version_id,word.section,word.block_no,word.start,word.end]);
    await operation('readwrite',s=>s.put({owner:actor,key,word}),'words');
  }
  let syncing=false;
  async function flushWords(){
    const actor=owner();
    if(syncing||!sameActor(actor)||!navigator.onLine)return;
    syncing=true;
    try{
      const records=await operation('readonly',s=>s.index('owner').getAll(actor),'words');
      for(const row of records){
        if(!sameActor(actor))break;
        const res=await fetch(API+'/vocabulary/passages',{method:'POST',headers:{'Content-Type':'application/json','X-Lingua-User':actor},body:JSON.stringify(row.word)});
        if(!res.ok)break;
        document.dispatchEvent(new Event('wordbook:changed'));
        await operation('readwrite',s=>s.delete([actor,row.key]),'words');
      }
    }catch{/* The next confirmed connection retries the same versioned selections. */}
    finally{syncing=false;}
  }
  account.ready.then(flushWords);window.addEventListener('online',flushWords);
  async function downloadCurrent(){
    const loc=LinguaReader.location(), actor=owner();
    if(!actor){account.show();return;}
    if(!loc)return;
    download.disabled=true;
    const status=document.getElementById('readerStatus');status.textContent='正在保存供离线阅读…';
    try{
      const rec={owner:actor,kind:loc.kind,id:String(loc.id),version:loc.version_id,section:loc.section||0,title:loc.title,location:loc};
      if(loc.kind==='book'){
        const base=API+'/library/books/'+loc.id;
        rec.toc=await request(base+'/contents?'+new URLSearchParams({version:loc.version_id}));
        const entry=rec.toc.sections.find(s=>s.section_no===rec.section);
        if(!entry)throw Error('章节已更新，请重新打开');
        rec.blocks=[];let offset=0;
        do{
          const p=await request(base+'/read?'+new URLSearchParams({version:loc.version_id,section:rec.section,offset,limit:200}));
          rec.blocks.push(...p.blocks);offset=p.next_offset;
        }while(offset!=null);
        if(rec.blocks.length!==entry.block_count)throw Error('章节不完整，请重试');
      }else rec.article=await request(API+'/articles/'+loc.id+'/content?'+new URLSearchParams({version:loc.version_id}));
      rec.lexicon=await prepareLexicon(rec,loc.language||'en',status);
      if(!sameActor(actor))return;
      await operation('readwrite',s=>s.put(rec));
      status.textContent=rec.lexicon?'本章及离线词典已保存。':'正文已保存。该语种查词需要联网。';
    }catch(error){status.textContent='保存失败：'+error.message;}
    finally{download.disabled=false;}
  }
  async function show(){
    if(!owner()){account.show();return;}
    list.replaceChildren();
    if(!dialog.open)dialog.showModal();
    try{
      const rows=await operation('readonly',s=>s.index('owner').getAll(IDBKeyRange.only(owner())));
      if(!rows.length)list.textContent='在阅读器中选择“保存离线”，即可在这里读已下载的章节。';
      for(const row of rows){
        const item=document.createElement('div');item.className='shelf-line';
        const open=document.createElement('button');open.className='study-button';
        open.textContent=row.kind==='book'?row.title+' · 第 '+(row.section+1)+' 节':row.title;
        open.onclick=()=>{dialog.close();LinguaReader.open({...row.location,offline:true}, {resumeDownload:true});};
        const remove=document.createElement('button');remove.className='soft';remove.textContent='移除下载';
        remove.onclick=async()=>{await operation('readwrite',s=>s.delete([owner(),row.kind,row.id,row.version,row.section]));show();};
        item.append(open,remove);list.append(item);
      }
    }catch(error){list.textContent=error.message;}
  }
  window.LinguaOffline={cached,clearUser,selection,queueWord,flushWords};
  document.getElementById('openDownloads').onclick=show;
  download.onclick=downloadCurrent;
  if('serviceWorker' in navigator)navigator.serviceWorker.register('/reader-sw.js').catch(()=>{});
})();
