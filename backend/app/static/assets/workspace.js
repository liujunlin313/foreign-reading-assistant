/* Shared shell for the shelf, the open document and its assistant. */
const desk = document.querySelector('.reading-app');
const element = id => document.getElementById(id);
const compactDesk = matchMedia('(max-width:940px)');

function switchPane(name) {
  desk.dataset.pane = name;
  for (const tab of document.querySelectorAll('.pane-switch button')) {
    tab.setAttribute('aria-pressed', String(tab.dataset.view === name));
  }
  document.dispatchEvent(new Event('desk:view'));
}
for (const tab of document.querySelectorAll('.pane-switch button')) tab.onclick = () => switchPane(tab.dataset.view);
function browseShelf() {
  switchPane('shelf');
  element('catalogQuery').focus({preventScroll:true});
}
element('browseShelf').onclick = browseShelf;

function importDialog() {
  if (!window.LinguaAccount?.user) return window.LinguaAccount?.show();
  element('importStatus').textContent = '';
  element('importDialog').showModal();
  element('title').focus();
}
element('openImport').onclick = element('importFromHome').onclick = importDialog;
async function completeImport(item) {
  element('importDialog').close();
  await loadArticles();
  await LinguaReader.open({kind:'article', id:item.id || item.article_id});
}

const LinguaLevels = {
  general: ['入门','基础','进阶','提高','挑战'],
  english: ['基础阅读','四级参考 (CET-4)','六级参考 (CET-6)','专四参考 (TEM-4)','专八参考 (TEM-8)'],
  label(value, language) {
    const labels = language === 'en' ? this.english : this.general;
    return labels[Number(value)-1] || '难度待评估';
  },
  update(select, language, includeAll=true) {
    const previous = select.value || (includeAll ? '' : '3');
    const labels = language === 'en' ? this.english : this.general;
    select.replaceChildren(...(includeAll ? [new Option('全部难度','')] : []),
      ...labels.map((name,i)=>new Option(name,i+1)));
    if (!language && includeAll) {
      const group = document.createElement('optgroup');
      group.label = '按英语考试参考筛选';
      group.append(...this.english.slice(1).map((name,i)=>new Option(name,'en:'+(i+2))));
      select.append(group);
    }
    if ([...select.options].some(o=>o.value===previous)) select.value=previous;
  }
};

let personalRequest = 0;
async function loadArticles() {
  const serial = ++personalRequest;
  const box = element('articles');
  if (!window.LinguaAccount?.user) { box.textContent = '登录后可查看你的收藏和导入。'; return; }
  try {
    const [articles, shelf] = await Promise.all([request(API+'/articles'), request(API+'/shelf')]);
    if (serial !== personalRequest) return;
    const items = new Map();
    for (const entry of shelf.items) items.set(entry.kind + ':' + entry.id,entry);
    for (const article of articles) items.set('article:' + article.id,{...article,kind:'article'});
    box.replaceChildren();
    for (const row of items.values()) {
      const link = document.createElement('button');
      link.type = 'button'; link.className = 'rail-link'; link.textContent = row.title;
      link.lang = row.language || 'und'; link.dir = 'auto';
      link.onclick = () => LinguaReader.open({kind:row.kind,id:row.id,language:row.language});
      box.append(link);
    }
    if (!items.size) box.textContent = '还没有收藏。打开推荐材料，点「稍后读」即可加入。';
  } catch (error) { if (serial === personalRequest) box.textContent = '读取书架失败：' + error.message; }
}
document.addEventListener('shelf:changed', loadArticles);

function featureArticle(item, languageName) {
  if (!item) {
    element('featureMeta').textContent = '';
    element('featureTitle').textContent = '从书架开始阅读';
    element('featureExcerpt').textContent = '选择一本书或一篇外刊，即可在这里阅读正文。';
    element('featureRead').hidden = true;
    return;
  }
  const title = element('featureTitle'), excerpt = element('featureExcerpt');
  title.textContent = item.title; excerpt.textContent = item.summary;
  title.lang = excerpt.lang = item.language || 'und';
  element('featureMeta').textContent = [languageName, item.topic_name, item.source_name].filter(Boolean).join(' · ');
  const button = element('featureRead'); button.hidden = false;
  button.onclick = () => LinguaReader.open({kind:'article',id:item.id,language:item.language,source_url:item.source_url});
}
window.LinguaDesk = {switchPane, featureArticle};

let configured = false, busy = false;
function modelState(text, state, detail) {
  element('aiState').textContent = text;
  element('aiState').dataset.state = state;
  element('status').textContent = detail || '';
  element('sendBtn').disabled = busy;
  for (const b of document.querySelectorAll('[data-prompt]')) b.disabled = busy || !configured;
}
async function health() {
  try {
    const check = await request(API+'/system/ai-health');
    configured = Boolean(check.data.configured);
    modelState(configured ? '可提问' : '未配置', configured ? 'ready' : 'error',
      configured ? '' : '主机尚未配置 DeepSeek 密钥。仍可按英语等级查找文章。');
  } catch (error) {
    configured = false;
    modelState('服务未连接','error',error.message);
  }
}
window.addEventListener('online', health);
void health();

document.addEventListener('reader:opened', e => {
  element('selected').textContent = '正在读 · ' + e.detail.title;
  element('passagePrompts').hidden = false;
});
document.addEventListener('reader:closed', () => {
  element('selected').textContent = '选一篇材料，可结合原文提问。';
  element('passagePrompts').hidden = true;
});
async function answerWithCitations(result, position) {
  const answer = document.createElement('article');
  answer.className = 'msg bot';
  const body = document.createElement('div'); body.className = 'markdown-body';
  answer.setAttribute('aria-busy','true');
  answer.append(body);
  element('chatlog').append(answer);
  await LinguaChat.reveal(body,result.answer || '没有收到回答。', () => position.align(answer));
  if (result.mode !== 'recommendation') {
    const enlarge = document.createElement('button');
    enlarge.type = 'button'; enlarge.className = 'soft'; enlarge.textContent = '放大阅读';
    enlarge.onclick = () => openReader(answer); answer.append(enlarge);
  }
  for (const item of result.materials || []) {
    const details = document.createElement('p');
    details.className = 'muted';
    details.textContent = [item.source_name, item.word_count ? item.word_count+' 词' : ''].filter(Boolean).join(' · ');
    const read = document.createElement('button');
    read.type = 'button'; read.className = 'soft'; read.textContent = '阅读《'+item.title+'》';
    read.onclick = () => LinguaReader.open(item);
    if (details.textContent) answer.append(details);
    answer.append(read);
  }
  for (const [index, ref] of (result.citations || []).entries()) {
    const jump = document.createElement('button');
    jump.type = 'button'; jump.className = 'soft'; jump.textContent = '原文依据 ' + (index+1);
    jump.onclick = () => LinguaReader.open(ref);
    answer.append(jump);
  }
  answer.setAttribute('aria-busy','false');
  position.align(answer);
}
async function sendMessage(selection) {
  const input = element('message'), question = input.value.trim();
  if (!question || busy) return;
  if (!LinguaAccount.user) { LinguaAccount.show(); return; }
  busy = true;
  modelState('回答中','ready','正在处理你的问题…');
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), 50000);
  let position;
  try {
    const loc = window.LinguaReader?.location();
    const picked = selection || window.LinguaWordbook?.selection?.();
    const point = picked && loc && picked.kind === loc.kind && String(picked.id) === String(loc.id)
      && picked.version_id === loc.version_id ? picked : loc;
    const word = window.LinguaWordbook?.askedTarget(question, picked, loc);
    addUser(question); input.value = '';
    position = LinguaChat.trackPosition(element('chatlog'));
    const passage = point && {kind:point.kind,id:String(point.id),title:loc.title,version:point.version_id,section:point.section,
      block_no:point.block_no,paragraph_id:point.paragraph_id,start:point.start,end:point.end};
    const result = await request(API+'/assistant/ask', {
      method:'POST', headers:{'Content-Type':'application/json'}, signal:controller.signal,
      body:JSON.stringify({message:question,passage})
    });
    let status = '';
    if (result.status === 'failed') throw Error(result.answer || '模型调用失败');
    const saved = window.LinguaWordbook?.rememberAnswer(word, result).catch(() => '回答已保留，生词同步失败。');
    await answerWithCitations(result,position);
    status = await saved || '';
    if (result.mode === 'source_only') { configured = false; status = '模型未配置，已列出原文。'; }
    if (result.status === 'needs_input') status = '这项操作需要你确认。';
    modelState(configured ? '可提问' : '未配置', configured ? 'ready' : 'error', status);
  } catch (error) {
    if (!input.value) input.value = question;
    modelState('调用失败','error',controller.signal.aborted ? '等待回答超时，可以重新发送。' : error.message);
  } finally {
    busy = false;
    position?.finish();
    clearTimeout(deadline);
    element('sendBtn').disabled = false;
    for (const b of document.querySelectorAll('[data-prompt]')) b.disabled = !configured;
  }
}
element('chatForm').onsubmit = event => { event.preventDefault(); void sendMessage(); };
element('message').onkeydown = event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); void sendMessage(); }
};
for (const b of document.querySelectorAll('[data-prompt]')) {
  // The click can collapse a text selection; capture it before the button gains focus.
  let selectedOnPress = null;
  b.onpointerdown = () => { selectedOnPress = window.LinguaWordbook?.selection?.(); };
  b.onpointercancel = () => { selectedOnPress = null; };
  b.onclick = () => {
    element('message').value = b.dataset.prompt;
    void sendMessage(selectedOnPress);
    selectedOnPress = null;
  };
}
