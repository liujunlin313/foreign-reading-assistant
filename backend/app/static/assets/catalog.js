/* 渲染公共书架的筛选结果，并让读者打开或收藏指定版本。 */
(() => {
  'use strict';
  const get = id => document.getElementById(id);
  const language = get('catalogLanguage'), topic = get('catalogTopic'), level = get('catalogLevel');
  const PAGE = 4;
  let articlePage = 0, bookPage = 0, articleJob = 0, bookJob = 0;
  let languages = [];
  const filters = () => ({
    q:get('catalogQuery').value.trim(), language:language.value, difficulty:level.value, topic:topic.value
  });

  function setOptions(select, first, values) {
    const current = select.value;
    select.replaceChildren(new Option(first,''), ...values.map(([id, name]) => new Option(name,id)));
    if ([...select.options].some(o => o.value === current)) select.value = current;
  }
  function render(item, type) {
    const row = document.createElement('article'); row.className = 'material-row';
    const title = document.createElement('button'); title.type = 'button'; title.className = 'material-title';
    title.textContent = item.title; title.dir = 'auto'; title.lang = item.language || 'und';
    title.onclick = () => LinguaReader.open({kind:type, id:item.id, language:item.language, source_url:item.source_url});
    const meta = document.createElement('div'); meta.className = 'material-meta';
    const lang = [...language.options].find(o => o.value === item.language)?.text || item.language;
    const details = document.createElement('span');
    details.textContent = [lang,LinguaLevels.label(item.difficulty_level, item.language),
      type === 'book' ? (item.authors || []).join('、') : item.topic_name].filter(Boolean).join(' · ');
    const add = document.createElement('button'); add.type = 'button'; add.className = 'text-action';
    add.textContent = '收藏'; add.setAttribute('aria-label','收藏 ' + item.title);
    add.onclick = () => LinguaShelf.save({...item,kind:type});
    meta.append(details, add); row.append(title,meta); return row;
  }

  async function articles() {
    const serial = ++articleJob;
    const params = new URLSearchParams({offset:articlePage,limit:PAGE});
    for (const [key,value] of Object.entries(filters())) if (value) params.set(key,value);
    const before = get('catalogPrev'), after = get('catalogNext'), status = get('catalogMessage');
    before.disabled = after.disabled = true;
    status.textContent = '正在读取外刊…';
    try {
      const data = await request(API+'/catalog?'+params);
      if (serial !== articleJob) return;
      const names = new Map([...languages,...data.languages].map(item=>[item.code,item.name]));
      setOptions(language,'全部语种',[...names]);
      setOptions(topic,'全部主题',data.topics.map(item=>[item.id,item.name]));
      get('catalogTotal').textContent = '· ' + data.total + ' 篇';
      get('catalogRows').replaceChildren(...data.items.map(item=>render(item,'article')));
      if (!articlePage) LinguaDesk.featureArticle(data.items[0], names.get(data.items[0]?.language));
      status.textContent = data.items.length ? (articlePage+1)+'–'+(articlePage+data.items.length)+' / '+data.total : '没有匹配的外刊。';
      before.disabled = articlePage === 0; after.disabled = articlePage+data.items.length>=data.total;
      return data.items;
    } catch (error) {
      if (serial !== articleJob) return;
      get('catalogRows').replaceChildren(); get('catalogTotal').textContent = '';
      status.textContent = '读取失败：'+error.message;
      return null;
    }
  }
  async function books() {
    const serial = ++bookJob, f = filters();
    get('booksGroup').hidden = Boolean(f.topic);
    if (f.topic) return [];
    const params = new URLSearchParams({q:f.q,offset:bookPage,limit:PAGE});
    if (f.language) params.set('language', f.language);
    if (f.difficulty) { params.set('difficulty_min',f.difficulty); params.set('difficulty_max',f.difficulty); }
    const before=get('previousBooks'), after=get('nextBooks'), status=get('bookStatus');
    before.disabled = after.disabled = true; status.textContent='正在查找图书…';
    try {
      const result = await request(API+'/library/books?'+params);
      if (serial !== bookJob) return;
      get('books').replaceChildren(...result.books.map(item=>render(item,'book')));
      status.textContent = result.books.length ? '第 '+(bookPage+1)+'–'+(bookPage+result.books.length)+' 本' : '没有匹配的图书。';
      before.disabled = bookPage===0; after.disabled = result.next_offset==null;
      return result.books.map(item=>({...item,kind:'book'}));
    } catch (error) {
      if (serial === bookJob) { get('books').replaceChildren(); status.textContent='读取失败：'+error.message; }
      return null;
    }
  }
  function search() {
    articlePage=0; bookPage=0;
    const local = Promise.all([articles(), books()]);
    document.dispatchEvent(new CustomEvent('desk:search',{detail:{filters:filters(),local}}));
  }
  async function init() {
    try {
      const list = await request(API+'/editions/languages');
      languages = list.languages;
      const names = new Map([...language.options].filter(o=>o.value).map(o=>[o.value,o.text]));
      for (const item of languages) names.set(item.code,item.name);
      setOptions(language,'全部语种',[...names]);
    } catch { /* The local catalogue also supplies available language options. */ }
  }
  get('catalogForm').onsubmit=event=>{ event.preventDefault(); search(); };
  language.onchange=()=>{ LinguaLevels.update(level,language.value); search(); };
  level.onchange=()=>{
    if (level.value.startsWith('en:')) {
      const value=level.value.slice(3);
      language.value='en'; LinguaLevels.update(level,'en'); level.value=value;
    }
    search();
  };
  topic.onchange=search;
  document.addEventListener('desk:refresh-search',search);
  get('catalogPrev').onclick=()=>{ articlePage=Math.max(0,articlePage-PAGE); void articles(); };
  get('catalogNext').onclick=()=>{ articlePage+=PAGE; void articles(); };
  get('previousBooks').onclick=()=>{ bookPage=Math.max(0,bookPage-PAGE); void books(); };
  get('nextBooks').onclick=()=>{ bookPage+=PAGE; void books(); };
  LinguaLevels.update(level,'');
  void init(); search();
})();
