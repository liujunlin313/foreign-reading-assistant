/* 读取当前会话并在账号切换时隔离本地学习状态。 */
(() => {
  'use strict';
  const dialog = document.getElementById('accountDialog');
  const form = document.getElementById('accountForm');
  const fields = document.getElementById('accountFields');
  const state = document.getElementById('accountMessage');
  const button = document.getElementById('accountButton');
  const actions = document.getElementById('accountActions');
  const forms = {
    login: ['登录','进入工作台','/auth/login',['username','password']],
    register: ['创建账号','创建并登录','/auth/register',['username','password']],
    claim: ['认领旧电脑书库','激活并进入旧书库','/auth/register',['username','password','claim_code']],
    bind: ['绑定邮箱','发送验证码','/auth/email/request',['email','password']],
    verify: ['验证邮箱','确认绑定','/auth/email/verify',['email','code']],
    reset: ['找回密码','发送验证码','/auth/password/request',['email']],
    recover: ['用管理员恢复码重置密码','保存新密码','/auth/password/recover',['username','recovery_code','new_password']],
    confirm: ['重置密码','保存新密码','/auth/password/reset',['email','code','new_password']]
  };
  const captions = {username:'用户名',password:'密码',claim_code:'原电脑生成的书库认领码',email:'邮箱',code:'邮件中的 8 位验证码',new_password:'新密码'};
  let user = null, mode = 'login', email = '', smtp = false;
  let portraitVersion = 0;
  let monitored = localStorage.getItem('lingua.monitored') === '1';
  function applyAvatar(avatar) {
    if (!user) return;
    portraitVersion++;
    user.avatar = avatar;
    LinguaAvatar.badge(button, user);
    const key = 'lingua.user.' + user.id + '.offline-auth';
    const cached = read(key);
    if (cached?.user?.id === user.id) save(key, {...cached,user});
    sessionStorage.setItem('lingua.session', JSON.stringify(user));
  }
  async function refreshAvatar() {
    if (!user || document.hidden) return;
    const id = user.id, version = portraitVersion;
    try {
      const response = await fetch(API + '/auth/me', {cache:'no-store'});
      if (!response.ok) return;
      const {user: fresh} = await response.json();
      if (fresh?.id === id && user?.id === id && version === portraitVersion &&
          fresh.avatar?.url !== user.avatar?.url) {
        applyAvatar(fresh.avatar);
        if (dialog.open && mode === 'manage') panel(mode);
      }
    } catch { /* The last confirmed portrait remains available offline. */ }
  }
  document.addEventListener('visibilitychange', refreshAvatar);
  function node(tag, value) {
    const el = document.createElement(tag);
    el.textContent = value;
    return el;
  }
  function action(label, callback) {
    const b = node('button',label);
    b.className='soft'; b.type='button'; b.onclick=callback;
    actions.append(b);
  }
  function panel(next) {
    mode=next; state.textContent=''; fields.replaceChildren(); actions.replaceChildren();
    const submit=form.querySelector('[type=submit]');
    submit.hidden=next==='manage';
    if(next==='manage') {
      document.getElementById('accountTitle').textContent='账号设置';
      fields.append(LinguaAvatar.picker(user, applyAvatar));
      fields.append(node('p',user.username),node('p',user.email || '尚未绑定恢复邮箱'));
      action(user.email?'更换绑定邮箱':'绑定邮箱',()=>panel('bind'));
      action('认领旧电脑书库',()=>panel('claim'));
      action('退出登录',logout);
      return;
    }
    const [heading, CTA, , names] = forms[next];
    document.getElementById('accountTitle').textContent=heading; submit.textContent=CTA;
    for(const name of names){
      const label=node('label',name==='recovery_code'?'管理员给你的恢复码':captions[name]), input=document.createElement('input');
      label.className='field-label'; input.className='field'; input.name=name; input.required=true;
      input.type=name==='email'?'email':name.includes('password')?'password':'text';
      const creating = ['register','claim'].includes(next);
      input.autocomplete={email:'email',username:'username',code:'one-time-code',password:creating?'new-password':'current-password',new_password:'new-password'}[name]||'off';
      if(name==='email') input.value=email;
      if(name==='code'){input.inputMode='numeric';input.pattern='[0-9]{8}';}
      if((creating && name==='password') || name==='new_password') input.minLength=10;
      if(creating&&name==='username'){input.minLength=3;input.maxLength=40;}
      label.append(input);fields.append(label);
    }
    if(next==='register') fields.append(node('small','密码至少 10 个字符。绑定邮箱后可找回密码。'));
    if(next==='claim') fields.append(node('small','为旧书库设置独立的用户名和密码。成功后将切换到原书库账号。'));
    if(['bind','reset'].includes(next)&&!smtp) state.textContent='本站尚未配置发信服务。请联系管理员启用邮件投递。';
    if(next==='login'){action('创建账号',()=>panel('register'));action('忘记密码',()=>panel('reset'));action('认领旧书库',()=>panel('claim'));}
    if(next==='claim')action('返回',()=>panel(user?'manage':'login'));
    if(next==='reset')action('使用管理员恢复码',()=>panel('recover'));
    if(['register','reset','recover','confirm'].includes(next))action('返回登录',()=>panel('login'));
    if(next==='verify')action('重新发码',()=>panel('bind'));
    if(next==='confirm')action('重新发码',()=>panel('reset'));
  }
  function show(){panel(user?'manage':'login');if(!dialog.open)dialog.showModal();}
  button.onclick=show;
  document.getElementById('accountClose').onclick=()=>dialog.close();
  async function clearAccount(id){
    if(!id)return;
    const prefix='lingua.user.'+id+'.';
    for(const k of Object.keys(localStorage)) if(k.startsWith(prefix)) localStorage.removeItem(k);
    sessionStorage.removeItem('lingua.session');
    sessionStorage.removeItem('lingua.welcomed.'+id);
    await window.LinguaOffline?.clearUser(id).catch(()=>{});
  }
  async function call(path,payload){
    const response=await fetch(API+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const result=await response.json().catch(()=>({}));
    if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'操作失败，请检查输入后重试');
    return result;
  }
  async function logout(){
    const id=user?.id;
    try{
      window.LinguaReader?.close();
      await call('/auth/logout',{});
      await clearAccount(id);
      localStorage.setItem('lingua.actor','');
      location.reload();
    }catch(error){state.textContent=error.message;}
  }
  form.onsubmit=async event=>{
    event.preventDefault();
    const payload=Object.fromEntries(new FormData(form)); if(!payload.claim_code)delete payload.claim_code;
    const submit=form.querySelector('[type=submit]');
    submit.disabled=true;state.textContent='';
    try{
      const result=await call(forms[mode][2],payload);
      if(['login','register','claim'].includes(mode)){
        if(user && user.id!==result.user.id)await clearAccount(user.id);
        sessionStorage.removeItem('lingua.welcomed.'+result.user.id);
        sessionStorage.removeItem('lingua.guest-browsing');
        localStorage.setItem('lingua.actor',result.user.id);
        location.reload();
      }else if(mode==='bind'||mode==='reset'){
        email=payload.email; panel(mode==='bind'?'verify':'confirm');
        state.textContent='请查看邮箱并填写验证码。';
      }else if(mode==='verify'){
        user.email=payload.email;panel('manage');state.textContent='邮箱已绑定。';
      }else{panel('login');state.textContent='密码已重置，请重新登录。';}
    }catch(error){state.textContent=error.message;}finally{submit.disabled=false;}
  };
  function storageKey(s){return user?'lingua.user.'+user.id+'.'+s:null;}
  function read(key){try{return JSON.parse(localStorage.getItem(key));}catch{return null;}}
  function save(key,value){if(key)localStorage.setItem(key,JSON.stringify(value));}
  async function boot(){
    const last=localStorage.getItem('lingua.actor');
    let verified=false;
    try{
      const response=await fetch(API+'/auth/me',{cache:'no-store'});
      if(!response.ok){
        throw Error('无法核实账号');
      }
      const me=await response.json();user=me.user;smtp=me.email_delivery_configured;
      monitored = Boolean(me.monitoring_enabled);
      localStorage.setItem('lingua.monitored', monitored ? '1' : '0');
      verified=true;
      if(last&&last!==user?.id)await clearAccount(last);
      if(user){sessionStorage.setItem('lingua.session',JSON.stringify(user));
        save('lingua.user.'+user.id+'.offline-auth',{user,until:Date.now()+86400000});}
      localStorage.setItem('lingua.actor',user?.id||'');
    }catch{
      const offline=last&&read('lingua.user.'+last+'.offline-auth');
      if(offline?.until>Date.now() && offline.user?.id===last && localStorage.getItem('lingua.actor')===last)user=offline.user;
    }
    LinguaAvatar.badge(button, user);
    if(verified && !user && !sessionStorage.getItem('lingua.guest-browsing')){
      show();
      dialog.addEventListener('close',()=>sessionStorage.setItem('lingua.guest-browsing','1'),{once:true});
    }
    document.dispatchEvent(new CustomEvent('lingua:identity',{detail:user}));
    return user;
  }
  const ready=boot();
  window.LinguaAccount={get user(){return user;},get monitored(){return monitored;},ready,show,key:storageKey,read,save};
  window.addEventListener('storage',event=>{if(event.key==='lingua.actor'&&(event.newValue||'')!==(user?.id||''))location.reload();});
})();
