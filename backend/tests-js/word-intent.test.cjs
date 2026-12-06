const test = require('node:test');
const assert = require('node:assert/strict');
const {target,referenceWord} = require('../app/static/assets/word-intent.js');

test('recognises lexical questions and excludes coreference and paragraph analysis', () => {
  for (const q of ['river是什么意思？','what does river mean?', '解释一下 river','“river”的词义是什么？'])
    assert.equal(target(q), 'river');
  assert.equal(target('这个词怎么用？', 'bank'), 'bank');
  assert.equal(target('这个词算什么？', 'bank'), 'bank');
  assert.equal(target('bank 在这里是什么意思？请用一句中文解释。'), 'bank');
  assert.equal(target('这里的 it 代指什么？', 'it'), null);
  assert.equal(target('解释这段长难句', 'bank'), null);
  assert.equal(target('What does it mean?', 'it'), 'it');
  assert.ok(referenceWord('It'));
  assert.ok(!referenceWord('Italy'));
  assert.ok(!referenceWord('WHO'));
});
