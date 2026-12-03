/* Present a completed, source-checked reply without moving a reader who has scrolled away. */
window.LinguaChat = (() => {
  function trackPosition(log) {
    let following = true, expected = log.scrollTop;
    const events = new AbortController();
    const stop = () => { following = false; };
    for (const type of ['wheel','touchstart','pointerdown','keydown']) {
      log.addEventListener(type, stop, {passive:true, signal:events.signal});
    }
    log.addEventListener('scroll', () => {
      if (Math.abs(log.scrollTop - expected) > 2) stop();
    }, {passive:true, signal:events.signal});
    return {
      align(answer) {
        if (!following) return;
        const distance = answer.getBoundingClientRect().top - log.getBoundingClientRect().top;
        log.scrollTop += distance - 8;
        expected = log.scrollTop;
      },
      finish() { events.abort(); }
    };
  }

  function reveal(body, markdown, layout) {
    const template = document.createElement('template');
    template.innerHTML = renderMarkdown(markdown);
    const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
    if (document.hidden || reduceMotion.matches) {
      body.append(template.content);
      layout();
      return Promise.resolve();
    }
    // Preserve the parsed Markdown tree, including tables, links and code spans.
    const pieces = [];
    let length = 0;
    for (const block of [...template.content.children]) {
      const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
      let node;
      while ((node = walker.nextNode())) {
        const chars = Array.from(node.data);
        if (!chars.length) continue;
        pieces.push({block,node,chars});
        length += chars.length;
        node.data = '';
      }
      if (!block.textContent && pieces.at(-1)?.block !== block) pieces.push({block,chars:[]});
    }
    const duration = Math.max(180, Math.min(2000, length * 7));
    return new Promise(resolve => {
      let job = 0, part = 0, offset = 0, shown = 0;
      const start = performance.now();
      function render(at) {
        const immediate = document.hidden || reduceMotion.matches;
        const goal = immediate ? length : Math.min(length, Math.max(1, Math.ceil(length * (at-start) / duration)));
        while (part < pieces.length) {
          const {block,node,chars} = pieces[part];
          if (shown >= goal && chars.length) break;
          if (block.parentNode !== body) body.append(block);
          const count = Math.min(chars.length-offset,goal-shown);
          if (node && count) node.appendData(chars.slice(offset,offset+count).join(''));
          shown += count; offset += count;
          if (offset < chars.length) break;
          part++; offset = 0;
        }
        layout();
        if (part < pieces.length) { job = requestAnimationFrame(render); return; }
        document.removeEventListener('visibilitychange', flush);
        reduceMotion.removeEventListener('change', flush);
        resolve();
      }
      function flush() { cancelAnimationFrame(job); render(performance.now()); }
      document.addEventListener('visibilitychange',flush);
      reduceMotion.addEventListener('change',flush);
      render(start);
    });
  }
  return {trackPosition,reveal};
})();
