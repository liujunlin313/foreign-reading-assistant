/* 把句法解析的字符区间投回原句，让读者分层查看从句和并列成分。 */
(() => {
  'use strict';
  const area = document.getElementById('readerContent');
  const entry = document.getElementById('analyzeSentence');
  const panel = document.createElement('section');
  panel.className = 'syntax-panel';
  panel.setAttribute('aria-label','长难句解析');
  panel.hidden = true;
  area.after(panel);
  let session, controller, lastSelection;

  function node(tag, text, className) {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    if (className) el.className = className;
    return el;
  }

  function button(text, click, className) {
    const el = node('button',text,className);
    el.type = 'button';
    el.addEventListener('click', click);
    return el;
  }

  function dismiss(restoreFocus = false) {
    controller?.abort();
    controller = null;
    const previous = session;
    session = null;
    if (previous?.block.isConnected && previous.marked) {
      previous.block.textContent = previous.text;
      previous.block.classList.remove('syntax-active');
      document.dispatchEvent(new Event('reader:sentence-markup'));
    }
    panel.hidden = true;
    panel.replaceChildren();
    if (restoreFocus) {
      const target = entry.offsetWidth ? entry : document.querySelector('#focusReading');
      target?.focus({preventScroll:true});
    }
  }

  function heading(title) {
    const head = node('header',null,'syntax-head');
    const close = button('×',()=>dismiss(true),'syntax-close');
    close.setAttribute('aria-label','关闭句子解析');
    head.append(node('h3',title),close);
    return head;
  }

  // Selection offsets from the word card are Unicode code points. DOM ranges
  // and the shared speech sentence splitter use UTF-16.
  function selectedPoint() {
    const sel = window.getSelection();
    if (!sel?.rangeCount || sel.isCollapsed) return null;
    const range = sel.getRangeAt(0);
    const parent = range.startContainer.nodeType === Node.ELEMENT_NODE ? range.startContainer : range.startContainer.parentElement;
    const block = parent?.closest('p[data-block-no]');
    if (!block || !area.contains(block) || !block.contains(range.endContainer)) return null;
    const prefix = document.createRange();
    prefix.selectNodeContents(block);
    prefix.setEnd(range.startContainer,range.startOffset);
    return {block,offset:prefix.toString().length};
  }

  function choose(block, offset) {
    dismiss();
    const loc = LinguaReader.location();
    if (!loc || !block || !area.contains(block)) return;
    LinguaDesk.switchPane('read');
    panel.hidden = false;
    panel.replaceChildren(heading('长难句解析'));
    if (!/^en(?:-|$)/i.test(loc.language || 'en')) {
      panel.append(node('p','本句解析目前支持英语。'));
      return;
    }
    const text = block.textContent;
    const parts = Array.from(LinguaSentences.sentences(text,loc.language || 'en'));
    if (!parts.length) { panel.append(node('p','这个段落里没有可以解析的句子。')); return; }
    session = {loc,block,text,marked:false};
    if (offset != null || parts.length === 1) {
      const part = parts.find(item=>item.end > (offset ?? 0)) || parts.at(-1);
      void analyze(session,part);
      return;
    }
    const list = node('div',null,'syntax-picker');
    for (const part of parts) list.append(button(text.slice(part.start,part.end),()=>analyze(session,part)));
    panel.append(node('p','选择当前段落中要解析的原句。'),list);
  }

  async function analyze(s,part) {
    if (!s || s !== session) return;
    controller?.abort();
    const current = new AbortController();
    controller = current;
    const {loc,block,text} = s;
    s.part = part;
    const sentence = text.slice(part.start,part.end);
    const start = Array.from(text.slice(0,part.start)).length;
    const payload = {kind:loc.kind,id:String(loc.id),title:loc.title,version:loc.version_id,
      section:loc.section || 0,block_no:Number(block.dataset.blockNo),paragraph_id:block.dataset.paragraphId || null,
      start,end:start+Array.from(sentence).length,sentence};
    const status = node('p','正在分析');
    status.setAttribute('role','status');
    const dots = node('span','...','syntax-loading-dots');
    dots.setAttribute('aria-hidden','true');
    status.append(dots);
    panel.replaceChildren(heading('长难句解析'),status);
    try {
      const result = await request(API+'/reading/sentence-analysis',{
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:current.signal
      });
      if (s !== session || current.signal.aborted || !block.isConnected) return;
      if (result.sentence !== sentence) throw Error('原文已变化，请重新选句。');
      s.result = result;
      showAnalysis(s);
    } catch (err) {
      if (s !== session || current.signal.aborted) return;
      status.textContent = navigator.onLine ? '解析暂不可用。'+err.message : '联网后可解析这句话。';
      panel.append(button('重试',()=>analyze(s,part),'syntax-tab'));
    }
  }

  function showAnalysis(s) {
    const result = s.result;
    const tabs = node('div',null,'syntax-tabs');
    tabs.setAttribute('role','group');
    tabs.setAttribute('aria-label','查看句子结构');
    const explanation = node('p',null,'syntax-explanation');
    explanation.setAttribute('aria-live','polite');
    const current = node('h4','中文译文');
    panel.replaceChildren(heading('长难句解析'),current,node('p',result.translation),tabs,explanation);
    if (result.ambiguities.length) panel.append(node('p',result.ambiguities.join(' '),'syntax-note'));
    if (result.unplaced.length) panel.append(node('p','以下结构未能可靠定位：'+result.unplaced.join('、'),'syntax-note'));

    const layers = [{kind:'主干',title:'句子主干',spans:result.skeleton,explanation:result.backbone},...result.layers];
    function select(index, reveal = false) {
      for (const [i,b] of Array.from(tabs.children).entries()) b.setAttribute('aria-pressed',String(i === index));
      explanation.textContent = layers[index].explanation;
      paint(s,layers,index,select);
      if (reveal) {
        const el = s.block.querySelector('.syntax-box') || s.block.querySelector('.syntax-sentence');
        if (el) area.scrollTop += el.getBoundingClientRect().top - area.getBoundingClientRect().top - 14;
      }
    }
    layers.forEach((layer,i)=>tabs.append(button(layer.title,()=>select(i,true),'syntax-tab')));
    select(0,true);
  }

  function paint(s,layers,index,select) {
    const chars = Array.from(s.result.sentence);
    const markers = [];
    layers.forEach((layer,i)=>layer.spans.filter(span=>['连接词','引导词'].includes(span.role))
      .forEach(span=>markers.push({...span,index:i,title:layer.title})));
    const sorted = markers.sort((a,b)=>a.start-b.start || (b.index === index)-(a.index === index));
    const root = node('span',null,'syntax-sentence');
    const spans = layers[index].spans.filter(span=>!['引导词','连接词'].includes(span.role)).sort((a,b)=>a.start-b.start);

    function appendRange(parent,start,end) {
      let cursor = start;
      for (const marker of sorted) {
        if (marker.start < cursor || marker.end > end) continue;
        parent.append(chars.slice(cursor,marker.start).join(''));
        const el = button(chars.slice(marker.start,marker.end).join(''),()=>{
          select(marker.index);
          // Repainting replaces the inline marker. Keep keyboard focus on the same word.
          const next = s.block.querySelector('[data-syntax-at="'+marker.start+'"]');
          next?.focus({preventScroll:true});
        },'syntax-link');
        el.dataset.syntaxAt = String(marker.start);
        el.title = marker.title;
        el.setAttribute('aria-label',el.textContent+' · '+marker.title);
        el.setAttribute('aria-pressed',String(marker.index === index));
        parent.append(el);
        cursor = marker.end;
      }
      parent.append(chars.slice(cursor,end).join(''));
    }

    let cursor = 0;
    spans.forEach((span,i)=>{
      appendRange(root,cursor,span.start);
      const label = span.role === '并列项' ? '并列 '+(i+1) : span.role;
      const box = node('span',null,'syntax-box syntax-tone-'+(i%3));
      box.dataset.label = label;
      box.title = label;
      appendRange(box,span.start,span.end);
      root.append(box);
      cursor = span.end;
    });
    appendRange(root,cursor,chars.length);
    s.block.replaceChildren(s.text.slice(0,s.part.start),root,s.text.slice(s.part.end));
    s.block.classList.add('syntax-active');
    s.marked = true;
    document.dispatchEvent(new Event('reader:sentence-markup'));
  }

  entry.addEventListener('pointerdown',()=>{ lastSelection = selectedPoint() || lastSelection; });
  area.addEventListener('pointerup',()=>{ lastSelection = selectedPoint(); });
  entry.addEventListener('click',()=>{
    const point = selectedPoint() || lastSelection;
    const loc = LinguaReader.location();
    const block = point?.block.isConnected ? point.block : area.querySelector('p[data-block-no="'+Number(loc?.block_no)+'"]');
    choose(block,point?.block === block ? point.offset : null);
  });
  document.addEventListener('reader:analyze-sentence',event=>{
    const word = event.detail, loc = LinguaReader.location();
    if (!loc || word.kind !== loc.kind || String(word.id) !== String(loc.id) || word.version_id !== loc.version_id ||
        Number(word.section || 0) !== Number(loc.section || 0)) return;
    const block = area.querySelector('p[data-block-no="'+Number(word.block_no)+'"]');
    if (block) choose(block,Array.from(block.textContent).slice(0,word.start).join('').length);
  });
  for (const name of ['reader:opened','reader:closed']) document.addEventListener(name,()=>{
    lastSelection = null;
    dismiss();
  });
  document.addEventListener('keydown',event=>{
    if (event.key === 'Escape' && !panel.hidden && (panel.contains(document.activeElement) || area.contains(document.activeElement))) {
      event.stopImmediatePropagation(); dismiss(true);
    }
  },true);
})();
