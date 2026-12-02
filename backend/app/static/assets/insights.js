(() => {
  'use strict';
  const get=id=>document.getElementById(id);
  const dialog=get('insightsDialog'),status=get('insightsStatus'),terms=get('keywordList'),output=get('contextAnswer');
  let loc,selection,generation=0;
  const node=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;n.dir='auto';return n;};
  function button(text,fn){const b=node('button',text);b.type='button';b.className='soft';b.onclick=fn;return b;}
  function close(){generation++;dialog.close();}
  dialog.addEventListener('cancel',()=>{generation++;});
  function paragraphAt(where){
    return [...get('readerContent').querySelectorAll('p[data-block-no]')].find(p=>where.paragraph_id
      ?p.dataset.paragraphId===where.paragraph_id:Number(p.dataset.blockNo)===Number(where.block_no));
  }
  async function open(){
    loc=LinguaReader.location();if(!loc)return;
    if(!LinguaAccount.user){LinguaAccount.show();return;}
    const version=++generation;
    const picked=window.LinguaWordbook?.selection();
    selection=picked&&picked.id===String(loc.id)&&picked.version_id===loc.version_id?picked:null;
    const block=selection?.text||paragraphAt(loc)?.textContent||'';
    const sample=selection?.term || Array.from(block).slice(0,120).join('');
    get('contextExcerpt').textContent=sample;
    get('contextQuestion').value='';
    get('contextSubmit').disabled=!sample;
    if(!selection)selection={...loc,start:0,end:Array.from(sample).length};
    get('insightsTitle').textContent='精读 · '+loc.title;
    status.textContent='正在读取材料分析…';terms.replaceChildren();output.replaceChildren();dialog.showModal();
    try{
      const data=await request(API+'/insights/'+loc.kind+'/'+encodeURIComponent(loc.id)+'?'+new URLSearchParams({version:loc.version_id}));
      if(version!==generation)return;
      const parts=[];
      if(data.difficulty_level)parts.push('材料难度 '+data.difficulty_level+'/5');
      if(data.familiarity!=null)parts.push('已记录词掌握率 '+Math.round(data.familiarity*100)+'%');
      if(data.reason)parts.push(data.reason);
      status.textContent=parts.join(' · ');
      for(const hit of data.keywords||[]){
        terms.append(button(hit.term+' · '+hit.count,async()=>{
          const target={...loc,...hit,id:loc.id,version_id:loc.version_id,paragraph_id:hit.paragraph_id||null};
          close();
          try{
            await window.LinguaWordbook.jump(target,Array.from(hit.text||'').slice(hit.start,hit.end).join('')||hit.term);
          }catch(error){get('readerStatus').textContent=error.message;}
        }));
      }
      if(!terms.childElementCount)terms.textContent='暂无可定位的关键词。';
    }catch(error){if(version===generation)status.textContent=error.message;}
  }
  get('openInsights').onclick=open;get('closeInsights').onclick=close;
  document.addEventListener('lingua:explain-selection',open);
  get('contextForm').onsubmit=async event=>{
    event.preventDefault();if(!selection)return;
    const question=get('contextQuestion').value.trim();if(!question)return;
    const serial=generation;
    const payload={kind:loc.kind,id:String(loc.id),version:loc.version_id,section:selection.section||0,
      block_no:selection.block_no,paragraph_id:selection.paragraph_id||null,start:selection.start,end:selection.end,question};
    output.textContent='正在结合原文解释…';get('contextSubmit').disabled=true;
    try{
      const answer=await request(API+'/insights/explain',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
      if(serial!==generation)return;
      output.replaceChildren(node('p',answer.answer));
      for(const [i,cite] of (answer.citations||[]).entries()){
        const row=node('blockquote',cite.text||'');
        row.append(button('查看依据 '+(i+1),()=>{const target={...loc,...cite,version_id:cite.version_id||loc.version_id};close();LinguaReader.open(target);}));
        output.append(row);
      }
    }catch(error){if(serial===generation)output.textContent=error.message;}
    finally{if(serial===generation)get('contextSubmit').disabled=false;}
  };
})();
