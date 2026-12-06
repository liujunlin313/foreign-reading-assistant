/* 在主机管理会话中查询账号、登录设备和密码恢复入口。 */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  let offset = 0, query = '', selected = null, eventOffset = 0, listRequest = 0;
  let pulse, expires;
  const ticket = location.hash.slice(1);
  if (location.hash) history.replaceState(null, '', location.pathname);
  const time = value => new Date(value * 1000).toLocaleString();
  function lock(message) {
    listRequest++;
    selected = null;
    clearInterval(pulse);
    clearTimeout(expires);
    if (el('details').open) el('details').close();
    el('code').textContent = '';
    el('rows').replaceChildren();
    el('events').replaceChildren();
    el('accounts').hidden = el('logout').hidden = true;
    el('status').textContent = message;
  }
  async function api(path, payload) {
    const options = {cache:'no-store'};
    if (payload !== undefined) Object.assign(options, {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
    const res = await fetch('/admin/api/' + path, options);
    const body = await res.json();
    if (!res.ok) {
      const msg = typeof body.detail === 'string' ? body.detail : '操作失败，请重试';
      if (res.status === 401) lock(msg);
      throw Error(msg);
    }
    return body;
  }
  function node(tag, text) {
    const n = document.createElement(tag);
    n.textContent = text; return n;
  }
  async function list() {
    const version = ++listRequest;
    const result = await api('users?' + new URLSearchParams({q:query, offset}));
    if (version !== listRequest) return;
    clearTimeout(expires);
    expires = setTimeout(()=>lock('管理会话已结束，请在主机运行 admin.ps1'), Math.max(0, result.expires_at*1000 - Date.now()));
    el('status').textContent = '登录记录保留 90 天，来源 IP 和设备在登录时记录。';
    el('accounts').hidden = el('logout').hidden = false;
    el('rows').replaceChildren();
    for (const u of result.items) {
      const tr = document.createElement('tr');
      for (const value of [u.username, u.has_password ? '已设置' : '未设置', u.latest ? time(u.latest.at) : '暂无记录',
                           u.latest?.ip || '—', u.latest?.device || '—']) tr.append(node('td', value));
      const cell = document.createElement('td'), view = node('button','查看');
      view.setAttribute('aria-label','查看 ' + u.username);
      view.onclick = () => detail(u); cell.append(view); tr.append(cell); el('rows').append(tr);
    }
    el('count').textContent = result.total ? (offset+1)+'–'+(offset+result.items.length)+' / '+result.total+' 个账号' : '没有匹配的账号';
    el('prev').disabled = offset === 0;
    el('next').disabled = offset + result.items.length >= result.total;
  }
  function refresh() { list().catch(e=>{ el('status').textContent = e.message; }); }
  el('search').onsubmit = e => { e.preventDefault(); offset=0; query=el('query').value.trim(); refresh(); };
  el('prev').onclick = () => { offset=Math.max(0,offset-25); refresh(); };
  el('next').onclick = () => { offset+=25; refresh(); };
  async function events() {
    const account=selected;
    el('more').disabled = true;
    try {
      const data=await api('users/'+encodeURIComponent(account.id)+'/history?offset='+eventOffset);
      if (selected !== account) return;
      for (const entry of data.items) {
        const line=document.createElement('div'); line.className='event';
        line.append(node('strong', time(entry.at)+(entry.action === 'register'?' · 注册并登录':' · 登录')),
                    node('small',entry.ip+'　'+entry.device));
        el('events').append(line);
      }
      eventOffset+=data.items.length;
      el('detailStatus').textContent=eventOffset ? '登录记录' : '暂无登录记录。下次登录后，这里会显示来源 IP 和设备。';
      el('more').hidden=!data.has_more;
    } catch(e) { if(selected===account) el('detailStatus').textContent=e.message; }
    finally { if(selected===account) el('more').disabled=false; }
  }
  function detail(account) {
    selected=account; eventOffset=0;
    el('title').textContent=account.username; el('events').replaceChildren();
    el('more').hidden=true; el('detailStatus').textContent='正在读取…';
    el('recovery').hidden=!account.has_password; el('code').textContent='';
    el('issue').disabled=false; el('details').showModal(); void events();
  }
  el('more').onclick=events;
  el('issue').onclick=async()=>{
    const account=selected;
    el('issue').disabled=true;
    try {
      const data=await api('users/'+encodeURIComponent(account.id)+'/recovery-code',{});
      if(selected===account) el('code').textContent=data.code+'　（10 分钟有效）';
    } catch(e) { if(selected===account) el('detailStatus').textContent=e.message; }
    finally { if(selected===account) el('issue').disabled=false; }
  };
  el('details').addEventListener('close',()=>{selected=null;el('code').textContent='';el('events').replaceChildren();});
  el('close').onclick=()=>el('details').close();
  el('logout').onclick=async()=>{try{await api('logout',{});lock('已退出管理。');}catch(e){el('status').textContent=e.message;}};
  async function open() {
    if(ticket) await api('enter',{ticket});
    await list();
    const heartbeat=()=>fetch('/api/v1/system/presence',{method:'POST',headers:{'X-Reader-Page':'1'},credentials:'omit'}).catch(()=>{});
    heartbeat();
    pulse=setInterval(heartbeat,20000);
  }
  open().catch(e=>lock(e.message));
})();
