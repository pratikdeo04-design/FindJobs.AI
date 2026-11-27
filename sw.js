self.addEventListener("install", e => self.skipWaiting());
self.addEventListener("fetch", e => {   // only the app shell is cached; job data always comes live from your PC
  if (new URL(e.request.url).pathname === "/") e.respondWith(fetch(e.request).then(r => { caches.open("s").then(c => c.put("/", r.clone())); return r; }).catch(() => caches.match("/")));
});
