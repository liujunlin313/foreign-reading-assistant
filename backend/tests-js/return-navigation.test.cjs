const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');

async function visit(search) {
  const requests = [];
  const user = {id: 'returning-reader'};
  const window = {
    location: {search},
    LinguaAccount: {user, ready: Promise.resolve(user), key: () => null},
    addEventListener() {}
  };
  const context = vm.createContext({
    window, URLSearchParams,
    document: {getElementById: () => ({})},
    sessionStorage: {getItem: () => null, setItem() {}},
    fetch: async url => {
      requests.push(url);
      return {ok: true, json: async () => ({visit: null})};
    }
  });
  for (const name of ['bookmarks.js', 'welcome.js']) {
    const code = readFileSync(join(__dirname, '../app/static/assets', name), 'utf8');
    vm.runInContext(code, context, {filename: name});
  }
  await new Promise(resolve => setImmediate(resolve));
  return {target: window.LinguaBookmarks.sharedTarget(), requests};
}

test('a shared article opens at its explicit paragraph without invoking the welcome card', async () => {
  const {target, requests} = await visit('?kind=article&id=a&version_id=v&block_no=15&paragraph_id=p');
  assert.equal(target.id, 'a');
  assert.equal(target.paragraph_id, 'p');
  assert.equal(target.version_id, 'v');
  assert.equal(target.block_no, 15);
  assert.deepEqual(requests, []);
});

test('home visits and incomplete links still check for a previous reading session', async () => {
  for (const search of ['', '?kind=book']) {
    const {target, requests} = await visit(search);
    assert.equal(target, null);
    assert.deepEqual(requests, ['/api/v1/reading/last-visit']);
  }
});
