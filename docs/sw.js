// NEO TERMINAL service worker: network-first shell + data, cache fallback
const CACHE = "neo-terminal-v2";
const SHELL = ["./", "./index.html", "./assets-data.js", "./manifest.json", "./icon.svg"];
self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  const isData = url.pathname.endsWith(".json");
  const isShell = e.request.mode === "navigate" || url.pathname.endsWith(".html") || url.pathname.endsWith("/btc-paper-engine/") || url.pathname.endsWith("/btc-paper-engine");
  if (isData || isShell) {
    // shell and data: network first so page fixes and numbers always
    // arrive fresh; fall back to cache only when offline
    e.respondWith(fetch(e.request).then(r => {
      const copy = r.clone();
      caches.open(CACHE).then(c => c.put(e.request, copy));
      return r;
    }).catch(() => caches.match(e.request)));
    return;
  }
  e.respondWith(caches.match(e.request).then(hit => hit || fetch(e.request)));
});
