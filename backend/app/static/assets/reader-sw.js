/* 缓存阅读器的公共界面资源；私人正文由账号范围内的离线模块管理。 */
const CACHE='lingua-public-reader-v23';
const FILES=['/', '/assets/workspace.css','/assets/pane-sizes.js','/assets/workspace.js','/assets/assistant-display.js','/assets/account/avatar.js','/assets/account/avatar.css','/assets/welcome.css','/assets/welcome.js','/assets/presence.js', '/assets/reader.css','/assets/learning.css','/assets/account.js','/assets/bookmarks.js','/assets/reader.js','/assets/discovery.js','/assets/catalog.js','/assets/activity.js','/assets/wordbook.js','/assets/translations.js','/assets/offline.js','/assets/review.js','/assets/shelf.js','/assets/insights.js',
  '/assets/word-intent.js','/assets/word-shadows.js','/assets/reader-visits.js','/assets/reading-sentences.js','/assets/reading-voices.js','/assets/read-aloud.js',
  '/assets/sentence-analysis.js','/assets/sentence-analysis.css', ...Array.from({length:10},(_,i)=>'/assets/account/identicons/'+i+'.png')];
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(FILES)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
  for(const name of await caches.keys()) if(name.startsWith('lingua-public-reader-')&&name!==CACHE)await caches.delete(name);
  await self.clients.claim();
})()));
self.addEventListener('fetch',event=>{
  const url=new URL(event.request.url);
  if(event.request.method!=='GET'||url.origin!==self.location.origin||!FILES.includes(url.pathname))return;
  event.respondWith((async()=>{
    const cache=await caches.open(CACHE);
    try {
      const fresh=await fetch(event.request);
      if(fresh.ok)await cache.put(url.pathname,fresh.clone());
      return fresh;
    } catch(error){
      return (await cache.match(url.pathname)) || Response.error();
    }
  })());
});
