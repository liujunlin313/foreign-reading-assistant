(() => {
  'use strict';
  // Indices use DOM/JavaScript UTF-16 offsets. The copy used for segmentation
  // replaces each soft line break with one space so positions stay aligned.
  const maxLength = 1200;
  const segmenters = new Map();
  const terminals = /[.!?。！？؟।…]+["'’”»)\]」』】]*(?:\s+|$)|[。！？؟।]+[”’」』】]*/gu;
  const titles = /\b(?:Dr|Mr|Mrs|Ms|Prof|Rev|Hon|Gov|Sen|Rep|Capt|Lt|Col|Gen|St|Mt)\.$/iu;
  const numbered = /\b(?:Fig|Figs|Eq|Eqs|No|Nos|Vol|Ch|Sec|pp?)\.$/iu;
  const dotted = /(?:\b[A-Za-z]\.){2,}$/u;
  const place = /\b(?:U\.S(?:\.A)?|U\.K|D\.C)\.$/iu;
  const institution = /^(?:Air|Armed|Army|Coast|Congress|Constitution|Court|Department|Embassy|Federal|Food|Government|House|Marine|National|Navy|Open|Postal|President|Secret|Senate|State|Supreme|Treasury)\b/u;
  const sentenceStarter = /^(?:I|He|She|It|We|They|You|The|This|That|These|Those|A|An|But|However|Next|Then|After|Before|When|What|Why|How|In|On|At|My|Our|Their|His|Her|There)\b/u;
  const attribution = /^(?:(?:he|she|they|we|I|[\p{Lu}][\p{L}'’-]*(?:\s+[\p{Lu}][\p{L}'’-]*)?)\s+(?:said|asked|replied|added|cried|whispered|shouted|answered|continued|wrote|thought|called|murmured)|(?:said|asked|replied|whispered)\s+[\p{L}])/u;

  function* candidates(text, language) {
    if (typeof Intl.Segmenter === 'function') {
      if (!segmenters.has(language)) {
        let engine;
        try { engine = new Intl.Segmenter(language, {granularity:'sentence'}); }
        catch { engine = new Intl.Segmenter('en', {granularity:'sentence'}); }
        segmenters.set(language,engine);
      }
      for (const part of segmenters.get(language).segment(text)) yield part.index + part.segment.length;
    } else {
      for (const match of text.matchAll(terminals)) yield match.index + match[0].length;
    }
  }

  function continues(text, end, english) {
    const left = text.slice(Math.max(0,end-160),end).trimEnd();
    const right = text.slice(end,end+100).trimStart();
    if (!right) return false;
    // ICU can break at the question mark inside a URL query.
    if (!/\s/u.test(text[end-1]) && /(?:https?:\/\/|www\.|\b[\w-]+\.\w{2,}\/)\S*$/iu.test(left)) return true;
    if (!english) return false;
    if (/[.!?…]['"’”»]$/u.test(left)) return attribution.test(right);
    if (titles.test(left) || /\b(?:e\.g|i\.e)\.$/iu.test(left)) return true;
    if (numbered.test(left) && /^[([]?(?:[A-Z]\.?)?\d/u.test(right)) return true;
    if (place.test(left)) return /^\p{Ll}/u.test(right) || institution.test(right);
    if (/\b[ap]\.m\.$/iu.test(left)) return /^(?:\p{Ll}|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|[A-Z]{2,5}\b)/u.test(right);
    if (/\b(?:Ph\.D|Jr|Sr|Inc|Ltd|Corp|etc)\.$/iu.test(left)) return /^\p{Ll}/u.test(right);
    if (dotted.test(left)) return !sentenceStarter.test(right) && /^[\p{L}\d]/u.test(right);
    // A solitary capital before a surname or another initial, as in J. R. Tolkien.
    return /\b[A-Z]\.$/u.test(left) && /^\p{Lu}/u.test(right) && !sentenceStarter.test(right);
  }

  function* sentences(source, language='en') {
    const english = /^en(?:-|$)/i.test(language);
    // Blank lines separate paragraphs even if neither side has a full stop.
    for (const block of source.matchAll(/[^\r\n]+(?:(?:\r\n|\r|\n)(?![ \t]*(?:\r\n|\r|\n))[^\r\n]+)*/gu)) {
      const text = block[0].replace(/[\r\n]/g,' ');
      let start = 0;
      function span(end) {
        const raw = text.slice(start,end);
        const first = raw.search(/\S/u);
        if (first < 0) return null;
        return {start:block.index+start+first, end:block.index+start+raw.trimEnd().length};
      }
      for (const end of candidates(text,language)) {
        if (continues(text,end,english)) continue;
        const result = span(end);
        if (result) yield result;
        start = end;
      }
      const tail = span(text.length);
      if (tail) yield tail;
    }
  }

  function splitPoint(text, start, end) {
    const sample = text.slice(start,start+maxLength);
    // Prefer a clause boundary late in the window, then a complete word.
    let lastBreak = 0;
    for (const pattern of [/[;:；：，、,](?=\s|[^\x00-\x7F])|\s[–—]\s/gu, /\s+/gu]) {
      let last = 0;
      for (const match of sample.matchAll(pattern)) last = match.index+match[0].length;
      if (last >= maxLength/2) return start+last;
      lastBreak = Math.max(lastBreak,last);
    }
    if (lastBreak) return start+lastBreak;
    const cut = Math.min(start+maxLength,end);
    return /[\uD800-\uDBFF]/u.test(text[cut-1]) ? cut-1 : cut;
  }

  function* parts(source, language, at, onlyOne = at !== undefined) {
    for (const sentence of sentences(source,language)) {
      if (at !== undefined && sentence.end <= at) continue;
      let start = sentence.start;
      while (start < sentence.end) {
        const end = sentence.end-start <= maxLength ? sentence.end : splitPoint(source,start,sentence.end);
        const text = source.slice(start,end).replace(/\s+/gu,' ').trim();
        if (text) yield {text,start,end};
        start = end;
      }
      if (onlyOne) return;
    }
  }
  const api = {sentences,parts};
  if (typeof module !== 'undefined') module.exports = api;
  else window.LinguaSentences = api;
})();
