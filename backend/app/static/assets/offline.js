(() => {
  'use strict';
  const account=LinguaAccount;
  const dialog=document.getElementById('downloadsDialog');
  const list=document.getElementById('downloadsList');
  const download=document.getElementById('downloadChapter');
  let storage;
  function database(){
    if(!storage)storage=new Promise((resolve,reject)=>{
      const open=indexedDB.open('lingua-offline',1);
      open.onupgradeneeded=()=>open.result.createObjectStore('chapters',{keyPath:['owner','kind','id','version','section']}).createIndex('owner','owner');
      open.onerror=()=>reject(open.error);open.onsuccess=()=>resolve(open.result);
    });
    return storage;
  }
  async function operation(mode,fn){
    const db=await database();
    return new Promise((resolve,reject)=>{
      const tx=db.transaction('chapters',mode);
      const req=fn(tx.objectStore('chapters'));
      tx.oncomplete=()=>resolve(req?.result);
      tx.onerror=()=>reject(tx.error);
      tx.onabort=()=>reject(tx.error||Error('离线存储已中止'));
    });
  }
  async function clearUser(owner){
    await operation('readwrite',store=>{
      const rows=store.index('owner').openCursor(IDBKeyRange.only(owner));
      rows.onsuccess=()=>{const cursor=rows.result;if(cursor){cursor.delete();cursor.continue();}};
    });
  }
  function owner(){return account.user?.id;}
  async function cached(target){
    if(!owner()||!target.version_id)return null;
    return operation('readonly',s=>s.get([owner(),target.kind,String(target.id),target.version_id,Number(target.section||0)])).catch(()=>null);
  }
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
      if(actor!==owner()||localStorage.getItem('lingua.actor')!==actor)return;
      await operation('readwrite',s=>s.put(rec));
      status.textContent='已保存，可从“离线阅读”打开。';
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
        open.onclick=()=>{dialog.close();LinguaReader.open({...row.location,offline:true});};
        const remove=document.createElement('button');remove.className='soft';remove.textContent='移除下载';
        remove.onclick=async()=>{await operation('readwrite',s=>s.delete([owner(),row.kind,row.id,row.version,row.section]));show();};
        item.append(open,remove);list.append(item);
      }
    }catch(error){list.textContent=error.message;}
  }
  window.LinguaOffline={cached,clearUser};
  document.getElementById('openDownloads').onclick=show;
  download.onclick=downloadCurrent;
  if('serviceWorker' in navigator)navigator.serviceWorker.register('/reader-sw.js').catch(()=>{});
})();
