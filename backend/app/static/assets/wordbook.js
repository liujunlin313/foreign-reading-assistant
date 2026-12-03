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
  async function json(path, method = "GET", payload) {
    const headers = {"Content-Type":"application/json"};
    if (window.LinguaAccount?.user) headers["X-Lingua-User"] = LinguaAccount.user.id;
    const result = await fetch(api + path, {method, headers,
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
  const dismiss = action("关闭词卡", () => { closeCard(); window.getSelection()?.removeAllRanges(); });
  header.append(termLabel, dismiss);
  const choices=element("select");
  choices.setAttribute("aria-label","查词范围");
  const choiceLabel=element("label","查词范围","word-choice");
  choiceLabel.append(choices);
  const gloss = element("p");
  gloss.setAttribute("role", "status");
  const credit = element("small");
  const buttons = element("div", "", "study-actions");
  const save = action("加入生词本", async () => {
    const word = active;
    if (!word) return;
    save.disabled = true;
    try {
      try {
        if(!navigator.onLine)throw new TypeError("offline");
        await json("/vocabulary/passages","POST",word);
        if(active===word)save.textContent="已收藏";
      } catch(error) {
        if(!(error instanceof TypeError))throw error;
        await LinguaOffline.queueWord(word);
        if(active===word)save.textContent="已在本机收藏，联网后同步";
      }
    } catch (error) {
      if (active === word) { gloss.textContent = error.message; save.disabled = false; }
    }
  });
  const other = element("div");
  const frequency = action("查看词频与上下文", async () => {
    if (!active) return;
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
  buttons.append(save, frequency, networkLookup, action("结合原文解释",()=>document.dispatchEvent(new Event("lingua:explain-selection"))));
  card.append(header, choiceLabel, gloss, credit, buttons, other);

  function closeCard() { picked=null;active=null; ++selectionRequest; card.hidden = true; }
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
    if (!/^[\p{L}\p{M}]+(?:[ ’'-][\p{L}\p{M}]+)*$/u.test(term) || term.length > 100) return null;
    const start = Array.from(prefix.toString() + raw.slice(0, raw.indexOf(term))).length;
    return {kind:loc.kind, id:String(loc.id), version_id:loc.version_id, title:loc.title,
      language:loc.language||'en',section:Number(loc.section ?? 0), block_no:Number(block.dataset.blockNo), paragraph_id:block.dataset.paragraphId || null,
      start, end:start+Array.from(term).length, term, text:block.textContent};
  }
  function showDefinition(entry){
    const lang=entry.term_language||active.language;
    gloss.textContent=entry.definition||'本地词库未收录这一选区，可收藏原句。';
    gloss.lang=entry.definition_language||'zh-CN';
    credit.textContent=[langName(lang)+'词条',entry.definition_language?langName(entry.definition_language)+'释义':'',
      entry.source||''].filter(Boolean).join(' · ');
    if(entry.source_url && /^https?:\/\//i.test(entry.source_url)){
      const link=element('a','词典来源');link.href=entry.source_url;link.target='_blank';link.rel='noopener noreferrer';
      credit.append(' · ',link);
    }
    networkLookup.hidden=Boolean(entry.definition)||!navigator.onLine;
  }
  function displayOptions(word,result){
    const rows=result?.options?.length?result.options:[{start:word.start,end:word.end,surface:word.term,kind:'selected',term_language:word.language}];
    choices.replaceChildren(...rows.map((item,i)=>{
      const label=item.lemma&&item.lemma!==item.surface?item.surface+' → '+item.lemma:item.surface;
      return new Option(label,i);
    }));
    choiceLabel.hidden=rows.length<2;
    const first=rows.findIndex(o=>o.start===word.start&&o.end===word.end&&o.definition);
    const next=rows.findIndex(o=>o.definition);
    choices.selectedIndex=first>=0?first:Math.max(0,next);
    function choose(){
      const row=rows[choices.selectedIndex];
      active={...word,term:row.surface,start:row.start,end:row.end,lemma:row.lemma||null,
        definition:row.definition||null,definition_language:row.definition_language||null};
      termLabel.textContent=row.surface;termLabel.lang=word.language;termLabel.dir='auto';
      other.replaceChildren();save.disabled=false;save.textContent='加入生词本';
      frequency.disabled=!navigator.onLine;
      showDefinition(row);
      if(!row.definition&&!result?.coverage?.local){
        gloss.textContent=navigator.onLine?'该语种可用在线词典查询，也可收藏原句。':'此材料未保存该词条的离线释义，可先收藏原句。';
      }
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
    picked=word;active=null;
    const serial=++selectionRequest;
    termLabel.textContent=word.term;gloss.textContent='正在查询…';credit.replaceChildren();other.replaceChildren();choiceLabel.hidden=true;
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
  wordButton.textContent = "划词查义";
  wordButton.onclick = () => showLookup(true);
  wordButton.onpointerdown = event => event.preventDefault();
  window.LinguaWordbook={selection:()=>active,jump,dismiss:()=>{
    if (card.hidden) return false;
    dismiss.click();
    return true;
  }};
  document.addEventListener("reader:opened", closeCard);
  document.addEventListener("reader:closed", closeCard);

  const dialog = element("dialog", "", "study-dialog");
  dialog.setAttribute("aria-label", "生词本");
  const toolbar = element("header", "", "study-row");
  toolbar.append(element("h2","生词本"), action("关闭", () => dialog.close()));
  const list = element("div", "", "study-list");
  dialog.append(toolbar, list);
  document.body.append(dialog);
  const launcher = action("生词本", () => { dialog.showModal(); refresh(); });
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
      if (!words.length) list.append(element("p","阅读时划选单词并收藏，就会出现在这里。"));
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
              excerpt.append(action("回到《"+origin.title+"》",async () => {
                dialog.close();
                try { await jump(origin,origin.surface||word.term); }
                catch(error) { dialog.showModal(); status.textContent = error.message; }
              }));
              origins.append(excerpt);
            }
            if (!rows.length) origins.textContent = "暂无来源记录";
          } catch(error) {status.textContent=error.message;}
        }), action("删除",async () => {
          try { await json("/vocabulary/"+word.id,"DELETE"); await refresh(); }
          catch(error) { status.textContent=error.message; }
        }));
        row.append(head,element("p",word.base_definition || "尚无基础释义"), controls,status,origins);
        list.append(row);
      }
    } catch(error) { list.textContent=error.message; }
  }
})();
