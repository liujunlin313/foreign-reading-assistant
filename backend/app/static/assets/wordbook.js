/* 连接正文选区、词卡、生词本和原句跳转，保留词形及出处。 */
(() => {
  "use strict";
  const body = document.querySelector("#readerContent");
  const readerModal = document.querySelector("#readerModal");
  const wordButton = document.querySelector("#saveWordBtn");
  const api = "/api/v1";
  let active = null, picked = null;
  const langNames=new Intl.DisplayNames(["zh-CN"],{type:"language"});
  const langName=code=>code?langNames.of(code):"未标注";
  let selectionTimer;
  let selectionRequest = 0;
  let supplementRequest;

  function element(tag, label = "", className = "") {
    const node = document.createElement(tag);
    node.textContent = label;
    if (className) node.className = className;
    return node;
  }
  function action(label, fn) {
    const button = element("button", label, "study-button");
    button.type = "button";
    button.onclick = fn;
    return button;
  }
  async function json(path, method = "GET", payload, signal) {
    const headers = {"Content-Type":"application/json"};
    if (window.LinguaAccount?.user) headers["X-Lingua-User"] = LinguaAccount.user.id;
    const result = await fetch(api + path, {method, headers, signal,
      body: payload ? JSON.stringify(payload) : undefined});
    if (!result.ok) {
      const error = await result.json().catch(() => ({}));
      throw new Error(typeof error.detail === "string" ? error.detail : "请求未完成，请重试");
    }
    return result.status === 204 ? null : result.json();
  }
  const card = element("aside", "", "word-card");
  card.hidden = true;
  card.setAttribute("aria-label", "选词释义");
  document.querySelector(".reader").append(card);
  const header = element("div", "", "study-row");
  const termLabel = element("strong");
  const dismiss = action("×", () => { closeCard(); window.getSelection()?.removeAllRanges(); });
  dismiss.classList.add("word-dismiss");
  dismiss.setAttribute("aria-label","关闭词卡");
  dismiss.title="关闭词卡";
  header.append(termLabel, dismiss);
  const choices=element("select");
  choices.setAttribute("aria-label","查词范围");
  const choiceLabel=element("details","","word-choice");
  choiceLabel.append(element("summary","其他查词范围"),choices);
  const gloss = element("p","","word-gloss");
  gloss.setAttribute("role", "status");
  const fullForm = element("p", "", "word-full-form");
  fullForm.lang = "en";
  const english = element("p", "", "word-english");
  english.lang = "en";
  const initials = element("details", "", "word-initials");
  const credit = element("small");
  const buttons = element("div", "", "study-actions");
  const save = action("加入生词本", async () => {
    if (!LinguaAccount.user) { LinguaAccount.show(); return; }
    if (active) { active.deferPronoun=false; await remember(active); }
  });
  async function persist(word) {
    if (word.actor !== LinguaAccount.user?.id) throw Error('账号已切换');
    const {actor, loggedMeaning, savedGloss, ...payload} = word;
    try {
      if (!navigator.onLine) throw new TypeError('offline');
      const saved = await json('/vocabulary/passages','POST',payload);
      if (saved.inactive) return '已移出';
      document.dispatchEvent(new Event('wordbook:changed'));
      return '已记入生词本';
    } catch (error) {
      if (!(error instanceof TypeError) || actor !== LinguaAccount.user?.id) throw error;
      await LinguaOffline.queueWord(payload);
      return '已记在本机，联网后同步';
    }
  }
  async function remember(word) {
    if (!word.actor) return;
    if (active === word) { save.disabled=true; save.textContent='正在记入…'; }
    try {
      const label = await persist(word);
      if (active === word) save.textContent = label;
    } catch {
      if (active === word) { save.disabled=false; save.textContent='重试记入生词本'; }
    }
  }
  const other = element("div");
  const frequency = action("查看词频与上下文", async () => {
    if (!active) return;
    if (!LinguaAccount.user) { LinguaAccount.show(); return; }
    const word = active;
    const params = new URLSearchParams({kind:word.kind, id:word.id, version:word.version_id, term:word.lemma||word.term, match:word.lemma?"lemma":"literal", limit:10});
    try {
      const data = await json("/analysis/contexts?" + params);
      if (active !== word) return;
      other.replaceChildren(element("strong", "全文出现 " + data.frequency + " 次"));
      for (const hit of data.matches || []) {
        const snippet = String(hit.text ?? "").trim();
        other.append(action(snippet.length > 100 ? snippet.slice(0,100)+"…" : snippet, async () => {
          try {
            await jump({...word, ...hit, paragraph_id:hit.paragraph_id ?? null}, hit.surface||word.term);
          } catch (error) { other.textContent = error.message; }
        }));
      }
    } catch (error) { if (active === word) other.textContent = error.message; }
  });
  const networkLookup=action("联网补查",async()=>{
    const word=active;if(!word)return;
    networkLookup.disabled=true;
    try{
      const item=await json("/dictionary?"+new URLSearchParams({term:word.lemma||word.term,language:word.language}));
      if(word===active){word.definition=item.definition;word.definition_language=item.definition_language;showDefinition(item);}
    }catch(error){if(word===active)gloss.textContent=error.message;}
    finally{networkLookup.disabled=false;}
  });
  buttons.append(save, frequency, networkLookup, action("朗读本句",()=>{
    const word=active || picked;
    if(word) document.dispatchEvent(new CustomEvent("reader:speak-sentence",{detail:word}));
  }), action("解析本句",()=>{
    const word=active || picked;
    if (!word) return;
    closeCard();
    document.dispatchEvent(new CustomEvent("reader:analyze-sentence",{detail:word}));
  }), action("结合原文解释",()=>document.dispatchEvent(new Event("lingua:explain-selection"))));
  card.append(header, gloss, fullForm, english, initials, credit, choiceLabel, buttons, other);

  function finishLookup() {
    if (active?.deferPronoun && active.actor === LinguaAccount.user?.id) {
      active.deferPronoun=false;
      void remember(active);
    }
  }
  function closeCard() {
    finishLookup();
    clearTimeout(selectionTimer);
    supplementRequest?.abort();
    picked=null;active=null; ++selectionRequest; card.hidden = true;
  }
  function getSelectionData() {
    const loc = window.LinguaReader?.location();
    const selection = window.getSelection();
    if (!loc || !selection?.rangeCount || selection.isCollapsed || !readerModal.classList.contains("open")) return null;
    const range = selection.getRangeAt(0);
    const node = range.startContainer.nodeType === Node.ELEMENT_NODE ? range.startContainer : range.startContainer.parentElement;
    const block = node.closest("[data-block-no], [data-paragraph-id]");
    if (!block || !body.contains(block) || !block.contains(range.endContainer)) return null;
    const prefix = document.createRange();
    prefix.selectNodeContents(block);
    prefix.setEnd(range.startContainer, range.startOffset);
    const raw = range.toString();
    const term = raw.trim();
    if (term.length > 100 || (!/^[\p{L}][\p{L}\p{M}\d]*(?:[ ’'-][\p{L}\p{M}\d]+)*$/u.test(term) &&
        !/^(?:[A-Z]\.){2,8}$/.test(term))) return null;
    const start = Array.from(prefix.toString() + raw.slice(0, raw.indexOf(term))).length;
    return {kind:loc.kind, id:String(loc.id), version_id:loc.version_id, title:loc.title,
      language:loc.language||'en',section:Number(loc.section ?? 0), block_no:Number(block.dataset.blockNo), paragraph_id:block.dataset.paragraphId || null,
      start, end:start+Array.from(term).length, term, text:block.textContent};
  }
  function showDefinition(entry){
    const lang=entry.term_language||active.language;
    const definition = entry.gloss_zh || entry.definition || entry.detail_en || null;
    const changed = active.savedGloss !== definition;
    active.definition = definition;
    active.definition_language = entry.gloss_zh ? 'zh' : entry.definition_language || null;
    if (changed && !LinguaWordIntent.referenceWord(active.term) && active.actor) {
      active.savedGloss = definition;
      void remember(active);
    }
    const zh = entry.gloss_zh || (entry.definition_language === 'zh' ? entry.definition : '');
    const en = entry.detail_en || (entry.definition_language === 'en' ? entry.definition : '');
    gloss.lang='zh-CN';
    gloss.textContent = zh || (entry.acronym && !entry.full_form ? '这段原文没有给出可确认的全称。' :
      en ? '暂无中文释义。' : '暂未查到释义，可先收藏原句。');
    fullForm.textContent=entry.full_form || '';
    fullForm.hidden=!fullForm.textContent;
    english.textContent=en && en !== entry.full_form ? en : '';
    english.hidden=!english.textContent;
    initials.replaceChildren();
    initials.hidden=!entry.components?.length;
    if(!initials.hidden){
      const pairs=element('dl');
      for(const part of entry.components){
        const pair=element('div');
        pair.append(element('dt',part.letter),element('dd',part.word));
        pairs.append(pair);
      }
      pairs.lang='en';
      initials.append(element('summary','字母拆解'),pairs);
    }
    credit.textContent=[langName(lang)+'词条',entry.source].filter(Boolean).join(' · ');
    if(entry.source_url && /^https?:\/\//i.test(entry.source_url)){
      const link=element('a','词典来源');link.href=entry.source_url;link.target='_blank';link.rel='noopener noreferrer';
      credit.append(' · ',link);
    }
    networkLookup.hidden=Boolean(entry.definition || entry.acronym)||!navigator.onLine;
    const meaning = [gloss.textContent, fullForm.textContent, english.textContent].filter(Boolean).join('\n');
    if (active.loggedMeaning !== meaning) {
      active.loggedMeaning = meaning;
      window.LinguaVisits?.word(active, meaning);
    }
  }
  function resetDetails(){
    for(const node of [english,fullForm,initials,choiceLabel])node.hidden=true;
    initials.open=false;choiceLabel.open=false;
  }
  function suggested(row, word){
    const exact=row.start===word.start && row.end===word.end;
    if(row.kind==='acronym' && row.full_form)return 6;
    if(exact && /\s/.test(word.term) && row.definition)return 5;
    if(row.definition && row.kind==='phrase')return 4;
    if(row.definition && row.kind==='subword' && !exact)return 3;
    if(row.definition)return 2;
    return row.kind==='acronym'?1:0;
  }
  async function supplement(word, row, result){
    if (!LinguaAccount.user) return;
    if(!result?.can_supplement || (row.gloss_zh && row.detail_en) || (row.acronym && !row.full_form))return;
    const controller = new AbortController();
    supplementRequest = controller;
    if (!row.gloss_zh) gloss.textContent='正在补充中文释义…';
    try{
      const item=await json('/dictionary/selection/bilingual','POST',{
        text:word.text,language:word.language,start:word.start,end:word.end,lemma:word.lemma
      },controller.signal);
      if(active!==word || controller.signal.aborted)return;
      Object.assign(row,item);
      word.definition=row.definition||null;
      word.definition_language=row.definition_language||null;
      showDefinition(row);
    }catch{
      if(active===word && !controller.signal.aborted)showDefinition(row);
    }
  }
  function displayOptions(word,result){
    const rows=result?.options?.length?result.options:[{start:word.start,end:word.end,surface:word.term,kind:'selected',term_language:word.language}];
    rows.sort((a,b)=>suggested(b,word)-suggested(a,word) || (b.end-b.start)-(a.end-a.start));
    choices.replaceChildren(...rows.map((item,i)=>{
      const label=item.lemma && item.lemma.toLowerCase()!==item.surface.toLowerCase()?item.surface+' → '+item.lemma:item.surface;
      return new Option(label,i);
    }));
    choiceLabel.hidden=rows.length<2;
    choices.selectedIndex=0;
    function choose(){
      supplementRequest?.abort();initials.open=false;
      const row=rows[choices.selectedIndex];
      finishLookup();
      active={...word,event_id:LinguaBookmarks.uuid(),actor:LinguaAccount.user?.id,
        deferPronoun:LinguaWordIntent.referenceWord(row.surface),
        term:row.surface,start:row.start,end:row.end,lemma:row.lemma||null,
        definition:row.definition||null,definition_language:row.definition_language||null};
      termLabel.textContent=row.surface;termLabel.lang=word.language;termLabel.dir='auto';
      other.replaceChildren();save.disabled=false;save.textContent='加入生词本';
      frequency.disabled=!navigator.onLine;
      showDefinition(row);
      if(!row.acronym&&!row.definition&&!result?.coverage?.local){
        gloss.textContent=navigator.onLine?'该语种可用在线词典查询，也可收藏原句。':'此材料未保存该词条的离线释义，可先收藏原句。';
      }
      if (row.lemma) void supplement(active,row,result);
    }
    choices.onchange=choose;choose();
  }
  async function showLookup(force){
    const word=getSelectionData();
    if(!word){
      if(force&&!active)document.querySelector('#readerStatus').textContent='请先划选一个词或短语。';
      return;
    }
    if(picked&&['id','version_id','section','block_no','start','end'].every(k=>picked[k]===word[k]))return;
    finishLookup();
    picked=word;active=null;
    const serial=++selectionRequest;
    supplementRequest?.abort();
    termLabel.textContent=word.term;gloss.textContent='正在查询…';credit.replaceChildren();other.replaceChildren();resetDetails();
    card.hidden=false;save.disabled=true;networkLookup.hidden=true;
    try{
      let data;
      if(navigator.onLine){
        try{data=await json('/dictionary/selection','POST',{language:word.language,text:word.text,start:word.start,end:word.end});}
        catch(error){if(!(error instanceof TypeError))throw error;}
      }
      if(!data)data=await LinguaOffline.selection(word);
      if(serial===selectionRequest)displayOptions(word,data);
    }catch(error){
      if(serial!==selectionRequest)return;
      displayOptions(word,null);gloss.textContent=error.message;
    }
  }
  document.addEventListener("selectionchange", () => {
    clearTimeout(selectionTimer);
    selectionTimer = setTimeout(() => showLookup(false), 220);
  });
  // Wait for the native selection gesture to finish. A capture-phase dismissal
  // would discard a word before the assistant or an annotation button used it.
  let touchStart;
  document.addEventListener("pointerdown", event => {
    touchStart = event.pointerType === "touch" ? {visible:!card.hidden, request:selectionRequest} : null;
  }, {passive:true});
  document.addEventListener("click", event => {
    if (card.hidden || card.contains(event.target) ||
        event.target.closest("button, a, input, textarea, select, label, summary, dialog, [contenteditable=true], [role=separator]")) return;
    if (touchStart && (!touchStart.visible || touchStart.request !== selectionRequest)) return;
    const current=getSelectionData();
    if (current && (!picked || ['id','version_id','section','block_no','start','end'].some(k=>current[k]!==picked[k]))) return;
    closeCard();
    if(current)window.getSelection()?.removeAllRanges();
  });
  wordButton.textContent = "划词查义";
  wordButton.onclick = () => showLookup(true);
  wordButton.onpointerdown = event => event.preventDefault();
  function askedTarget(question, picked, loc) {
    const actor = LinguaAccount.user?.id;
    if (picked?.deferPronoun && LinguaWordIntent.referenceQuestion(question)) {
      picked.deferPronoun=false;
      return null;
    }
    const term = LinguaWordIntent.target(question, picked?.term);
    if (!actor || !term) return null;
    if (picked?.term?.toLocaleLowerCase() === term.toLocaleLowerCase() && picked.actor === actor) {
      if(picked.deferPronoun) { picked.deferPronoun=false; void remember(picked); }
      return {...picked};
    }
    const base = {actor, term, language:loc?.language || 'en', event_id:LinguaBookmarks.uuid()};
    if (!loc) return base;
    const escaped = term.replace(/[.*+?^$\x7b\x7d()|[\]\\]/g, '\\$&');
    const pattern = /^(ja|zh)(-|$)/.test(base.language) ? escaped :
      '(?<![\\p{L}\\p{N}])' + escaped + '(?![\\p{L}\\p{N}])';
    const matcher = new RegExp(pattern, 'iu');
    const blocks = [...body.querySelectorAll('p[data-block-no]')];
    const index = Math.max(0, blocks.findIndex(p => Number(p.dataset.blockNo) === loc.block_no));
    for (const block of [...blocks.slice(index), ...blocks.slice(0,index)]) {
      const text = block.textContent, match = matcher.exec(text);
      if (!match) continue;
      const start = Array.from(text.slice(0, match.index)).length;
      return {...base, kind:loc.kind, id:String(loc.id), version_id:loc.version_id, title:loc.title,
        section:loc.section || 0, block_no:Number(block.dataset.blockNo), paragraph_id:block.dataset.paragraphId || null,
        text, term:match[0], start, end:start+Array.from(match[0]).length};
    }
    return base;
  }
  async function rememberAnswer(word, result) {
    if (!word || word.actor !== LinguaAccount.user?.id || !result?.answer ||
        ['source_only','recommendation'].includes(result.mode) || ['failed','needs_input'].includes(result.status)) return;
    const answer = result.mode === 'agent' ? result.answer.split('\n---\n任务状态：')[0] : result.answer;
    const definition = Array.from(answer.trim()).slice(0,2400).join('');
    if (!definition) return;
    const payload = {...word, definition, definition_language:/[\u3400-\u9fff]/.test(definition) ? 'zh' : 'en'};
    if (word.kind) await persist({...payload,ai_definition:definition});
    else {
      await json('/vocabulary/asked','POST',payload);
      document.dispatchEvent(new Event('wordbook:changed'));
    }
  }
  window.LinguaWordbook={selection:()=>active,jump,askedTarget,rememberAnswer,dismiss:()=>{
    if (card.hidden) return false;
    dismiss.click();
    return true;
  }};
  window.addEventListener('pagehide',()=>{
    if(active?.deferPronoun && active.actor === LinguaAccount.user?.id)
      void LinguaOffline.queueWord({...active}).catch(()=>{});
  });
  document.addEventListener("reader:opened", closeCard);
  document.addEventListener("reader:closed", closeCard);

  const dialog = element("dialog", "", "study-dialog");
  dialog.setAttribute("aria-label", "生词本");
  const toolbar = element("header", "", "study-row");
  toolbar.append(element("h2","生词本"), action("关闭", () => dialog.close()));
  const list = element("div", "", "study-list");
  dialog.append(toolbar, list);
  document.body.append(dialog);
  const launcher = action("生词本", () => {
    if (!LinguaAccount.user) { LinguaAccount.show(); return; }
    dialog.showModal(); refresh();
  });
  document.querySelector(".topbar").append(launcher);

  async function jump(loc, term) {
    const opened=await window.LinguaReader.open(loc);
    if (!opened || (loc.version_id && opened.version_id!==loc.version_id)) throw Error("原文版本不可用");
    if (loc.start == null || loc.end == null) return;
    const block = [...body.querySelectorAll("[data-block-no], [data-paragraph-id]")].find(p =>
      loc.paragraph_id ? p.dataset.paragraphId === loc.paragraph_id : Number(p.dataset.blockNo) === loc.block_no);
    const source = Array.from(block?.textContent || "");
    if (!block || source.slice(loc.start,loc.end).join("").toLowerCase() !== term.toLowerCase()) {
      throw new Error("当前正文与已保存的选区不一致，请查看收藏的原句。");
    }
    const utfStart = source.slice(0,loc.start).join("").length;
    const utfEnd = source.slice(0,loc.end).join("").length;
    const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
    const range = document.createRange();
    let offset = 0, started = false;
    while (walker.nextNode()) {
      const n = walker.currentNode, next = offset + n.length;
      if (!started && utfStart < next) { range.setStart(n,utfStart-offset); started = true; }
      if (started && utfEnd <= next) { range.setEnd(n,utfEnd-offset); break; }
      offset = next;
    }
    if (window.CSS?.highlights && window.Highlight) {
      CSS.highlights.set("word-origin", new Highlight(range));
    } else {
      window.getSelection().removeAllRanges(); window.getSelection().addRange(range);
    }
    block.scrollIntoView({block:"center"});
  }

  async function refresh() {
    list.textContent = "正在读取…";
    try {
      const words = await json("/vocabulary");
      list.replaceChildren();
      if (!words.length) list.append(element("p","阅读时划词，或向助手问词义，生词会自动记在这里。"));
      else list.append(action("复习今天的生词",()=>{dialog.close();document.getElementById('openReviews').click();}));
      for (const word of words) {
        const row = element("section","","word-entry");
        const head = element("div","","study-row");
        head.append(element("strong",word.term));
        if (word.language) head.append(element("small", [langName(word.language)+"词条",word.definition_language?langName(word.definition_language)+"释义":""].filter(Boolean).join(" · ")));
        const mastery = element("select");
        mastery.setAttribute("aria-label",word.term+" 掌握度");
        ["新词","初识","学习中","较熟悉","熟悉","已掌握"].forEach((label,i) => mastery.add(new Option(label,i)));
        mastery.value = word.mastery_level;
        const status = element("small"); status.setAttribute("role","status");
        mastery.onchange = async () => {
          try {
            const saved = await json("/vocabulary/"+word.id,"PATCH",{mastery_level:Number(mastery.value)});
            word.mastery_level = saved.mastery_level; status.textContent = "掌握度已保存";
            if(saved.status==="mastered") { document.dispatchEvent(new Event('wordbook:changed')); await refresh(); }
          } catch(error) { mastery.value = word.mastery_level; status.textContent = error.message; }
        };
        head.append(mastery);
        const controls = element("div","","study-actions"), origins = element("div");
        controls.append(action("查看原句", async () => {
          try {
            const rows = await json("/vocabulary/"+word.id+"/sources");
            origins.replaceChildren();
            for (const origin of rows) {
              const excerpt = element("blockquote", origin.context);
              if(origin.ai_definition)excerpt.append(element("p","原句释义 · "+origin.ai_definition));
              excerpt.append(action("回到《"+origin.title+"》",async () => {
                dialog.close();
                try { await jump(origin,origin.surface||word.term); }
                catch(error) { dialog.showModal(); status.textContent = error.message; }
              }));
              origins.append(excerpt);
            }
            if (!rows.length) origins.textContent = "暂无来源记录";
          } catch(error) {status.textContent=error.message;}
        }));
        const remove = action("×",async () => {
          try {
            await json("/vocabulary/"+word.id,"DELETE");
            document.dispatchEvent(new Event('wordbook:changed')); await refresh();
          } catch(error) { status.textContent=error.message; }
        });
        remove.setAttribute('aria-label','从生词本移除 '+word.term);
        remove.title='移出生词本'; head.append(remove);
        const next = word.next_review_at ? new Date(word.next_review_at) : null;
        const when = next && next > new Date() ? next.toLocaleDateString()+' 复习' : '今天可复习';
        row.append(head,element('small','查词 '+word.lookup_count+' 次 · '+when),
          element("p",word.base_definition || "尚无基础释义"), controls,status,origins);
        list.append(row);
      }
    } catch(error) { list.textContent=error.message; }
  }
})();
