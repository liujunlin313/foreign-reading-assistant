(() => {
  'use strict';
  const get = id => document.getElementById(id);
  const onlineButton = get('onlineSearch');
  let revision = 0;
  let query = '';
  const languages=get('editionLanguage'),sources=get('editionSource');
  let catalogue=null;
  function updateSources(){
    const options=(catalogue?.sources||[]).filter(s=>!s.languages || s.languages.includes(languages.value));
    if(options.length)sources.replaceChildren(...options.map(s=>new Option(s.name,s.id)));
  }
  async function editions(){
    try{
      catalogue=await request(API+'/editions/languages');
      languages.replaceChildren(...catalogue.languages.map(l=>new Option(l.name,l.code)));
      languages.value='en';updateSources();
    }catch{ /* The English journal remains available through its original catalogue. */ }
  }
  function resetResults(){
    revision++;get('localHits').replaceChildren();get('onlineHits').replaceChildren();
    get('onlineStatus').textContent='';get('localStatus').textContent='';onlineButton.hidden=true;
  }
  languages.onchange=()=>{updateSources();resetResults();};sources.onchange=resetResults;
  void editions();

  function row(title, detail) {
    const card = document.createElement('div');
    card.className = 'find-hit';
    const text = document.createElement('div');
    const heading = document.createElement('strong');
    heading.textContent = title;heading.dir='auto';
    const meta = document.createElement('p');
    meta.textContent = detail || '';
    text.append(heading, meta);
    card.append(text);
    return card;
  }

  function action(text, fn) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'soft';
    button.textContent = text;
    button.onclick = fn;
    return button;
  }

  function sourceLink(url) {
    if (!/^https?:\/\//i.test(url || '')) return;
    const a = document.createElement('a');
    a.href = url;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.textContent = '来源原文';
    return a;
  }

  async function online(serial) {
    onlineButton.disabled = true;
    get('onlineHits').replaceChildren();
    get('onlineStatus').textContent = '正在查询在线刊源…';
    try {
      const params=new URLSearchParams({q:query,language:languages.value,source:sources.value});
      const data = await request(API + (catalogue?'/editions/search?':'/periodicals/search?') + params);
      if (serial !== revision) return;
      const hits = data.items || [];
      get('onlineStatus').textContent = hits.length ? '在线刊源 · ' + hits.length + ' 个结果' : '在线刊源也没有找到该主题，请尝试该语种的其他关键词。';
      if (data.scope) get('onlineStatus').textContent += ' · ' + data.scope;
      for (const item of hits) {
        const card = row(item.title, [item.source_name||item.source,item.author,item.published_at?.slice(0,10)].filter(Boolean).join(' · '));
        const link = sourceLink(item.url);
        if (link) card.firstElementChild.append(link);
        const btn = action('获取并阅读', () => acquire(item,btn,status,serial));
        const status = document.createElement('span');
        status.className = 'find-feedback';
        status.setAttribute('role','status');
        card.append(btn,status);
        get('onlineHits').append(card);
      }
    } catch (err) {
      if (serial === revision) get('onlineStatus').textContent = '在线检索失败：' + err.message;
    } finally {
      if (serial === revision) {
        onlineButton.disabled = false;
        onlineButton.textContent = '重新查询在线刊源';
      }
    }
  }

  async function acquire(item, btn, status, serial) {
    btn.disabled = true;
    status.textContent = '正在获取正文并入库…';
    try {
      const saved = await request(API + (catalogue?'/editions/acquire':'/periodicals/acquire'), {method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({id:item.id,prefer_local:true,source:item.source||sources.value,language:item.language||languages.value})});
      if (!saved.article_id) throw Error(saved.message || '刊源未返回可读正文');
      if (serial !== revision) return;
      const target = {kind:'article',id:saved.article_id,source_url:item.url,source_name:item.source_name||item.source,language:item.language||languages.value};
      status.textContent = saved.status === 'local' ? '已打开本机保存的版本' : saved.status === 'duplicate' ? '本机已有此版本' : saved.status === 'updated' ? '已保存更新版本' : '已存入本机文章库';
      btn.textContent = '打开文章';
      btn.onclick = () => LinguaReader.open(target);
      loadArticles();
      await LinguaReader.open(target);
    } catch (err) {
      if (serial !== revision) return;
      status.textContent = '获取失败：' + err.message;
      btn.textContent = '重试获取';
    } finally { btn.disabled = false; }
  }

  async function search(event) {
    event.preventDefault();
    query = get('findQuery').value.trim();
    if (!query) return;
    const serial = ++revision;
    get('localHits').replaceChildren();
    get('onlineHits').replaceChildren();
    get('onlineStatus').textContent = '';
    get('localStatus').textContent = '正在检索本机文章库…';
    onlineButton.hidden = true;
    onlineButton.textContent = '查询在线刊源';
    try {
      const found = await request(API + '/articles/search?' + new URLSearchParams({q:query,language:languages.value,limit:8}));
      if (serial !== revision) return;
      const articles = found.articles || [];
      get('localStatus').textContent = articles.length ? '本机文章库 · ' + articles.length + ' 个结果' : '本机没有找到匹配文章。';
      for (const a of articles) {
        const card = row(a.title, a.paragraphs?.[0]?.slice(0,160) || a.source_name);
        card.append(action('打开阅读', () => LinguaReader.open({kind:'article',...a})));
        get('localHits').append(card);
      }
      onlineButton.hidden = false;
      onlineButton.disabled = false;
      if (!articles.length) await online(serial);
    } catch (err) {
      if (serial !== revision) return;
      get('localStatus').textContent = '本机检索失败：' + err.message;
      onlineButton.disabled = false;
      onlineButton.hidden = false;
    }
  }

  get('findForm').onsubmit = search;
  onlineButton.onclick = () => online(revision);
})();
