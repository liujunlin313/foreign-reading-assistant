/* 用当前材料版本和选区发起精读提问，并把引用按钮连回原段。 */
(() => {
  'use strict';
  const get=id=>document.getElementById(id);
  const dialog=get('insightsDialog'),status=get('insightsStatus'),terms=get('keywordList'),output=get('contextAnswer');
  const questionField=get('contextQuestion'),fillQuestion=get('fillContextQuestion');
  let loc,selection,generation=0;
  function suggestedQuestion(term) {
    if (!term) return '这段原文主要表达了什么意思？';
    if (LinguaWordIntent.referenceWord(term)) return '“'+term+'”在这里指什么？';
    return '“'+term+'”在这段原文中是什么意思？';
  }
  function updateSuggestion() {
    fillQuestion.hidden=Boolean(questionField.value) || !questionField.placeholder;
  }
  function acceptSuggestion() {
    if (questionField.value || !questionField.placeholder) return;
    questionField.value=questionField.placeholder;
    questionField.focus();
    questionField.setSelectionRange(questionField.value.length,questionField.value.length);
    questionField.dispatchEvent(new Event('input',{bubbles:true}));
  }
  questionField.addEventListener('input',updateSuggestion);
  questionField.addEventListener('keydown',event=>{
    if (event.key!=='Tab' || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey ||
        event.isComposing || event.repeat || questionField.value || !questionField.placeholder) return;
    event.preventDefault();
    acceptSuggestion();
  });
  fillQuestion.onclick=acceptSuggestion;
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
    questionField.value='';
    questionField.placeholder=sample ? suggestedQuestion(selection?.term) : '';
    updateSuggestion();
    get('contextSubmit').disabled=!sample;
    if(!selection)selection={...loc,start:0,end:Array.from(sample).length};
    get('insightsTitle').textContent='精读 · '+loc.title;
    status.textContent='正在读取材料分析…';terms.replaceChildren();output.replaceChildren();dialog.showModal();
    try{
      const data=await request(API+'/insights/'+loc.kind+'/'+encodeURIComponent(loc.id)+'?'+new URLSearchParams({version:loc.version_id}));
      if(version!==generation)return;
      const parts=[];
      if(data.difficulty_level)parts.push('材料难度 '+LinguaLevels.label(data.difficulty_level,data.language));
      if(data.personal_difficulty_level)parts.push('对你的预计难度 '+LinguaLevels.label(data.personal_difficulty_level,data.language));
      if(data.familiarity!=null)parts.push('已记录词掌握率 '+Math.round(data.familiarity*100)+'%');
      if(data.reason)parts.push(data.reason);
      status.textContent=parts.join(' · ');
      for(const hit of data.keywords||[]){
        terms.append(button(hit.term+' · '+hit.count,async()=>{
          const target={...loc,...hit,id:loc.id,version_id:loc.version_id,paragraph_id:hit.paragraph_id||null};
          close();
          try{
            await window.LinguaWordbook.jump(target,hit.surface||hit.term);
          }catch(error){get('readerStatus').textContent=error.message;}
        }));
      }
      if(!terms.childElementCount)terms.textContent='暂无可定位的关键词。';
    }catch(error){if(version===generation)status.textContent=error.message;}
  }
  const recommendDialog=get('recommendDialog'),recommendStatus=get('recommendStatus'),recommendList=get('recommendedArticles');
  let recommendationRequest=0;
  const targetLevel=get('recommendTarget'),language=get('recommendLanguage');
  async function recommend(){
    const serial=++recommendationRequest;
    recommendList.replaceChildren();recommendStatus.textContent='正在根据已保存的文章和学习记录筛选…';
    const params=new URLSearchParams({target:targetLevel.value});
    if(language.value)params.set('language',language.value);
    try{
      const data=await request(API+'/recommendations?'+params);
      if(serial!==recommendationRequest||!recommendDialog.open)return;
      recommendStatus.textContent=data.items.length?'按适合程度排序 · 从最近 '+data.candidate_count+' 篇中选出':'当前条件下没有可推荐的文章。可切换语种，或先获取一篇外刊。';
      for(const item of data.items){
        const row=node('article','');row.className='find-hit';
        const detail=node('div',''),title=node('strong',item.title);
        title.lang=item.language||'und';
        const levels=[];
        if(item.difficulty_level!=null)levels.push('材料难度 '+LinguaLevels.label(item.difficulty_level,item.language));
        if(item.personal_difficulty_level!=null)levels.push('对你的预计难度 '+LinguaLevels.label(item.personal_difficulty_level,item.language));
        detail.append(title,node('p',[item.language,...levels].filter(Boolean).join(' · ')));
        if(item.reason)detail.append(node('p',item.reason));
        row.append(detail,button('开始阅读',()=>{
          recommendDialog.close();
          LinguaReader.open({kind:'article',id:item.id,language:item.language});
        }));
        recommendList.append(row);
      }
    }catch(error){if(serial===recommendationRequest)recommendStatus.textContent=error.message;}
  }
  get('openRecommendations').onclick=async()=>{
    if(!await LinguaAccount.ready){LinguaAccount.show();return;}
    const previous=language.value;
    language.replaceChildren(...Array.from(get('catalogLanguage').options,o=>new Option(o.text,o.value)));
    if([...language.options].some(o=>o.value===previous))language.value=previous;
    LinguaLevels.update(targetLevel,language.value,false);
    recommendDialog.showModal();void recommend();
  };
  targetLevel.onchange=recommend;
  language.onchange=()=>{LinguaLevels.update(targetLevel,language.value,false);void recommend();};
  get('openInsights').onclick=open;get('closeInsights').onclick=close;
  document.addEventListener('lingua:explain-selection',open);
  get('contextForm').onsubmit=async event=>{
    event.preventDefault();if(!selection)return;
    const question=questionField.value.trim();if(!question)return;
    const serial=generation;
    const word=LinguaWordbook.askedTarget(question,selection,loc);
    const payload={kind:loc.kind,id:String(loc.id),title:loc.title,version:loc.version_id,section:selection.section||0,
      block_no:selection.block_no,paragraph_id:selection.paragraph_id||null,start:selection.start,end:selection.end,question};
    output.textContent='正在结合原文解释…';get('contextSubmit').disabled=true;
    try{
      const answer=await request(API+'/insights/explain',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
      const saved=await LinguaWordbook.rememberAnswer(word,answer).then(()=>true,()=>false);
      if(serial!==generation)return;
      const body=document.createElement('div');
      body.className='markdown-body';
      body.dir='auto';
      body.innerHTML=renderMarkdown(answer.answer);
      output.replaceChildren(body);
      if(!saved)output.append(node('small','回答已保留，生词同步失败。'));
      for(const [i,cite] of (answer.citations||[]).entries()){
        const row=node('blockquote',cite.text||'');
        row.append(button('查看依据 '+(i+1),()=>{const target={...loc,...cite,version_id:cite.version_id||loc.version_id};close();LinguaReader.open(target);}));
        output.append(row);
      }
    }catch(error){if(serial===generation)output.textContent=error.message;}
    finally{if(serial===generation)get('contextSubmit').disabled=false;}
  };
})();
