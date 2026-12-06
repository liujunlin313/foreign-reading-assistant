/* 在同一篇文章已获取的语种版本之间切换，切换材料时清空旧选项。 */
(() => {
  'use strict';
  const label=document.getElementById('readerTranslations');
  const select=label.querySelector('select');
  const names=new Intl.DisplayNames(['zh-CN'],{type:'language'});
  let generation=0,editions=[];
  function clear(){
    generation++;editions=[];select.replaceChildren();label.hidden=true;select.disabled=false;
  }
  document.addEventListener('reader:closed',clear);
  document.addEventListener('reader:opened',async event=>{
    clear();
    const loc=event.detail;
    if(loc?.kind!=='article'||!navigator.onLine)return;
    const requestNo=generation;
    try{
      const data=await request(API+'/articles/'+encodeURIComponent(loc.id)+'/translations');
      if(generation!==requestNo)return;
      editions=(data.items||[]).filter(item=>item.article_id&&item.language);
      if(editions.length<2||!editions.some(item=>item.article_id===loc.id))return;
      select.replaceChildren(...editions.map(item=>new Option(names.of(item.language),item.article_id)));
      select.value=loc.id;label.hidden=false;
    }catch{ /* A private article or missing edition may have no confirmed translations. */ }
  });
  select.onchange=async()=>{
    const next=editions.find(item=>item.article_id===select.value),previous=LinguaReader.location();
    if(!next||!previous)return;
    select.disabled=true;
    const opened=await LinguaReader.open({kind:'article',id:next.article_id,language:next.language});
    if(!opened){
      select.disabled=false;select.value=previous.id;
      document.getElementById('readerStatus').textContent='暂时无法打开这个译本，可继续阅读当前版本。';
    }
  };
})();

