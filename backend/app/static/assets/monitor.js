/* 在独立监控会话中增量读取行为记录，并按需展开问答详情。 */
(() => {
  const get = id => document.getElementById(id);
  const base = '/monitor/admin/activity';
  const date = new Intl.DateTimeFormat('zh-CN', {year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false});
  const time = n => date.format(new Date(n*1000));
  const duration = ms => (ms / 1000).toFixed(2)+' 秒';
  let first = 0, last = 0, timer, generation = 0, loadingOlder = false, presenceStarted = false;
  function node(tag, text, cls) {
    const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e;
  }
  function render(row) {
    const li = node('li'), meta = node('div', null, 'meta'), detail = row.details;
    li.dataset.id = String(row.id);
    for (const text of [time(row.at), row.reader || '游客', row.ip, row.device]) meta.append(node('span',text));
    const label = node('p', null, 'event'); label.append(node('strong',row.action),document.createTextNode(row.target));
    li.append(meta,label);
    const fact = text => li.append(node('p',text,'fact'));
    const position=(section,block)=>(detail.kind==='book' ? '第 '+(section+1)+' 节 · ' : '')+'第 '+(block+1)+' 段';
    if (detail.section != null && detail.block_no != null) fact(
      (detail.from_block!=null ? position(detail.from_section,detail.from_block)+' → ' : '')+position(detail.section,detail.block_no));
    if (detail.started_at != null) fact(time(detail.started_at)+' 至 '+time(row.at)+' · '+(row.at-detail.started_at)+' 秒');
    if (detail.term) {fact('选词　'+detail.term); fact('释义　'+(detail.definition || '暂无释义'));}
    if (detail.question) {
      fact('问题　'+detail.question);
      const calls=detail.calls || [];
      const sum = key => calls.every(c=>Number.isInteger(c[key])) ? calls.reduce((n,c)=>n+c[key],0) : '未返回';
      fact('请求耗时 '+duration(detail.elapsed_ms)+' · 模型调用 '+calls.length+' 次 · 模型用时 '+duration(calls.reduce((n,c)=>n+c.ms,0)));
      fact('输入 '+sum('prompt_tokens')+' / 输出 '+sum('completion_tokens')+' / 合计 '+sum('total_tokens')+' token');
      if (detail.answer) {
        const fold=node('details'); fold.append(node('summary','查看完整回答'),node('p',detail.answer)); li.append(fold);
      }
      if (detail.error) fact('未完成　'+detail.error);
    }
    if (row.status>=400) fact('请求状态　'+row.status);
    return li;
  }
  async function api(path, opts={}) {
    const result = await fetch(base+path, {cache:'no-store', ...opts});
    if (!result.ok) {
      const error=new Error((await result.json().catch(()=>({}))).detail || '监控连接失败');
      error.status=result.status; throw error;
    }
    return result.json();
  }
  function signIn(message='') {
    generation++; clearTimeout(timer); last=first=0;
    get('feed').replaceChildren(); get('journal').hidden=get('logout').hidden=true; get('login').hidden=false;
    get('message').textContent=message; get('password').value='';
  }
  function showFeed() {
    get('login').hidden=true; get('journal').hidden=get('logout').hidden=false;
    if (!presenceStarted) {
      presenceStarted=true; const s=document.createElement('script'); s.src='/assets/presence.js'; document.head.append(s);
    }
  }
  async function poll(epoch, initial=false) {
    let delay=3000;
    try {
      const {items}=await api('/events'+(initial?'':'?after='+last));
      if(epoch!==generation)return;
      showFeed();
      const viewport=get('viewport'),follow=initial || viewport.scrollHeight-viewport.scrollTop-viewport.clientHeight<45;
      if(initial){get('feed').replaceChildren();get('earlier').disabled=items.length<80;}
      if(items.length){
        get('feed').append(...items.map(render));
        if(!first)first=items[0].id;
        last=items[items.length-1].id;
        if(follow){
          const feed=get('feed');
          while(feed.children.length>500)feed.firstElementChild.remove();
          const retained=Number(feed.firstElementChild.dataset.id);
          if(retained>first){first=retained;get('earlier').disabled=false;}
          viewport.scrollTop=viewport.scrollHeight;
        }
        if(items.length===80)delay=0;
      }
      get('empty').hidden=Boolean(first);get('live').textContent='实时更新';get('message').textContent='';
    } catch(error) {
      if(epoch!==generation)return;
      if(error.status===401){signIn();return;}
      get('message').textContent=error.message;get('live').textContent='正在重连';delay=5000;
    }
    if(epoch===generation)timer=setTimeout(()=>poll(epoch,initial&&!first&&!get('login').hidden),delay);
  }
  get('credentials').onsubmit=async e=>{
    e.preventDefault();
    try {
      await api('/login',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({username:get('username').value,password:get('password').value})});
      get('password').value=''; void poll(++generation,true);
    } catch(error){get('message').textContent=error.message;}
  };
  get('logout').onclick=async()=>{try{await api('/logout',{method:'POST'});signIn();}catch(error){get('message').textContent=error.message;}};
  get('earlier').onclick=async()=>{
    if(loadingOlder || !first)return;
    const epoch=generation;loadingOlder=true;
    try{
      const {items}=await api('/events?before='+first);if(epoch!==generation)return;
      const v=get('viewport'),height=v.scrollHeight;get('feed').prepend(...items.map(render));
      if(items.length)first=items[0].id;
      v.scrollTop+=v.scrollHeight-height;get('earlier').disabled=items.length<80;
    }catch(error){if(error.status===401)signIn();else get('message').textContent=error.message;}
    finally{loadingOlder=false;}
  };
  get('latest').onclick=()=>{const v=get('viewport');v.scrollTop=v.scrollHeight;};
  void poll(generation,true);
})();
