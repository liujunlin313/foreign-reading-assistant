/* 先查本地书架，再按命中结果或读者的扩展请求发现在线候选。 */
(() => {
  'use strict';
  const get = id => document.getElementById(id);
  const more = get('onlineSearch');
  let current, lastOpen = 0;

  function button(label, click) {
    const node = document.createElement('button');
    node.type = 'button'; node.className = 'soft'; node.textContent = label; node.onclick = click;
    return node;
  }
  function row(title, detail) {
    const node = document.createElement('article'); node.className = 'material-row';
    const heading = document.createElement('strong'); heading.dir = 'auto'; heading.textContent = title;
    const meta = document.createElement('p'); meta.dir = 'auto'; meta.className = 'find-feedback'; meta.textContent = detail;
    node.append(heading, meta); return node;
  }
  function languageOf(query) {
    if (/[ぁ-ヿ]/u.test(query)) return 'ja';
    if (/[가-힣]/u.test(query)) return 'ko';
    if (/\p{Script=Han}/u.test(query)) return 'zh';
    if (/\p{Script=Cyrillic}/u.test(query)) return 'ru';
    if (/\p{Script=Arabic}/u.test(query)) return 'ar';
    if (/\b(le|les|une|des|aux|dans|noir)\b/i.test(query)) return 'fr';
    return 'en';
  }
  function languageName(code) {
    return [...get('catalogLanguage').options].find(o=>o.value===code)?.text || code;
  }
  async function lookup(url, session) {
    const ctl = new AbortController();
    const cancel = () => ctl.abort();
    session.controller.signal.addEventListener('abort', cancel, {once:true});
    if (session.controller.signal.aborted) cancel();
    const timeout = setTimeout(cancel, 35000);
    try { return await request(url,{signal:ctl.signal}); }
    finally {
      clearTimeout(timeout);
      session.controller.signal.removeEventListener('abort',cancel);
    }
  }
  const key = item => item.kind==='book' ? 'book:'+item.id : (item.url || item.source_url || 'article:'+item.id);

  async function acquire(item, action, status, session) {
    if (!LinguaAccount.user) { LinguaAccount.show(); return; }
    const selection = ++lastOpen;
    action.disabled = true; status.textContent = '正在获取正文…';
    try {
      let target;
      if (item.kind === 'book') {
        const result = await request(API+'/library/books/'+encodeURIComponent(item.id)+'/acquire',{method:'POST'});
        if (!result.book) throw Error('书库没有返回正文');
        target = {kind:'book',id:result.book.id,language:result.book.language};
      } else {
        const result = await request(API+'/editions/acquire',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({source:item.source,language:item.language,id:item.id})});
        if (!result.article_id) throw Error('刊源没有返回正文');
        target = {kind:'article',id:result.article_id,language:item.language,source_url:item.url};
      }
      if (current !== session) return;
      status.textContent = '已存入本机'; action.textContent = '打开阅读';
      action.onclick = () => LinguaReader.open(target);
      void loadArticles();
      if (selection === lastOpen) {
        await LinguaReader.open(target);
        if (current===session) document.dispatchEvent(new Event('desk:refresh-search'));
      }
    } catch (error) {
      if (current===session) { status.textContent='获取失败：'+error.message; action.textContent='重试获取'; }
    } finally { action.disabled=false; }
  }
  function showHit(item, session) {
    const card = row(item.title,[item.source_name,languageName(item.language),item.authors?.join('、'),
      item.published_at?.slice(0,10),session.filters.difficulty?'难度待获取正文后评估':''].filter(Boolean).join(' · '));
    const state = document.createElement('span'); state.setAttribute('role','status'); state.className='find-feedback';
    const action = button('获取并阅读',()=>acquire(item,action,state,session));
    card.append(action,state);
    if (/^https?:\/\//i.test(item.url || '')) {
      const link=document.createElement('a'); link.href=item.url; link.target='_blank'; link.rel='noopener noreferrer';
      link.textContent=' 来源原文'; card.append(link);
    }
    get('onlineHits').append(card);
  }
  async function online(session) {
    if (!session || current !== session || session.busy) return;
    session.busy=true; more.disabled=true;
    get('onlineHits').replaceChildren();
    const f=session.filters, lang=f.language || languageOf(f.q);
    const report=get('onlineStatus'), seen=new Set(session.localKeys);
    let hits=0;
    const failed=[];
    report.textContent='正在查找外部目录与'+languageName(lang)+'外刊…';
    async function feed(name, fetchItems) {
      try {
        const items=await fetchItems();
        if (current !== session) return;
        for (const item of items) {
          const identity=key(item);
          if (seen.has(identity)) continue;
          seen.add(identity); showHit(item,session); hits++;
        }
        if (hits) report.textContent='已有 '+hits+' 条在线候选，正在查询其余渠道…';
      } catch { if (current===session) failed.push(name); }
    }
    async function journals() {
      let catalogue;
      try { catalogue=await lookup(API+'/editions/languages',session); }
      catch { failed.push('外刊目录'); return; }
      if (current!==session) return;
      const providers=catalogue.sources.filter(s=>s.languages.includes(lang));
      await Promise.all(providers.map(source=>feed(source.name,async()=>{
        const params=new URLSearchParams({q:f.q,language:lang,source:source.id,topic:f.topic,limit:4});
        const data=await lookup(API+'/editions/search?'+params,session);
        return data.items.map(x=>({...x,kind:'article',source:source.id,source_name:x.source_name||source.name,language:x.language||lang}));
      })));
    }
    const runs=[journals()];
    if (f.q && !f.topic) runs.push(feed('Project Gutenberg',async()=>{
      const params=new URLSearchParams({q:f.q,language:f.language,limit:6});
      return (await lookup(API+'/library/discover?'+params,session)).items;
    }));
    await Promise.all(runs);
    if (current!==session) return;
    const scope = !f.language ? '外刊按'+languageName(lang)+'检索。' : '';
    report.textContent=(hits?'在线候选 '+hits+' 条。':'已响应渠道没有更多匹配材料。')+scope+
      (failed.length?'暂未响应：'+failed.join('、')+'。':'');
    more.textContent=failed.length?'重试联网查找':'＋';
    more.dataset.action=failed.length?'retry':'more';
    more.title=failed.length?'重试联网查找':'查找更多在线结果';
    more.setAttribute('aria-label',more.title);
    more.disabled=false; session.busy=false;
  }
  async function privateMatches(session) {
    const {filters:f}=session;
    if (!f.q || !LinguaAccount.user) return [];
    const params=new URLSearchParams({q:f.q,limit:8});
    if (f.language) params.set('language',f.language);
    if (f.topic) params.set('topic',f.topic);
    if (f.difficulty) { params.set('difficulty_min',f.difficulty); params.set('difficulty_max',f.difficulty); }
    try { return (await lookup(API+'/articles/search?'+params,session)).articles; }
    catch { return null; }
  }
  async function update(event) {
    current?.controller.abort();
    const {filters,local}=event.detail;
    const session={filters,controller:new AbortController(),localKeys:new Set(),busy:false};
    current=session;
    const active=Object.values(filters).some(Boolean);
    get('discoveryGroup').hidden=!active; more.hidden=true;
    get('onlineHits').replaceChildren(); get('localHits').replaceChildren();
    get('onlineStatus').textContent=get('localStatus').textContent='';
    if (!active) return;
    const [lists,personal]=await Promise.all([local,privateMatches(session)]);
    if (current !== session) return;
    const localItems=lists.flatMap(list=>list || []);
    for (const item of localItems) session.localKeys.add(key(item));
    const shown=new Set(localItems.filter(x=>x.kind!=='book').map(x=>x.id));
    const extras=(personal || []).filter(item=>!shown.has(item.id));
    if (extras.length) get('localStatus').textContent='更多本地匹配';
    for (const item of extras) {
      session.localKeys.add(key(item));
      const card=row(item.title,item.paragraphs[0]?.slice(0,110) || item.source_name || '');
      card.append(button('阅读',()=>LinguaReader.open({kind:'article', ...item})));
      get('localHits').append(card);
    }
    more.textContent='＋'; more.dataset.action='more'; more.hidden=false; more.disabled=false;
    more.title='查找更多在线结果'; more.setAttribute('aria-label',more.title);
    if (personal===null || lists.some(list=>!Array.isArray(list))) {
      get('onlineStatus').textContent='部分本地检索未完成，可手动联网查找。';
    } else if (!localItems.length && !extras.length) {
      await online(session);
    }
  }
  document.addEventListener('desk:search',update);
  more.onclick=()=>online(current);
})();
