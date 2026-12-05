const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');
const source = readFileSync(join(__dirname, '../app/static/assets/reader-visits.js'), 'utf8');

test('page turns retain both positions and inactivity ends one reading interval', async () => {
  let clock=1000, serial=0, point=null;
  const events=[], handles=new Map(), timers=new Map(), storage=new Map();
  const listen=(name, callback)=>handles.set(name, callback);
  const reader={addEventListener:listen}, document={hidden:false,hasFocus:()=>true,addEventListener:listen,
    getElementById:()=>reader, createElement:()=>({}), querySelectorAll:()=>[]};
  const account={ready:Promise.resolve(),monitored:true,user:{id:'reader'}};
  const window={LinguaAccount:account,LinguaReader:{location:()=>point},addEventListener:listen};
  const context={window,document,navigator:{onLine:true},compactDesk:{matches:false},Date:{now:()=>clock*1000},
    sessionStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},
    setTimeout:fn=>{timers.set(++serial,fn);return serial;},clearTimeout:id=>timers.delete(id),
    LinguaBookmarks:{uuid:()=>String(++serial)},fetch:async(_,opts)=>{events.push(JSON.parse(opts.body));return {status:204};}};
  reader.append=()=>{};
  vm.runInNewContext(source,context);
  point={kind:'book',id:'42',title:'Reading',version_id:'a',section:2,block_no:0,movement:'open'};
  handles.get('reader:opened')({detail:point});clock+=10;
  handles.get('reader:closed')({detail:point});
  point={...point,block_no:30,movement:'page'};
  handles.get('reader:opened')({detail:point});
  clock+=95;
  for (const fn of [...timers.values()]) fn();
  handles.get('reader:closed')({detail:point});
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(events.map(x=>x.action),['open','interval','page','interval']);
  assert.equal(events[2].from_block,0);assert.equal(events[2].block_no,30);
  assert.equal(events[3].occurred_at-events[3].started_at,90);
});
