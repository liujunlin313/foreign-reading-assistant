/* 区分询问词义与询问指代，决定问答中的某个词是否应计入生词。 */
(() => {
  const referenceWords = /^(it|its|itself|this|that|these|those|he|him|his|she|her|hers|they|them|their|theirs|which|who|whom|它|其|这|那)$/iu;
  const referenceQuestion = /(?:指代|代指|指的是|指什么|指谁|指向谁|先行词|refer(?:s|red)?\s+to|antecedent|stand[s]?\s+for\s+here)/iu;
  const meaning = /(?:什么意思|什么含义|词义|词意|释义|翻译|怎么理解|怎么用|怎么读|什么词性|是什么词|算什么词|这个词(?:算|是)什么|用法|解释|讲解|含义|意思|meaning|mean\b|define\b|definition|translate|pronounce|part of speech)/iu;
  const quoted = /[‘“「『"\x60]([^’”」』"\x60]{1,100})[’”」』"\x60]|(?:^|\s)'([^']{1,100})'(?:\s|$)/u;
  function target(question, selected) {
    if (referenceQuestion.test(question) || !meaning.test(question) ||
        /(?:这段|段落|长难句|主干|summariz|this paragraph)/iu.test(question)) return null;
    const quote = question.match(quoted);
    const explicit = quote?.[1] || quote?.[2] ||
      question.match(/(?:what\s+(?:does|do)\s+)(.{1,100}?)\s+mean\b/iu)?.[1] ||
      question.match(/(?:meaning of|define|translate)\s+([\p{L}][\p{L}\p{M}'’ -]{0,99})/iu)?.[1] ||
      question.match(/([\p{Script=Latin}][\p{Script=Latin}\p{M}'’ -]{0,90}?)\s*(?:(?:这个词|这个短语|一词|在这里|在文中|是|的)\s*)*(?:什么意思|什么含义|含义|意思|怎么用|怎么读|是什么词|算什么词|怎么理解)/iu)?.[1] ||
      question.match(/(?:解释|翻译|讲解)(?:一下)?\s*([\p{Script=Latin}][\p{Script=Latin}\p{M}'’ -]{0,90})/iu)?.[1];
    return (explicit || selected || '').trim() || null;
  }
  const api = {target, referenceQuestion: question => referenceQuestion.test(question),
    referenceWord: word => !/^[A-Z]{2,}$/.test(word) && referenceWords.test(word)};
  if (typeof module !== 'undefined') module.exports = api;
  else window.LinguaWordIntent = api;
})();
