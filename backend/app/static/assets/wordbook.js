(() => {
  "use strict";
  const body = document.querySelector("#readerContent");
  const readerModal = document.querySelector("#readerModal");
  const wordButton = document.querySelector("#saveWordBtn");
  const api = "/api/v1";
  let active = null;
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
  const gloss = element("p");
  gloss.setAttribute("role", "status");
  const credit = element("small");
  const buttons = element("div", "", "study-actions");
  const save = action("加入生词本", async () => {
    const word = active;
    if (!word) return;
    save.disabled = true;
    try {
      await json("/vocabulary/passages", "POST", word);
      if (active === word) save.textContent = "已收藏";
    } catch (error) {
      if (active === word) { gloss.textContent = error.message; save.disabled = false; }
    }
  });
  const other = element("div");
  const frequency = action("查看词频与上下文", async () => {
    if (!active) return;
    const word = active;
    const params = new URLSearchParams({kind:word.kind, id:word.id, version:word.version_id, term:word.term, limit:10});
    try {
      const data = await json("/analysis/contexts?" + params);
      if (active !== word) return;
      other.replaceChildren(element("strong", "全文出现 " + data.frequency + " 次"));
      for (const hit of data.matches || []) {
        const snippet = String(hit.text ?? "").trim();
        other.append(action(snippet.length > 100 ? snippet.slice(0,100)+"…" : snippet, async () => {
          try {
            await jump({...word, ...hit, paragraph_id:hit.paragraph_id ?? null}, word.term);
          } catch (error) { other.textContent = error.message; }
        }));
      }
    } catch (error) { if (active === word) other.textContent = error.message; }
  });
  buttons.append(save, frequency, action("结合原文解释",()=>document.dispatchEvent(new Event("lingua:explain-selection"))));
  card.append(header, gloss, credit, buttons, other);

  function closeCard() { active = null; ++selectionRequest; card.hidden = true; }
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
  async function showLookup(force) {
    const word = getSelectionData();
    if (!word) {
      if (force && !active) document.querySelector("#readerStatus").textContent = "请先在正文中划选一个单词或短语。";
      return;
    }
    if (active && ["id","version_id","section","block_no","start","end"].every(k => active[k] === word[k])) return;
    active = word;
    const requestId = ++selectionRequest;
    termLabel.textContent = word.term;
    gloss.textContent = "正在查词…"; credit.replaceChildren(); other.replaceChildren();
    save.textContent = "加入生词本"; save.disabled = false; card.hidden = false;
    try {
      const entry = await json("/dictionary?"+new URLSearchParams({term:word.term,language:word.language}));
      if (requestId !== selectionRequest) return;
      word.definition = entry.definition || null;
      gloss.textContent = entry.definition || "词典暂未收录这个词，可先收藏原句。";
      credit.textContent = entry.source;
      if (entry.source_url) {
        const link = element("a", "词条来源" + (entry.license ? " · " + entry.license : ""));
        link.href = entry.source_url; link.target = "_blank"; link.rel = "noopener noreferrer";
        credit.append(" · ", link);
      }
    } catch (error) { if (requestId === selectionRequest) gloss.textContent = error.message; }
  }
  document.addEventListener("selectionchange", () => {
    clearTimeout(selectionTimer);
    selectionTimer = setTimeout(() => showLookup(false), 220);
  });
  wordButton.textContent = "划词查义";
  wordButton.onclick = () => showLookup(true);
  wordButton.onpointerdown = event => event.preventDefault();
  window.LinguaWordbook={selection:()=>active,jump};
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
    await window.LinguaReader.open(loc);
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
        if (word.language) head.append(element("small", word.language.toUpperCase()));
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
                try { await jump(origin,word.term); }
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
