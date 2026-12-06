/* 展示到期词卡，并在反馈得到服务端确认前保留其事件标识。 */
(() => {
  'use strict';
  const dialog=document.getElementById('reviewsDialog');
  const card=document.getElementById('reviewCard'),status=document.getElementById('reviewStatus');
  let current,queue=[],revealed=false,submitting=false;
  const make=(tag,text,cls)=>{const n=document.createElement(tag);n.textContent=text;if(cls)n.className=cls;return n;};
  function action(text,fn){const n=make('button',text,'study-button');n.type='button';n.onclick=fn;return n;}
  function render(){
    card.replaceChildren();current=queue[0];revealed=false;
    if(!current){status.textContent='今天的复习已完成。';return;}
    status.textContent='剩余 '+queue.length+' 个待复习词';
    card.append(make('h3',current.term));
    if(current.context)card.append(make('blockquote',current.context));
    card.append(action('查看释义并评分',()=>{
      if(revealed)return;revealed=true;
      card.lastElementChild.remove();
      card.append(make('p',current.definition||'暂无已保存的释义'));
      const controls=make('div','','study-actions');card.append(controls);
      for(const [rating,label] of [['again','忘记'],['hard','模糊'],['good','记住']])controls.append(action(label,()=>submit(rating)));
      if(current.location)controls.append(action('查看原文',async()=>{
        dialog.close();
        try{await LinguaWordbook.jump(current.location,current.location.surface||current.term);}
        catch(error){dialog.showModal();status.textContent=error.message;}
      }));
    }));
  }
  async function send(payload){
    return request(API+'/learning/reviews/submit',{method:'POST',headers:{'Content-Type':'application/json','X-Lingua-User':LinguaAccount.user.id},body:JSON.stringify(payload)});
  }
  async function submit(rating){
    if(submitting||!current)return;
    submitting=true;
    // 重试沿用上次的事件 ID 和排期版本，避免两台设备把同一张卡推进两次。
    const key=LinguaAccount.key('review-pending');
    const pending=LinguaAccount.read(key)||{id:current.id,rating,event_id:LinguaBookmarks.uuid(),schedule_key:current.schedule_key,
      timezone_name:Intl.DateTimeFormat().resolvedOptions().timeZone,utc_offset_minutes:-new Date().getTimezoneOffset()};
    LinguaAccount.save(key,pending);
    try{
      const result=await send(pending);localStorage.removeItem(key);queue.shift();
      if(!queue.length)queue=(await request(API+'/learning/reviews/today')).items;
      render();
      if(result.mastered){
        document.dispatchEvent(new Event('wordbook:changed'));
        status.textContent='已掌握，已移出生词本。 '+status.textContent;
      }
    }
    catch(error){status.textContent='未确认提交，重试会保留同一次评分。 '+error.message;}
    finally{submitting=false;}
  }
  document.getElementById('openReviews').onclick=async()=>{
    if(!LinguaAccount.user){LinguaAccount.show();return;}
    dialog.showModal();card.replaceChildren();status.textContent='正在读取今日复习…';
    try{
      const key=LinguaAccount.key('review-pending'),pending=LinguaAccount.read(key);
      if(pending){await send(pending);localStorage.removeItem(key);}
      queue=(await request(API+'/learning/reviews/today')).items;render();
    }catch(error){status.textContent=error.message;}
  };
})();
