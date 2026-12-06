const {test} = require('node:test');
const assert = require('node:assert/strict');
const {parts} = require('../app/static/assets/reading-sentences.js');
const spoken = (source,lang='en',at) => [...parts(source,lang,at)].map(p=>p.text);

test('English abbreviations, initials, numbers and dialogue retain natural sentence boundaries',()=>{
  for (const list of [
    ['Dr. Smith met J. R. Brown in the U.S. Navy.', 'They paid $3.14.'],
    ['She lived in the U.S.', 'She left at 7 p.m.', 'Next came dinner.'],
    ['See Fig. 2 in vol. 3.', 'Compare e.g. Tables 3 and 4.'],
    ['“Ready?” she asked.', '“Yes!”', 'They left.'],
    ['“Wait!” Alice whispered.', 'Then, “All right.”'],
    ['Visit https://a.example.org/x?v=1.', 'Email a.b@example.org.'],
    ['He earned a Ph.D.', 'He teaches English.'],
    ['He earned a Ph.D.', 'Alice started work.'],
    ['They met in Washington, D.C.', 'Markets rallied.'],
    ['See Fig. S1 for the results.', 'Compare Eq. (2).'],
    ['Meet me at 7 a.m. Monday morning.', 'They left early.'],
  ]) assert.deepEqual(spoken(list.join(' ')), list);
  assert.deepEqual(spoken('We went\nhome.  Then ate.'),['We went home.','Then ate.']);
  assert.deepEqual(spoken('First heading\n\nSecond heading'),['First heading','Second heading']);
  assert.deepEqual(spoken('「好！」她说。下一句。','zh').join(''), '「好！」她说。下一句。');
});

test('selected DOM offset locates the whole sentence; transport splits only unusually long sentences',()=>{
  const text='😀 A preface.  Dr. Reed paid $3.14.  Next.';
  assert.deepEqual(spoken(text,'en',text.indexOf('paid')),['Dr. Reed paid $3.14.']);
  const ordinary='A long ordinary sentence with '+ 'many words '.repeat(30)+'and a conclusion.';
  assert.deepEqual(spoken(ordinary),[ordinary]);
  const long='The river ran near the forest; '.repeat(83)+'then it stopped.';
  const chunks=spoken(long);
  assert.ok(chunks.every(c=>c.length<=1200));
  assert.equal(chunks.join(' '), long);
  assert.deepEqual([...parts(text,'en',text.indexOf('paid'),false)].map(p=>p.text),['Dr. Reed paid $3.14.','Next.']);
  const token='😀'.repeat(1600);
  assert.equal(spoken(token).join(''),token);
});
