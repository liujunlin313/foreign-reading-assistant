/* 调度逐句播放，在设备语音和站点音频之间选择，并处理停止与切换。 */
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
  function select(label, values) {
    const field = document.createElement('select');
    field.className = 'tool-select';
    field.setAttribute('aria-label',label);
    field.title = label;
    for (const [value,name] of values) {
      const option = document.createElement('option');
      option.value=value; option.textContent=name; field.append(option);
    }
    return field;
  }
  const accent = select('英语朗读口音',[['en-GB','英音'],['en-US','美音']]);
  const gender = select('英语朗读音色',[['male','男声'],['female','女声']]);
  const controls = document.createElement('span');
  controls.className = 'reader-speech-controls';
  controls.setAttribute('role','group'); controls.setAttribute('aria-label','正文朗读');
  controls.append(toggle,stop,accent,gender);
  document.getElementById('saveWordBtn').after(controls);
  const voicesAPI = window.LinguaReadingVoices;
  const prefKey = () => window.LinguaAccount?.key('reading-voice') || 'lingua.guest.reading-voice';

  function loadControls(language) {
    let saved;
    try { saved = JSON.parse(window.localStorage.getItem(prefKey())); } catch {}
    const prefs = voicesAPI.preferences(language,saved);
    accent.value=prefs.accent; gender.value=prefs.gender;
    accent.hidden=gender.hidden=!/^en(?:-|$)/i.test(language);
  }
  loadControls('en');

  const speech = window.speechSynthesis;
  const Utterance = window.SpeechSynthesisUtterance;
  let session = null;
  let active = null;
  let startTimeout;
  // Some systems begin loading installed voices only after the first request.
  speech?.getVoices();

  function* page(fromBlock, language, at, single) {
    for (const paragraph of area.querySelectorAll('p[data-block-no]')) {
      const block = Number(paragraph.dataset.blockNo);
      if (block < fromBlock || (single && block !== fromBlock)) continue;
      for (const part of window.LinguaSentences.parts(paragraph.textContent,language,block===fromBlock ? at : undefined,single))
        yield {paragraph,...part};
      if (single) return;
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
        body:JSON.stringify({text:current.part.text.slice(current.offset),language:current.language,voice_gender:current.gender})
      });
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw Error(typeof error.detail === 'string' ? error.detail : '站点暂时无法生成朗读音频。');
      }
      const blob = await response.blob();
      if (session !== current || controller.signal.aborted) return;
      current.audioURL = URL.createObjectURL(blob);
      player.src = current.audioURL;
      player.onended = () => { if (session===current && current.controller===controller && !current.paused) advance(); };
      player.onerror = () => { if (session===current && current.controller===controller) finish('设备无法播放此段朗读音频，请重试。'); };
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
    if (next.done) { finish(session.single ? '本句朗读完毕。' : '本页朗读完毕。'); return; }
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
    if (session.paused) feedback.textContent = '朗读已暂停。';
    else speak();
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
  function start(materialLanguage,block,at,single=false,paused=false) {
    finish();
    const settings={accent:accent.value,gender:gender.value};
    const route=voicesAPI.choose(materialLanguage,settings,speech?.getVoices() || []);
    session={...route,materialLanguage,single,paused,parts:page(block,materialLanguage,at,single),
      site:!speech || !Utterance || route.site};
    stop.hidden=false;
    toggle.textContent=paused ? '继续朗读' : '暂停朗读';
    advance();
  }
  function changeVoice() {
    try { window.localStorage.setItem(prefKey(),JSON.stringify({accent:accent.value,gender:gender.value})); } catch {}
    if (session?.part) {
      const {materialLanguage,part,single,paused}=session;
      start(materialLanguage,Number(part.paragraph.dataset.blockNo),part.start,single,paused);
    }
  }
  accent.onchange=gender.onchange=changeVoice;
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
      else if (!session.controller) speak();
      return;
    }
    const location = window.LinguaReader.location();
    if (!location) { finish('请先打开一篇材料。'); return; }
    start(location.language || 'en',location.block_no);
  };
  stop.onclick = () => finish('朗读已停止。');
  document.addEventListener('reader:closed', () => finish());
  document.addEventListener('reader:opened', event => {
    finish();
    loadControls(event?.detail?.language || window.LinguaReader.location()?.language || 'en');
  });
  document.addEventListener('reader:speak-sentence', event => {
    const word=event.detail, loc=window.LinguaReader.location();
    if (!word || !loc || word.kind!==loc.kind || String(word.id)!==String(loc.id) ||
        word.version_id!==loc.version_id || Number(word.section || 0)!==Number(loc.section || 0)) return;
    // Saved passage offsets count Unicode code points; DOM sentence offsets count UTF-16 code units.
    const at=Array.from(word.text).slice(0,word.start).join('').length;
    start(loc.language || 'en',word.block_no,at,true);
  });
  window.addEventListener('pagehide', () => finish());
})();
