const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');
const script = readFileSync(join(__dirname,'../app/static/assets/discovery.js'),'utf8');

class Element {
  constructor() { this.children=[]; this.attributes={}; this.dataset={}; this.options=[]; this.textContent=''; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=nodes; }
  setAttribute(name,value) { this.attributes[name]=value; }
}
function shelf(fetch) {
  const elements = new Map(), handlers={}, calls=[], opened=[];
  function get(id) {
    if (!elements.has(id)) elements.set(id,new Element());
    return elements.get(id);
  }
  const document={getElementById:get,createElement:()=>new Element(),
    addEventListener:(name,handler)=>{handlers[name]=handler;},dispatchEvent:()=>{}};
  const request=async(url,opts)=>{
    calls.push(url);
    if (url.includes('/articles/search?')) return {articles:[]};
    if (url.endsWith('/editions/languages')) return {sources:[]};
    return fetch(url,opts);
  };
  vm.runInNewContext(script,{document,request,API:'/api/v1',LinguaAccount:{user:{id:'reader'}},
    LinguaReader:{open:target=>{opened.push(target);}},loadArticles:()=>{},URLSearchParams,Event,AbortController,setTimeout,clearTimeout});
  const search=(q,local,filters={})=>handlers['desk:search']({detail:{
    filters:{q,language:'',topic:'',difficulty:'',...filters},local:Promise.resolve(local)}});
  return {get,search,calls,opened};
}
const edition={id:44747,title:'The Red and the Black',kind:'book',language:'en',source_name:'Project Gutenberg'};

test('a local book keeps external sources idle until the reader presses plus',async()=>{
  const s=shelf(async()=>({items:[edition]}));
  await s.search('redandblack',[[],[edition]]);
  assert.equal(s.calls.some(url=>url.includes('/discover?')),false);
  const more=s.get('onlineSearch');
  assert.equal(more.textContent,'＋'); assert.equal(more.attributes['aria-label'],'查找更多在线结果');
  await more.onclick();
  assert.equal(s.calls.filter(url=>url.includes('/discover?')).length,1);
  assert.equal(s.get('onlineHits').children.length,0); // Downloaded edition already on the shelf.
});

test('a miss automatically discovers books and the selected ID opens after acquisition',async()=>{
  const s=shelf(async(url,options)=>{
    if (url.includes('/discover?')) {
      assert.equal(new URL(url,'http://local').searchParams.get('language'),'en');
      return {items:[edition]};
    }
    assert.equal(url,'/api/v1/library/books/44747/acquire'); assert.equal(options.method,'POST');
    return {book:{id:44747, language:'en'}};
  });
  await s.search('blackandred',[[],[]],{language:'en'});
  const card=s.get('onlineHits').children[0];
  assert.equal(card.children[0].textContent,edition.title);
  await card.children.find(e=>e.textContent==='获取并阅读').onclick();
  assert.equal(s.opened[0].kind,'book'); assert.equal(s.opened[0].id,44747);
});

test('stale source results cannot replace the new query, and a failed source offers retry',async()=>{
  let finish, started;
  const pending=new Promise(resolve=>{started=resolve;});
  const s=shelf(async url=>{
    if (url.includes('first')) { started(); return new Promise(resolve=>{finish=resolve;}); }
    throw Error('source unavailable');
  });
  const first=s.search('first',[[],[]]); await pending;
  await s.search('second',[[],[]]); finish({items:[edition]}); await first;
  assert.equal(s.get('onlineHits').children.length,0);
  assert.match(s.get('onlineStatus').textContent,/暂未响应/);
  assert.equal(s.get('onlineSearch').textContent,'重试联网查找');
  assert.equal(s.get('onlineSearch').disabled,false);
});
