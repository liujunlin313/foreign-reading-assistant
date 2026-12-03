(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const area = byId('readerContent');
  const modal = byId('readerModal');
  const chapterBar = byId('chapterBar');
  const chapters = byId('bookChapters');
  const PAGE = 30;
  const SHELF_SIZE = 6;
  let reading = null;
  let requestId = 0;
  let shelfRequest = 0;
  let shelfOffset = 0;
  let previousFocus;
  let saveTimer;
  const pendingSaves = new Map();
  function storeKey(target) {
    const name = 'bookmark.' + target.kind + '.' + target.id;
    return LinguaAccount.key(name) || 'lingua.guest.' + name;
  }

  function recall(key) {
    try { return JSON.parse(localStorage.getItem(key)); } catch { return null; }
  }

  function remember(key, value) {
    try { if(key)localStorage.setItem(key, JSON.stringify(value)); } catch { /* Private sessions may disable storage. */ }
  }

  function bookmark() {
    const mark = location();
    if (mark) remember(storeKey(mark), mark);
    return mark;
  }

  function saveToServer() {
    clearTimeout(saveTimer);
    const mark = bookmark();
    if (!mark || !LinguaAccount.user) return;
    LinguaBookmarks.stage(mark);
    if (mark.kind !== 'article') return;
    const elapsed = Math.floor((Date.now() - reading.started) / 1000);
    const payload = {
      version_id: mark.version_id, current_paragraph_id: mark.paragraph_id, scroll_offset: area.scrollTop,
      reading_percent: 100 * area.scrollTop / Math.max(1, area.scrollHeight - area.clientHeight),
      total_reading_seconds: reading.seconds + elapsed
    };
    const url = API + '/reading/' + encodeURIComponent(mark.id) + '/progress';
    const previous = pendingSaves.get(mark.id) || Promise.resolve();
    const owner = LinguaAccount.user.id;
    const save = previous.then(() => request(url, {method:'PUT', headers:{'Content-Type':'application/json','X-Lingua-User':owner},
      body:JSON.stringify(payload), keepalive:true})).catch(() => {
      if (reading?.id === mark.id) byId('readerStatus').textContent = '位置已保留在本机，服务器同步失败。';
    }).finally(() => {
      if (pendingSaves.get(mark.id) === save) pendingSaves.delete(mark.id);
    });
    pendingSaves.set(mark.id, save);
  }

  function setStyle(change = {}) {
    const saved = {...(recall('lingua.typography') || {}), ...change};
    const anchor = visibleParagraph();
    const delta = anchor && anchor.getBoundingClientRect().top - area.getBoundingClientRect().top;
    readerFont = Math.max(12, Math.min(30, Number(saved.font) || 16));
    const leading = [1.5,1.9,2.3].includes(Number(saved.leading)) ? Number(saved.leading) : 1.9;
    const swatches = Array.from(document.querySelectorAll('.swatch'));
    readerColor = swatches.some(s => s.dataset.color === saved.color) ? saved.color : '#334454';
    const sizes = byId('fontSize');
    if (sizes.options.length !== 19) sizes.replaceChildren(...Array.from({length:19}, (_,i) => new Option((i+12)+' px',i+12)));
    sizes.value = readerFont;
    byId('readerLeading').value = leading;
    area.style.fontSize = readerFont + 'px';
    area.style.lineHeight = leading;
    area.style.color = readerColor;
    for (const swatch of swatches) {
      swatch.classList.toggle('selected',swatch.dataset.color === readerColor);
      swatch.setAttribute('aria-pressed',String(swatch.dataset.color === readerColor));
    }
    if (anchor) area.scrollTop += anchor.getBoundingClientRect().top - area.getBoundingClientRect().top - delta;
    remember('lingua.typography', {font:readerFont,leading,color:readerColor});
  }

  function visibleParagraph() {
    const top = area.getBoundingClientRect().top + 1;
    return Array.from(area.querySelectorAll('p[data-block-no]')).find(p => p.getBoundingClientRect().bottom > top);
  }

  function location() {
    if (!reading) return null;
    const p = visibleParagraph();
    return {
      kind: reading.kind, id: reading.id, title: reading.title, version_id: reading.version_id, language:reading.language||'en',
      section: reading.section ?? 0, block_no: Number(p?.dataset.blockNo ?? reading.offset ?? 0),
      paragraph_id: p?.dataset.paragraphId ?? null
    };
  }

  function leave() {
    saveToServer();
    if (reading) document.dispatchEvent(new CustomEvent('reader:closed', {detail: location()}));
    reading = null;
    currentArticleContent = null;
    area.onscroll = null;
  }

  function show(title) {
    if (!modal.classList.contains('open')) previousFocus = document.activeElement;
    window.LinguaDesk.switchPane('read');
    byId('readerHome').hidden = true;
    byId('readerTitle').textContent = title;
    byId('readerStatus').textContent = '';
    byId('readerSource').hidden = true;
    byId('progressLabel').textContent = '';
    modal.classList.add('open');
    document.body.classList.add('reader-visible');
    byId('readerTitle').tabIndex = -1;
    byId('readerTitle').focus({preventScroll:true});
    byId('saveWordBtn').style.display = '';
  }

  function display(state, rows, target) {
    reading = state;
    const language=state.language || 'en';
    area.lang=language;
    area.dir=/^(ar|fa|he|ur)(-|$)/i.test(language)?'rtl':'auto';
    byId('readerTitle').dir='auto';byId('saveMaterial').hidden=false;byId('openInsights').hidden=false;
    byId('shareReading').hidden = false;byId('downloadChapter').hidden=false;
    area.replaceChildren(...rows.map(row => {
      const el = document.createElement('p');
      el.lang = language;el.dir='auto';
      el.dataset.blockNo = row.index;
      if (row.id) el.dataset.paragraphId = row.id;
      el.textContent = row.text;
      return el;
    }));
    area.scrollTop = 0;
    const match = Array.from(area.children).find(el => target?.paragraph_id
      ? el.dataset.paragraphId === target.paragraph_id
      : Number(el.dataset.blockNo) === target?.block_no);
    if (match) area.scrollTop += match.getBoundingClientRect().top - area.getBoundingClientRect().top - 8;
    bookmark();
    area.onscroll = () => {
      bookmark();
      if (reading) {
        clearTimeout(saveTimer);
        saveTimer = setTimeout(saveToServer, 700);
      }
    };
    document.dispatchEvent(new CustomEvent('reader:opened', {detail:location()}));
  }

  async function readPage(toc, section, block, serial) {
    const entry = toc.sections.find(s => s.section_no === section) || toc.sections[0];
    if (!entry) throw Error('本书没有可读章节');
    const anchor = Math.max(0, Math.min(entry.block_count - 1, Number(block) || 0));
    const offset = Math.floor(anchor / PAGE) * PAGE;
    const params = new URLSearchParams({version:toc.version_id, section:entry.section_no, offset, limit:PAGE});
    let data;
    const savedTarget={kind:'book',id:toc.book.id,section:entry.section_no,version_id:toc.version_id};
    async function localPage(){
      const cached=await window.LinguaOffline?.cached(savedTarget);
      if(!cached)throw Error('本章尚未下载，请联网打开');
      const blocks=cached.blocks.slice(offset,offset+PAGE);
      return {blocks,next_offset:offset+blocks.length<cached.blocks.length?offset+blocks.length:null};
    }
    if(toc.offline)data=await localPage();
    else try{data=await request(API + '/library/books/' + toc.book.id + '/read?' + params);}
    catch(error){if(navigator.onLine)throw error;data=await localPage();}
    if (serial !== requestId) return;
    if (!data.blocks.length) throw Error('所选位置没有正文，请重新选择章节');
    leave();
    show(toc.book.title);
    chapterBar.hidden = false;
    chapters.replaceChildren(...toc.sections.map(s => new Option(s.title || ('第 ' + (s.section_no + 1) + ' 节'), s.section_no)));
    chapters.value = entry.section_no;
    const chapterIndex = toc.sections.indexOf(entry);
    byId('previousPage').disabled = !offset && chapterIndex === 0;
    byId('nextPage').disabled = data.next_offset == null && chapterIndex === toc.sections.length - 1;
    const state = {kind:'book', id:toc.book.id, title:toc.book.title, language:toc.book.language||'en', version_id:toc.version_id,
      toc, chapterIndex, section:entry.section_no, offset, nextOffset:data.next_offset};
    display(state, data.blocks.map(b => ({index:b.block_no,text:b.body})), {block_no:anchor});
    byId('progressLabel').textContent = '本节第 ' + (offset + 1) + '–' + (offset + data.blocks.length) + ' 段 / ' + entry.block_count + ' 段';
  }

  async function open(target, {resumeDownload = false} = {}) {
    const serial = ++requestId;
    try {
      const saved = await LinguaBookmarks.resolve(target) || recall(storeKey(target));
      const specified = target.version_id || target.paragraph_id || target.section != null || target.block_no != null;
      const sameDownload = resumeDownload && saved?.version_id === target.version_id
        && (target.kind === 'article' || saved?.section === target.section);
      const resume = saved && (!specified || sameDownload);
      if (target.kind === 'book') {
        if (resume) target = {...target,...saved};
        const base = API + '/library/books/' + encodeURIComponent(target.id);
        const version = target.version_id ? '?' + new URLSearchParams({version:target.version_id}) : '';
        let toc;
        const offline=target.version_id && await window.LinguaOffline?.cached(target);
        try { toc = (offline && (target.offline || !navigator.onLine)) ? {...offline.toc,offline:true} : await request(base + '/contents' + version); }
        catch (error) {
          if(offline){toc={...offline.toc,offline:true};}
          else {
            if (specified || !resume || !version) throw error;
            toc = await request(base + '/contents');
            target = {kind:'book',id:target.id};
          }
        }
        if (serial !== requestId) return;
        await readPage(toc, target.section, target.block_no, serial);
      } else {
        const base = API + '/articles/' + encodeURIComponent(target.id);
        if(resume) target={...target,...saved};
        const offline=target.version_id && await window.LinguaOffline?.cached(target);
        const [data, progress] = await Promise.all([
          offline && (target.offline||!navigator.onLine) ? offline.article :
            request(base + '/content' + (target.version_id ? '?' + new URLSearchParams({version:target.version_id}) : ''))
              .catch(error=>{if(offline&&!navigator.onLine)return offline.article;throw error;}),
          LinguaAccount.user && navigator.onLine
            ? request(API + '/reading/' + encodeURIComponent(target.id) + '/progress').catch(() => ({}))
            : {}
        ]);
        if (resume && saved.version_id === data.version_id) target = {...target,...saved};
        else if (!specified && progress.current_paragraph_id) target = {...target,paragraph_id:progress.current_paragraph_id};
        if (serial !== requestId) return;
        if (target.version_id && target.version_id !== data.version_id) throw Error('无法打开该文章版本');
        leave();
        show(data.title);
        chapterBar.hidden = true;
        const origin = byId('readerSource');
        const url = data.source_url || target.source_url || (selected?.id === target.id && selected.source_url);
        const source = data.source_name || target.source_name || (selected?.id === target.id && selected.source_name);
        if (url || source) {
          origin.replaceChildren();
          if (typeof url === 'string' && /^https?:\/\//i.test(url)) {
            const link = document.createElement('a');
            link.href = url; link.target = '_blank'; link.rel = 'noopener noreferrer';
            link.textContent = '原文 · ' + (source || new URL(url).hostname);
            origin.append(link);
          } else origin.textContent = source || '';
          origin.hidden = !origin.textContent;
        }
        currentArticleContent = data;
        selected = {id:data.article_id, title:data.title};
        byId('selected').textContent = '当前文章：' + data.title;
        const state = {kind:'article', id:data.article_id, version_id:data.version_id, title:data.title, language:data.language||target.language||'en', started:Date.now(), seconds:progress.total_reading_seconds || 0};
        display(state, data.paragraphs.map(p => ({index:p.paragraph_index, id:p.id, text:p.content})), target);
      }
      return serial === requestId ? location() : null;
    } catch (err) {
      if (serial === requestId) {
        if (!modal.classList.contains('open')) show('打开阅读');
        byId('readerStatus').textContent = '打开失败：' + err.message;
        if (reading?.kind === 'book') chapters.value = reading.section;
      }
      return null;
    }
  }

  async function navigate(section, block) {
    if (reading?.kind !== 'book') return;
    const serial = ++requestId;
    try { await readPage(reading.toc, section, block, serial); }
    catch (err) {
      if (serial === requestId) {
        byId('readerStatus').textContent = '翻页失败：' + err.message;
        chapters.value = reading.section;
      }
    }
  }

  function turn(direction) {
    const {toc, section, chapterIndex, offset, nextOffset} = reading;
    if (direction > 0 && nextOffset != null) return navigate(section, nextOffset);
    if (direction < 0 && offset > 0) return navigate(section, Math.max(0, offset - PAGE));
    const adjacent = toc.sections[chapterIndex + direction];
    if (adjacent) navigate(adjacent.section_no, direction > 0 ? 0 : Math.floor((adjacent.block_count - 1) / PAGE) * PAGE);
  }

  function answer(el) {
    ++requestId;
    leave();
    show('回答 · 放大阅读');
    chapterBar.hidden = true;
    byId('saveWordBtn').style.display = 'none';
    byId('openInsights').hidden=true;byId('saveMaterial').hidden=true;area.lang='zh-CN';area.dir='auto';
    byId('shareReading').hidden = true;byId('downloadChapter').hidden=true;
    area.replaceChildren(el.querySelector('.markdown-body').cloneNode(true));
    area.scrollTop = 0;
  }

  function close() {
    if (!modal.classList.contains('open')) return;
    ++requestId;
    leave();
    modal.classList.remove('open');
    document.body.classList.remove('reader-visible');
    byId('readerHome').hidden = false;
    previousFocus?.focus({preventScroll:true});
  }

  async function loadShelf(offset = 0) {
    const serial = ++shelfRequest;
    const q = byId('bookQuery').value.trim();
    const params = new URLSearchParams({q,offset,limit:SHELF_SIZE});
    const level = byId('bookDifficulty').value;
    if (level) { params.set('difficulty_min',level); params.set('difficulty_max',level); }
    const status = byId('bookStatus');
    const list = byId('books');
    byId('previousBooks').disabled = byId('nextBooks').disabled = true;
    list.replaceChildren();
    status.textContent = '正在查找书籍…';
    try {
      const result = await request(API + '/library/books?' + params);
      if (serial !== shelfRequest) return;
      shelfOffset = offset;
      for (const book of result.books) {
        const button = document.createElement('button');
        button.className = 'shelf-book';
        const title = document.createElement('strong');
        title.textContent = book.title;
        const authors = document.createElement('span');
        authors.textContent = [(book.authors || []).join(' · '), book.difficulty_level ? '难度 ' + book.difficulty_level + '/5' : '难度待评估'].filter(Boolean).join(' · ');
        button.append(title, authors);
        button.onclick = () => open({kind:'book',id:book.id});
        list.append(button);
      }
      const count = result.books.length;
      status.textContent = count ? '第 ' + (offset + 1) + '–' + (offset + count) + ' 本' : '没有找到符合条件的书籍。';
      byId('previousBooks').disabled = offset === 0;
      byId('nextBooks').disabled = result.next_offset === null || count < SHELF_SIZE;
    } catch (err) {
      if (serial === shelfRequest) status.textContent = '书库暂不可用：' + err.message;
    }
  }

  byId('bookDifficulty').onchange = () => loadShelf();
  byId('bookSearch').onsubmit = event => { event.preventDefault(); loadShelf(); };
  byId('previousBooks').onclick = () => loadShelf(Math.max(0,shelfOffset - SHELF_SIZE));
  byId('nextBooks').onclick = () => loadShelf(shelfOffset + SHELF_SIZE);
  byId('previousPage').onclick = () => turn(-1);
  byId('nextPage').onclick = () => turn(1);
  chapters.onchange = () => navigate(Number(chapters.value), 0);
  byId('readerLeading').onchange = event => setStyle({leading:Number(event.target.value)});
  const night=byId('nightReader');
  function nightMode(value){modal.classList.toggle('night-reading',value);night.setAttribute('aria-pressed',String(value));}
  nightMode(recall('lingua.night')===true);
  night.onclick=()=>{const enabled=!modal.classList.contains('night-reading');nightMode(enabled);remember('lingua.night',enabled);};
  window.addEventListener('pagehide',saveToServer);
  window.LinguaReader = {open, location, close, answer, setStyle};
  setStyle();
  loadShelf();
})();
