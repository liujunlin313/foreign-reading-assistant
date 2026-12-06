/* 按语种、英语口音和音色匹配设备语音，为朗读选取可用声音。 */
(() => {
  'use strict';
  const tag = value => String(value || '').toLowerCase().replace(/_/g,'-');
  // The browser voice interface has a locale but no standard gender field.
  // Match only identifiable installed voices; the site supplies all four profiles.
  const names = {
    'en-GB': {male:/\b(George|Daniel|Oliver)\b/i, female:/\b(Hazel|Serena|Susan|Kate)\b/i},
    'en-US': {male:/\b(David|Mark|Alex|Tom)\b/i, female:/\b(Zira|Samantha|Joanna|Allison|Ava)\b/i}
  };
  function preferences(language, stored) {
    return {
      accent:['en-GB','en-US'].includes(stored?.accent) ? stored.accent :
        (tag(language)==='en-gb' ? 'en-GB' : 'en-US'),
      gender:stored?.gender==='male' ? 'male' : 'female'
    };
  }
  function choose(language, settings, voices) {
    const base = tag(language).split('-')[0];
    if (base === 'en') {
      const {accent,gender} = settings;
      const voice = voices.find(v => v.localService && tag(v.lang)===tag(accent) && names[accent][gender].test(v.name));
      return {language:accent, gender, voice, site:!voice};
    }
    const same = voices.filter(v => tag(v.lang).split('-')[0]===base);
    const voice = same.find(v => tag(v.lang)===tag(language)) || same.find(v => v.default) || same[0];
    return {language, voice, site:voices.length>0 && !voice};
  }
  const api = {preferences,choose};
  if (typeof module !== 'undefined') module.exports = api;
  else window.LinguaReadingVoices = api;
})();
