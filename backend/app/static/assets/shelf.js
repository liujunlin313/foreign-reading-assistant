/* 维护用户的收藏与主题书架，按已保存的材料位置重新打开正文。 */
(() => {
  'use strict';
  const dialog=document.getElementById('shelfDialog'),list=document.getElementById('savedItems'),filter=document.getElementById('savedTopic');
  const status=document.getElementById('shelfMessage'),form=document.getElementById('saveTopicForm');
  let target=null,items=[];
  function button(text,run){const b=document.createElement('button');b.type='button';b.className='soft';b.textContent=text;b.onclick=run;return b;}
  function endpoint(loc){return API+'/shelf/'+loc.kind+'/'+encodeURIComponent(loc.id);}
  function render(){
    list.replaceChildren();
    const rows=items.filter(item=>!filter.value||item.topic===filter.value);
    if(!rows.length)list.textContent='这个书架还没有材料。阅读时可点“稍后读”加入。';
    for(const item of rows){
      const row=document.createElement('div');row.className='shelf-line';
      const title=button(item.title,()=>{dialog.close();LinguaReader.open(item);});title.dir='auto';title.lang=item.language;
      const meta=document.createElement('small');meta.textContent=[item.topic,item.language].filter(Boolean).join(' · ');
      const edit=button('改主题',()=>editTopic(item));
      const remove=button('移除',async()=>{
        try{await request(endpoint(item),{method:'DELETE'});await refresh();document.dispatchEvent(new Event('shelf:changed'));}
        catch(error){status.textContent=error.message;}
      });
      row.append(title,meta,edit,remove);list.append(row);
    }
  }
  function editTopic(item){
    target=item;form.hidden=false;document.getElementById('savedMaterialTitle').textContent=item.title;
    document.getElementById('savedTopicInput').value=item.topic||'';
    document.getElementById('savedTopicInput').focus();
  }
  async function refresh(){
    const selected=filter.value;
    try{
      items=(await request(API+'/shelf')).items;
      filter.replaceChildren(new Option('全部主题',''),...Array.from(new Set(items.map(i=>i.topic).filter(Boolean))).map(t=>new Option(t,t)));
      if([...filter.options].some(o=>o.value===selected))filter.value=selected;
      render();
    }catch(error){status.textContent=error.message;}
  }
  async function show(item){
    if(!LinguaAccount.user){LinguaAccount.show();return;}
    list.replaceChildren();status.textContent='';form.hidden=true;target=null;
    dialog.showModal();await refresh();
    if(item)editTopic(items.find(i=>i.kind===item.kind&&String(i.id)===String(item.id))||item);
  }
  form.onsubmit=async event=>{
    event.preventDefault();if(!target)return;
    const body={title:target.title,language:target.language||'und',topic:document.getElementById('savedTopicInput').value.trim()};
    try{await request(endpoint(target),{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      form.hidden=true;filter.value='';await refresh();status.textContent='已保存到主题书架。';document.dispatchEvent(new Event('shelf:changed'));}
    catch(error){status.textContent=error.message;}
  };
  window.LinguaShelf = {save: show};
  filter.onchange=render;
  document.getElementById('openSavedShelf').onclick=()=>show(null);
  document.getElementById('saveMaterial').onclick=()=>{const loc=LinguaReader.location();if(loc)show(loc);};
})();
