(() => {
  'use strict';
  const area = document.getElementById('readerContent');
  const feedback = document.createElement('div');
  feedback.className = 'reader-feedback';
  feedback.setAttribute('role', 'status');
  area.after(feedback);
  function control(label) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'tool-btn';
    button.textContent = label;
    return button;
  }
  const toggle = control('朗读');
  const stop = control('停止朗读');
  stop.hidden = true;
  document.getElementById('saveWordBtn').after(toggle, stop);

  const speech = window.speechSynthesis;
  const Utterance = window.SpeechSynthesisUtterance;
  let session = null;
  let active = null;
  let startTimeout;
  // Some systems begin loading installed voices only after the first request.
  speech?.getVoices();

  function* chunks(text) {
    let part = '';
    for (const char of text) {
      part += char;
      if (/[.!?。！？\n]/u.test(char) || (part.length >= 120 && /\s/u.test(char)) || part.length >= 180) {
        if (part.trim()) yield part.trim();
        part = '';
      }
    }
    if (part.trim()) yield part.trim();
  }
  function* page(fromBlock) {
    for (const paragraph of area.querySelectorAll('p[data-block-no]')) {
      if (Number(paragraph.dataset.blockNo) < fromBlock) continue;
      for (const text of chunks(paragraph.textContent)) yield {paragraph, text};
    }
  }
  function cancelSpeech() {
    clearTimeout(startTimeout);
    const utterance = active;
    active = null;
    if (utterance) speech.cancel();
  }
  function finish(message = '') {
    cancelSpeech();
    releaseAudio();
    session?.part?.paragraph.classList.remove('reading-aloud');
    session = null;
    toggle.textContent = '朗读';
    stop.hidden = true;
    feedback.textContent = message;
  }
  function releaseAudio() {
    if (!session?.player) return;
    session.controller?.abort();
    session.controller = null;
    const player = session.player;
    player.onended = player.onerror = null;
    player.pause();
    player.removeAttribute('src');
    player.load();
    if (session.audioURL) URL.revokeObjectURL(session.audioURL);
    session.audioURL = null;
  }
  async function playAudio(current) {
    try { await current.player.play(); }
    catch (error) {
      if (session !== current || current.paused || error.name === 'AbortError') return;
      if (error.name === 'NotAllowedError') {
        current.paused = true;
        toggle.textContent = '继续朗读';
        feedback.textContent = '语音已就绪，点击「继续朗读」即可播放。';
      } else { finish('设备无法播放朗读音频，请检查音频输出后重试。'); }
    }
  }
  async function siteSpeech() {
    const current = session;
    current.site = true;
    current.player ||= new Audio();
    const player = current.player;
    const controller = new AbortController();
    current.controller = controller;
    const deadline = setTimeout(() => {
      if (session === current && current.controller === controller) finish('朗读服务未响应，请检查与阅读站的连接后重试。');
    }, 12000);
    try {
      const response = await fetch('/api/v1/reading/speech', {
        method:'POST', headers:{'Content-Type':'application/json'}, cache:'no-store', signal:controller.signal,
        body:JSON.stringify({text:current.part.text.slice(current.offset), language:current.language})
      });
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw Error(typeof error.detail === 'string' ? error.detail : '站点暂时无法生成朗读音频。');
      }
      const blob = await response.blob();
      if (session !== current || controller.signal.aborted) return;
      current.audioURL = URL.createObjectURL(blob);
      player.src = current.audioURL;
      player.onended = advance;
      player.onerror = () => finish('设备无法播放此段朗读音频，请重试。');
      if (!current.paused) await playAudio(current);
    } catch (error) {
      if (session === current && !controller.signal.aborted) {
        finish(error instanceof TypeError ? '无法连接朗读服务，请检查与阅读站的连接。' : error.message);
      }
    } finally { clearTimeout(deadline); }
  }
  function advance() {
    releaseAudio();
    const previous = session.part?.paragraph;
    const next = session.parts.next();
    if (next.done) { finish('本页朗读完毕。'); return; }
    session.part = next.value;
    session.offset = 0;
    const paragraph = session.part.paragraph;
    if (previous !== paragraph) {
      previous?.classList.remove('reading-aloud');
      paragraph.classList.add('reading-aloud');
      const bounds = area.getBoundingClientRect(), top = paragraph.getBoundingClientRect().top;
      if (previous && (top < bounds.top || top >= bounds.bottom)) area.scrollTop += top - bounds.top;
      feedback.textContent = '正在朗读第 ' + (Number(paragraph.dataset.blockNo) + 1) + ' 段。';
    }
    speak();
  }
  function speak() {
    if (session.site) { void siteSpeech(); return; }
    const offset = session.offset;
    const utterance = new Utterance(session.part.text.slice(offset));
    active = utterance;
    utterance.lang = session.language;
    if (session.voice) utterance.voice = session.voice;
    utterance.onstart = () => { if (active === utterance) clearTimeout(startTimeout); };
    utterance.onboundary = event => {
      if (active === utterance && Number.isInteger(event.charIndex) && event.charIndex < utterance.text.length) {
        session.offset = offset + event.charIndex;
      }
    };
    utterance.onend = () => {
      if (active !== utterance) return;
      clearTimeout(startTimeout);
      active = null;
      advance();
    };
    utterance.onerror = event => {
      if (active !== utterance) return;
      cancelSpeech();
      void siteSpeech();
    };
    startTimeout = setTimeout(() => {
      if (active === utterance) { cancelSpeech(); void siteSpeech(); }
    }, 10000);
    try { speech.speak(utterance); }
    catch { cancelSpeech(); void siteSpeech(); }
  }
  toggle.onclick = () => {
    if (session && !session.paused) {
      // Restart from the last spoken word (or short sentence on engines without
      // boundary events). Native pause/resume is unreliable on mobile engines.
      cancelSpeech();
      session.paused = true;
      session.player?.pause();
      toggle.textContent = '继续朗读';
      feedback.textContent = '朗读已暂停。';
      return;
    }
    toggle.textContent = '暂停朗读';
    if (session) {
      session.paused = false;
      feedback.textContent = '继续朗读第 ' + (Number(session.part.paragraph.dataset.blockNo) + 1) + ' 段。';
      if (!session.site) speak();
      else if (session.audioURL) void playAudio(session);
      return;
    }
    const location = window.LinguaReader.location();
    if (!location) { finish('请先打开一篇材料。'); return; }
    const language = location.language || 'en';
    const voices = speech?.getVoices() || [];
    const tag = name => name.toLowerCase().replace(/_/g, '-');
    const sameLanguage = voices.filter(voice => tag(voice.lang).split('-')[0] === tag(language).split('-')[0]);
    const voice = sameLanguage.find(v => tag(v.lang) === tag(language)) || sameLanguage.find(v => v.default) || sameLanguage[0];
    session = {language, voice, parts:page(location.block_no), paused:false,
      site:!speech || !Utterance || (voices.length > 0 && !voice)};
    stop.hidden = false;
    advance();
  };
  stop.onclick = () => finish('朗读已停止。');
  for (const name of ['reader:closed','reader:opened']) document.addEventListener(name, () => finish());
  window.addEventListener('pagehide', () => finish());
})();
