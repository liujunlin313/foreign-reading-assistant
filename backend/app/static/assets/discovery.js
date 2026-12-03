(() => {
  'use strict';
  const get = id => document.getElementById(id);
  const onlineButton = get('onlineSearch');
  let revision = 0, filters = {}, currentLanguage = 'en';
  function button(text, run, className='soft') {
    const b=document.createElement('button'); b.type='button'; b.className=className;
    b.textContent=text; b.onclick=run; return b;
  }
  function row(title, detail) {
    const card = document.createElement('article'); card.className='material-row';
    const head = document.createElement('strong'); head.textContent=title; head.dir='auto';
    const meta = document.createElement('p'); meta.textContent=detail; meta.className='find-feedback'; meta.dir='auto';
    card.append(head,meta); return card;
  }
  async function acquire(item, btn, status, serial) {
    if (!LinguaAccount.user) { LinguaAccount.show(); return; }
    btn.disabled=true; status.textContent='正在获取正文…';
    try {
      const saved=await request(API+'/editions/acquire',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({source:item.source,language:item.language,id:item.id})});
      if (!saved.article_id) throw Error('刊源没有返回可读正文');
      if (serial !== revision) return;
      const target={kind:'article',id:saved.article_id,language:item.language,source_url:item.url,source_name:item.source_name};
      status.textContent='已存入本机'; btn.textContent='打开阅读'; btn.onclick=()=>LinguaReader.open(target);
      void loadArticles(); await LinguaReader.open(target);
    } catch (error) {
      if (serial===revision) { status.textContent='获取失败：'+error.message; btn.textContent='重试获取'; }
    } finally { btn.disabled=false; }
  }
  async function online() {
    const serial=revision;
    onlineButton.disabled=true;
    get('onlineHits').replaceChildren(); get('onlineStatus').textContent='正在查询可用刊源…';
    try {
      const catalogue=await request(API+'/editions/languages');
      if (serial!==revision) return;
      const sources=catalogue.sources.filter(s=>s.languages.includes(currentLanguage));
      if (!sources.length) throw Error('当前语种暂无在线刊源');
      const result=await Promise.allSettled(sources.map(async source=>{
        const params=new URLSearchParams({q:filters.q,language:currentLanguage,source:source.id,limit:4});
        const data=await request(API+'/editions/search?'+params);
        return data.items.map(item=>({...item,source:source.id,source_name:item.source_name||source.name,language:item.language||currentLanguage}));
      }));
      if (serial!==revision) return;
      const ok=result.filter(r=>r.status==='fulfilled');
      if (!ok.length) throw Error('所有刊源均未响应，请稍后重试');
      const items=ok.flatMap(r=>r.value), unique=new Map(items.map(i=>[i.source+':'+i.id,i]));
      const failures=result.length-ok.length;
      get('onlineStatus').textContent=(unique.size?'在线结果 · '+unique.size+' 篇':'没有找到匹配外刊。')
        +(failures?' · '+failures+' 个刊源暂不可用':'');
      for (const item of unique.values()) {
        const card=row(item.title,[item.source_name,item.published_at?.slice(0,10)].filter(Boolean).join(' · '));
        const state=document.createElement('span'); state.className='find-feedback'; state.setAttribute('role','status');
        const fetchButton=button('获取并阅读',()=>acquire(item,fetchButton,state,serial)); card.append(fetchButton,state);
        if (/^https?:\/\//i.test(item.url||'')) {
          const source=document.createElement('a'); source.href=item.url; source.target='_blank'; source.rel='noopener noreferrer';
          source.textContent=' 来源原文'; card.append(source);
        }
        get('onlineHits').append(card);
      }
    } catch(error) { if(serial===revision)get('onlineStatus').textContent='在线检索失败：'+error.message; }
    finally { if(serial===revision)onlineButton.disabled=false; }
  }
  async function update(event) {
    const serial=++revision; filters=event.detail;
    const active=Boolean(filters.q) && !filters.topic;
    get('discoveryGroup').hidden=!active; onlineButton.disabled=false;
    get('onlineHits').replaceChildren(); get('localHits').replaceChildren();
    get('onlineStatus').textContent=get('localStatus').textContent='';
    if (!active) return;
    currentLanguage=filters.language || 'en';
    const label=[...get('catalogLanguage').options].find(o=>o.value===currentLanguage)?.text || '英语';
    onlineButton.textContent='联网查找'+label+'外刊';
    if (!LinguaAccount.user) return;
    const params=new URLSearchParams({q:filters.q,limit:5});
    if(filters.language)params.set('language',filters.language);
    if(filters.difficulty){params.set('difficulty_min',filters.difficulty);params.set('difficulty_max',filters.difficulty);}
    try {
      const result=await request(API+'/articles/search?'+params);
      if(serial!==revision)return;
      const matches=result.articles.filter(item=>item.paragraphs?.length);
      if(matches.length)get('localStatus').textContent='正文匹配';
      for(const item of matches) {
        const card=row(item.title,item.paragraphs[0].slice(0,110));
        card.append(button('阅读',()=>LinguaReader.open({kind:'article', ...item}))); get('localHits').append(card);
      }
    }catch(error){if(serial===revision)get('localStatus').textContent='正文检索失败：'+error.message;}
  }
  document.addEventListener('desk:search',update);
  onlineButton.onclick=online;
})();
