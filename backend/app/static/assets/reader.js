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

  function visibleParagraph() {
    const top = area.getBoundingClientRect().top + 1;
    return Array.from(area.querySelectorAll('p[data-block-no]')).find(p => p.getBoundingClientRect().bottom > top);
  }

  function location() {
    if (!reading) return null;
    const p = visibleParagraph();
    return {
      kind: reading.kind, id: reading.id, title: reading.title, version_id: reading.version_id,
      section: reading.section ?? 0, block_no: Number(p?.dataset.blockNo ?? reading.offset ?? 0),
      paragraph_id: p?.dataset.paragraphId ?? null
    };
  }

  function leave() {
    if (reading) document.dispatchEvent(new CustomEvent('reader:closed', {detail: location()}));
    reading = null;
    currentArticleContent = null;
    area.onscroll = null;
  }

  function show(title) {
    if (!modal.classList.contains('open')) previousFocus = document.activeElement;
    byId('readerTitle').textContent = title;
    byId('readerStatus').textContent = '';
    byId('progressLabel').textContent = '';
    modal.classList.add('open');
    document.body.classList.add('reader-visible');
    modal.querySelector('.close').focus({preventScroll:true});
    byId('saveWordBtn').style.display = '';
  }

  function display(state, rows, target) {
    reading = state;
    area.replaceChildren(...rows.map(row => {
      const el = document.createElement('p');
      el.lang = 'en';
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
    document.dispatchEvent(new CustomEvent('reader:opened', {detail:location()}));
  }

  async function readPage(toc, section, block, serial) {
    const entry = toc.sections.find(s => s.section_no === section) || toc.sections[0];
    if (!entry) throw Error('本书没有可读章节');
    const anchor = Math.max(0, Math.min(entry.block_count - 1, Number(block) || 0));
    const offset = Math.floor(anchor / PAGE) * PAGE;
    const params = new URLSearchParams({version:toc.version_id, section:entry.section_no, offset, limit:PAGE});
    const data = await request(API + '/library/books/' + toc.book.id + '/read?' + params);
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
    const state = {kind:'book', id:toc.book.id, title:toc.book.title, version_id:toc.version_id,
      toc, chapterIndex, section:entry.section_no, offset, nextOffset:data.next_offset};
    display(state, data.blocks.map(b => ({index:b.block_no,text:b.body})), {block_no:anchor});
    byId('progressLabel').textContent = '本节第 ' + (offset + 1) + '–' + (offset + data.blocks.length) + ' 段 / ' + entry.block_count + ' 段';
  }

  async function open(target) {
    const serial = ++requestId;
    try {
      if (target.kind === 'book') {
        const base = API + '/library/books/' + encodeURIComponent(target.id);
        const version = target.version_id ? '?' + new URLSearchParams({version:target.version_id}) : '';
        const toc = await request(base + '/contents' + version);
        if (serial !== requestId) return;
        await readPage(toc, target.section, target.block_no, serial);
      } else {
        const base = API + '/articles/' + encodeURIComponent(target.id);
        const data = await request(base + '/content' + (target.version_id ? '?' + new URLSearchParams({version:target.version_id}) : ''));
        if (serial !== requestId) return;
        if (target.version_id && target.version_id !== data.version_id) throw Error('无法打开该文章版本');
        leave();
        show(data.title);
        chapterBar.hidden = true;
        currentArticleContent = data;
        selected = {id:data.article_id, title:data.title};
        byId('selected').textContent = '当前文章：' + data.title;
        const state = {kind:'article', id:data.article_id, version_id:data.version_id, title:data.title};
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
    area.replaceChildren(el.querySelector('.markdown-body').cloneNode(true));
    area.scrollTop = 0;
  }

  function close() {
    ++requestId;
    leave();
    modal.classList.remove('open');
    document.body.classList.remove('reader-visible');
    previousFocus?.focus({preventScroll:true});
  }

  async function loadShelf(offset = 0) {
    const serial = ++shelfRequest;
    const q = byId('bookQuery').value.trim();
    const params = new URLSearchParams({q,offset,limit:SHELF_SIZE});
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
        authors.textContent = (book.authors || []).join(' · ');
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

  byId('bookSearch').onsubmit = event => { event.preventDefault(); loadShelf(); };
  byId('previousBooks').onclick = () => loadShelf(Math.max(0,shelfOffset - SHELF_SIZE));
  byId('nextBooks').onclick = () => loadShelf(shelfOffset + SHELF_SIZE);
  byId('previousPage').onclick = () => turn(-1);
  byId('nextPage').onclick = () => turn(1);
  chapters.onchange = () => navigate(Number(chapters.value), 0);
  window.LinguaReader = {open, location, close, answer};
  loadShelf();
})();
