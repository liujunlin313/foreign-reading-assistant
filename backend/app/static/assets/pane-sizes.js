/* 限制桌面阅读区两侧的拖动范围，在视口变化后重新约束栏宽。 */
(() => {
  'use strict';
  const grid = document.querySelector('.reading-desk');
  const compact = matchMedia('(max-width:940px)');
  const storageKey = 'lingua.pane-widths.v1';
  const sides = ['shelf', 'assistant'];
  const minWidth = {shelf:180, assistant:215};
  const minReader = 320;
  const gutter = 10;
  const handles = {};
  let preferences = {};
  let widths = {};
  let active = null;
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey));
    for (const side of sides) {
      if (Number.isFinite(saved?.[side]) && saved[side] > 0) preferences[side] = saved[side];
    }
  } catch { /* Widths remain available for the current tab. */ }
  const clamp = (n, min, max) => Math.max(min, Math.min(max, n));
  const readingOnly = () => grid.parentElement.classList.contains('immersive');
  function maximum(side) {
    const opposite = side === 'shelf' ? 'assistant' : 'shelf';
    const other = readingOnly() ? 0 : widths[opposite] + gutter;
    return Math.max(minWidth[side], Math.min(Math.round(grid.clientWidth * .56),
      grid.clientWidth - other - gutter - minReader));
  }
  function render() {
    for (const side of sides) {
      grid.style.setProperty('--'+side+'-width', widths[side]+'px');
      const handle = handles[side];
      handle.setAttribute('aria-valuemin', minWidth[side]);
      handle.setAttribute('aria-valuemax', maximum(side));
      handle.setAttribute('aria-valuenow', widths[side]);
      handle.setAttribute('aria-valuetext', widths[side]+' 像素');
    }
  }
  function fit() {
    if (compact.matches) return;
    const available = grid.clientWidth;
    const defaults = {shelf:.22,assistant:.26};
    for (const side of sides) {
      widths[side] = clamp(Math.round(available * (preferences[side] || defaults[side])),
        minWidth[side], Math.round(available * .56));
    }
    if (!readingOnly()) {
      // Make room for the text first when a saved wide layout opens in a smaller window.
      widths.shelf = Math.max(minWidth.shelf, Math.min(widths.shelf,
        available - minWidth.assistant - minReader - 2*gutter));
    }
    widths.assistant = Math.min(widths.assistant, maximum('assistant'));
    render();
  }
  function save() {
    try { localStorage.setItem(storageKey, JSON.stringify(preferences)); } catch { /* Private mode. */ }
  }
  function adjust(side, width) {
    const next = clamp(Math.round(width), minWidth[side], maximum(side));
    if (widths[side] === next) return;
    LinguaReader.changeLayout(() => {
      widths[side] = next;
      preferences[side] = next / grid.clientWidth;
      render();
    });
  }
  function reset(side) {
    delete preferences[side];
    LinguaReader.changeLayout(fit);
    save();
  }
  function endDrag(event) {
    if (!active || (event.pointerId !== undefined && event.pointerId !== active.id)) return;
    active = null;
    grid.classList.remove('resizing');
    save();
  }
  window.addEventListener('pointermove', event => {
    if (active?.id !== event.pointerId) return;
    const distance = (event.clientX - active.x) * active.direction;
    adjust(active.side, active.width + distance);
  });
  for (const event of ['pointerup','pointercancel','blur']) window.addEventListener(event,endDrag);
  for (const side of sides) {
    const handle = document.createElement('div');
    handle.className = 'pane-handle handle-'+side;
    handle.tabIndex = 0;
    handle.setAttribute('role','separator');
    handle.setAttribute('aria-label', side === 'shelf' ? '调整书架宽度' : '调整助手宽度');
    handle.setAttribute('aria-controls', side+'Pane');
    handle.setAttribute('aria-orientation','vertical');
    handle.title = '拖动或用左右方向键调整宽度，双击恢复默认';
    const before = document.getElementById(side === 'shelf' ? 'readPane' : 'assistantPane');
    grid.insertBefore(handle,before);
    handles[side] = handle;
    const direction = side === 'shelf' ? 1 : -1;
    handle.onpointerdown = event => {
      if (event.button !== 0 || active || compact.matches) return;
      event.preventDefault();
      handle.focus({preventScroll:true});
      grid.classList.add('resizing');
      active = {id:event.pointerId,x:event.clientX,width:widths[side],side,direction};
      handle.setPointerCapture(event.pointerId);
    };
    handle.onlostpointercapture = endDrag;
    handle.ondblclick = () => reset(side);
    handle.onkeydown = event => {
      const step = (event.shiftKey ? 48 : 12) * direction;
      const next = {ArrowLeft:widths[side]-step, ArrowRight:widths[side]+step,
        Home:minWidth[side], End:maximum(side)};
      if (event.key === 'Enter') reset(side);
      else if (Object.hasOwn(next,event.key)) { adjust(side,next[event.key]); save(); }
      else return;
      event.preventDefault();
    };
  }
  grid.classList.add('resizable');
  let lastWidth = 0;
  new ResizeObserver(() => {
    if (lastWidth !== grid.clientWidth) { lastWidth = grid.clientWidth; fit(); }
  }).observe(grid);
  document.addEventListener('desk:view',fit);
  fit();
})();
