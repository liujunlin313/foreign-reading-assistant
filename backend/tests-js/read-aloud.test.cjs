const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');

const script = readFileSync(join(__dirname, '../app/static/assets/read-aloud.js'), 'utf8');
function reader({language='en', voices=[{lang:'en-US',name:'Samantha',localService:true}], blocks=['First. Next!', 'Finally.'], start=0, rejectPlay=false, cached=new Map()} = {}) {
  const spoken = [], controls = [], listeners = {}, messages = [], timers = new Map();
  const players=[],requests=[],revoked=[];
  const paragraphs = blocks.map((text, i) => ({
    textContent:text, dataset:{blockNo:String(i)}, classList:new Set(),
    getBoundingClientRect:() => ({top:i*20})
  }));
  for (const p of paragraphs) p.classList.remove = p.classList.delete;
  const area = {after:element=>messages.push(element), querySelectorAll:()=>paragraphs,
    getBoundingClientRect:()=>({top:0,bottom:90})};
  const speech = {getVoices:()=>voices, speak:utterance=>spoken.push(utterance), cancel() {}};
  const loc={kind:'book',id:'12',version_id:'v1',section:0,language,block_no:start};
  const window = {LinguaSentences:require('../app/static/assets/reading-sentences.js'),
    LinguaReadingVoices:require('../app/static/assets/reading-voices.js'),
    localStorage:{getItem:k=>cached.get(k),setItem:(k,v)=>cached.set(k,v)},
    speechSynthesis:speech, SpeechSynthesisUtterance:class { constructor(text) { this.text=text; } },
    LinguaReader:{location:()=>loc}, addEventListener:(name,fn)=>listeners[name]=fn};
  const document = {getElementById:id=>id==='readerContent'?area:{after:group=>controls.push(...group.children)},
    createElement:()=>({children:[],append(...items){this.children.push(...items);},setAttribute(){}}),
    addEventListener:(name,fn)=>listeners[name]=fn};
  const setTimeout = callback => {const id=Symbol();timers.set(id,callback);return id;};
  class Audio {
    constructor(){players.push(this);this.playCount=0;}
    async play(){
      this.playCount++;
      if (rejectPlay && this.playCount===1) throw Object.assign(Error(),{name:'NotAllowedError'});
    }
    pause(){} load(){} removeAttribute(){}
  }
  const fetch=async (url,options)=>{
    requests.push({url,...options});
    return {ok:true,blob:async()=>({})};
  };
  const URL={createObjectURL:()=> 'blob:'+requests.length,revokeObjectURL:url=>revoked.push(url)};
  vm.runInNewContext(script,{window,document,setTimeout,clearTimeout:id=>timers.delete(id),Audio,fetch,AbortController,URL});
  listeners['reader:opened']({detail:loc});
  return {spoken, paragraphs, toggle:controls[0], stop:controls[1], accent:controls[2], gender:controls[3], loc, status:messages[0], listeners,
    timers, players, requests, revoked};
}

test('speaks from the visible paragraph, chooses its language and ends on the last block', () => {
  const r=reader({language:'fr',voices:[{lang:'en-US'},{lang:'fr-FR'}],blocks:['Skipped','Bonjour! Salut.','Au revoir.'],start:1});
  r.toggle.onclick();
  assert.equal(r.spoken[0].voice.lang,'fr-FR');
  for(let i=0;i<3;i++) r.spoken[i].onend();
  assert.deepEqual(r.spoken.map(u=>u.text),['Bonjour!','Salut.','Au revoir.']);
  assert.equal(r.stop.hidden,true);
  assert.match(r.status.textContent,/完毕/);
});

test('pause keeps word position and late speech events cannot restart cancelled playback', () => {
  const r=reader({blocks:['Read this sentence slowly.','Next paragraph.']});
  r.toggle.onclick();
  const original=r.spoken[0];
  original.onboundary({charIndex:10});
  r.toggle.onclick(); original.onend();
  assert.equal(r.spoken.length,1);
  assert.equal(r.toggle.textContent,'继续朗读');
  r.toggle.onclick();
  const resumed=r.spoken[1];
  assert.equal(resumed.text,'sentence slowly.');
  r.listeners['reader:closed'](); resumed.onend();
  assert.equal(r.spoken.length,2);
  assert.equal(r.paragraphs[0].classList.has('reading-aloud'),false);
  r.toggle.onclick(); r.listeners['reader:opened'](); r.spoken[2].onend();
  assert.equal(r.stop.hidden,true);
  assert.equal(r.spoken.length,3);
});

test('uses the local site for uninstalled voices and resumes on mobile without resending text', async () => {
  const noMatch=reader({language:'ja',rejectPlay:true}); noMatch.toggle.onclick();
  await new Promise(setImmediate);
  assert.equal(noMatch.spoken.length,0);
  assert.equal(noMatch.requests[0].url,'/api/v1/reading/speech');
  assert.equal(JSON.parse(noMatch.requests[0].body).language,'ja');
  assert.match(noMatch.toggle.textContent,/继续/);
  noMatch.toggle.onclick();
  assert.equal(noMatch.players[0].playCount,2);
  assert.equal(noMatch.requests.length,1);
  noMatch.players[0].onended();
  await new Promise(setImmediate);
  assert.equal(noMatch.requests.length,2);
  noMatch.stop.onclick();
  assert.equal(noMatch.revoked.length,2);
});

test('silence or rejection from the device triggers site audio only once', () => {
  const pending=reader({voices:[],language:'fr'}); pending.toggle.onclick();
  assert.equal(pending.spoken[0].lang,'fr');
  [...pending.timers.values()][0]();
  pending.spoken[0].onerror({error:'voice-unavailable'});
  assert.equal(pending.requests.length,1);
  pending.stop.onclick();
  const unavailable=reader(); unavailable.toggle.onclick();
  unavailable.spoken[0].onerror({error:'voice-unavailable'});
  assert.equal(unavailable.requests.length,1);
});

test('four English profiles never silently substitute another accent or an unidentified voice',async()=>{
  const cached=new Map();
  const r=reader({voices:[{name:'Unknown',lang:'en-US',localService:true},{name:'Samantha',lang:'en-GB',localService:true}],cached});
  r.toggle.onclick();
  for(const [i,[accent,gender]] of [['en-US','female'],['en-GB','female'],['en-GB','male'],['en-US','male']].entries()){
    if(r.accent.value!==accent){r.accent.value=accent;r.accent.onchange();}
    if(r.gender.value!==gender){r.gender.value=gender;r.gender.onchange();}
    assert.deepEqual(JSON.parse(r.requests[i].body),{language:accent,voice_gender:gender,text:'First.'});
  }
  assert.equal(r.spoken.length,0);
  r.stop.onclick();
  assert.equal(reader({cached}).gender.value,'male');
  assert.equal(reader({language:'ja'}).accent.hidden,true);
});

test('selected sentence survives emoji offsets, voice changes and pause without advancing',async()=>{
  const text='😀 Intro. Dr. Smith paid $3.14. Last sentence.';
  const r=reader({blocks:[text],voices:[{name:'Samantha',lang:'en-US',localService:true}]});
  r.listeners['reader:speak-sentence']({detail:{...r.loc,text,start:Array.from(text.slice(0,text.indexOf('paid'))).length}});
  assert.equal(r.spoken[0].text,'Dr. Smith paid $3.14.');
  r.toggle.onclick();
  r.accent.value='en-GB';r.accent.onchange();
  assert.equal(r.requests.length,0);
  r.toggle.onclick();
  await new Promise(setImmediate);
  assert.equal(JSON.parse(r.requests[0].body).text,'Dr. Smith paid $3.14.');
  const oldEnd=r.players[0].onended;
  r.gender.value='male';r.gender.onchange();
  await new Promise(setImmediate);
  oldEnd();
  assert.equal(r.requests.length,2);
  r.players[1].onended();
  assert.equal(r.status.textContent,'本句朗读完毕。');
});
