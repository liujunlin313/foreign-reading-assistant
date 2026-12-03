(() => {
  'use strict';
  const get = id => document.getElementById(id);
  const language = get('catalogLanguage'), source = get('catalogSource'), level = get('catalogLevel');
  const topic = get('catalogTopic');
  const rows = get('catalogRows'), message = get('catalogMessage');
  const previous = get('catalogPrev'), next = get('catalogNext');
  const pageSize = 5;
  let offset = 0, serial = 0;

  function options(select, first, values) {
    const selected = select.value;
    select.replaceChildren(new Option(first,''), ...values.map(([value,label]) => new Option(label, value)));
    if ([...select.options].some(option => option.value === selected)) select.value = selected;
  }

  function render(item, names) {
    const row = document.createElement('article');
    row.className = 'find-hit';
    const copy = document.createElement('div'), title = document.createElement('strong');
    title.textContent = item.title; title.dir = 'auto'; title.lang = item.language;
    const meta = document.createElement('p');
    meta.textContent = [names.get(item.language), item.topic_name, item.source_name, item.published_at?.slice(0,10),
      item.difficulty_level && '难度 ' + item.difficulty_level + '/5'].filter(Boolean).join(' · ');
    const summary = document.createElement('p');
    summary.lang = item.language; summary.dir = 'auto'; summary.textContent = item.summary;
    copy.append(title, meta, summary);
    const read = document.createElement('button');
    read.type = 'button'; read.className = 'soft'; read.textContent = '阅读';
    read.setAttribute('aria-label', '阅读 ' + item.title);
    read.onclick = () => LinguaReader.open({kind:'article', id:item.id, language:item.language, source_url:item.source_url});
    const save = document.createElement('button');
    save.type = 'button'; save.className = 'soft'; save.textContent = '收藏';
    save.setAttribute('aria-label', '收藏 ' + item.title);
    save.onclick = () => window.LinguaShelf.save(item);
    const actions = document.createElement('div');
    actions.className = 'catalog-actions'; actions.append(read, save);
    row.append(copy, actions);
    return row;
  }

  async function load() {
    const requestId = ++serial;
    const params = new URLSearchParams({offset,limit:pageSize});
    const filters = {language:language.value, provider:source.value, topic:topic.value, difficulty:level.value, q:get('catalogQuery').value.trim()};
    for (const [key,value] of Object.entries(filters)) if (value) params.set(key,value);
    previous.disabled = next.disabled = true;
    message.textContent = '正在读取公共书架…';
    try {
      const data = await request(API + '/catalog?' + params);
      if (requestId !== serial) return;
      const names = new Map(data.languages.map(item => [item.code,item.name]));
      if (!offset && data.items.length) window.LinguaDesk.featureArticle(data.items[0], names.get(data.items[0].language));
      options(language, '全部语种', [...names]);
      options(topic, '全部主题', data.topics.map(item => [item.id,item.name]));
      options(source, '全部刊源', data.sources.map(item => [item.id,item.name]));
      rows.replaceChildren(...data.items.map(item => render(item,names)));
      get('catalogTotal').textContent = data.total + ' 篇';
      message.textContent = data.total ? (offset + 1) + '–' + (offset + data.items.length) + ' / ' + data.total :
        (Object.values(filters).some(Boolean) ? '没有匹配的文章，可更换语种或清除筛选。' : '公共书架还没有文章。');
      previous.disabled = offset === 0;
      next.disabled = offset + data.items.length >= data.total;
    } catch (error) {
      if (requestId !== serial) return;
      rows.replaceChildren(); get('catalogTotal').textContent = '';
      message.textContent = '读取失败：' + error.message;
    }
  }
  const reset = () => { offset = 0; void load(); };
  get('catalogForm').onsubmit = event => { event.preventDefault(); reset(); };
  for (const select of [language,source,topic,level]) select.onchange = reset;
  previous.onclick = () => { offset = Math.max(0,offset-pageSize); void load(); };
  next.onclick = () => { offset += pageSize; void load(); };
  void load();
})();
