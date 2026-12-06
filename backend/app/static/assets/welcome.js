/* 登录后读取上次阅读位置，在合适的时机显示一次续读卡。 */
(() => {
  'use strict';

  function element(tag, className, text) {
    const el = document.createElement(tag);
    el.className = className;
    if (text) el.textContent = text;
    return el;
  }

  function relativeDate(timestamp) {
    const day = date => Date.UTC(date.getFullYear(), date.getMonth(), date.getDate());
    const days = Math.max(0, Math.round((day(new Date()) - day(new Date(timestamp))) / 86400000));
    return days === 0 ? '今天' : days === 1 ? '昨天' : days + ' 天前';
  }

  async function welcome() {
    const user = await window.LinguaAccount.ready;
    if (!user || window.LinguaBookmarks.sharedTarget()) return;
    const key = 'lingua.welcomed.' + user.id;
    if (sessionStorage.getItem(key)) return;
    const response = await fetch('/api/v1/reading/last-visit', {
      cache: 'no-store', headers: {'X-Lingua-User': user.id}
    });
    if (!response.ok || window.LinguaAccount.user?.id !== user.id) return;
    const {visit} = await response.json();
    sessionStorage.setItem(key, '1');
    if (!visit || document.querySelector('dialog[open]') || window.LinguaReader?.location()) return;
    const mark = visit.location;
    const dialog = element('dialog', 'return-card');
    dialog.setAttribute('aria-labelledby', 'return-title');
    const cover = element('div', 'return-cover');
    cover.setAttribute('aria-hidden', 'true');
    cover.append(element('span', 'return-imprint', mark.kind === 'book' ? '知阅文库' : '知阅外刊'),
                 element('strong', 'return-lettering', mark.title),
                 element('span', 'return-author', visit.byline || 'LinguaFlow'));
    if (visit.cover_url) {
      const image = new Image();
      image.alt = '';
      image.onload = () => cover.append(image);
      image.src = visit.cover_url;
    }
    const detail = element('section', 'return-detail');
    const title = element('h2', '', mark.title);
    title.id = 'return-title';
    const chapter = visit.chapter || (mark.kind === 'book' ? '第 ' + (mark.section + 1) + ' 节' : '正文');
    detail.append(element('p', 'return-time', relativeDate(visit.read_at_ms) + '，你读到了这里'), title,
                  element('p', 'return-place', chapter + ' · 第 ' + (mark.block_no + 1) + ' 段'));
    if (visit.excerpt) {
      const quote = element('blockquote', '', visit.excerpt);
      quote.dir = 'auto';
      detail.append(quote);
    }
    const actions = element('div', 'return-actions');
    const resume = element('button', 'primary', '继续阅读');
    resume.autofocus = true;
    const browse = element('button', 'soft', '先逛书架');
    browse.onclick = () => dialog.close();
    resume.onclick = () => {
      dialog.close();
      window.LinguaReader.open(mark);
    };
    actions.append(resume, browse);
    detail.append(actions);
    dialog.append(cover, detail);
    dialog.addEventListener('close', () => dialog.remove(), {once: true});
    document.body.append(dialog);
    dialog.showModal();
  }

  welcome().catch(() => {}); // Offline readers can still open their downloaded material.
})();
