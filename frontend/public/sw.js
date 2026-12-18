// Minimal service worker: it exists only so browsers offer to install the app.
// It caches NOTHING. API calls, images and assets are never intercepted, so
// authenticated responses can't be stored or served stale; page loads simply
// pass straight through to the network.
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))

self.addEventListener('fetch', (event) => {
  if (event.request.mode !== 'navigate') return
  event.respondWith(fetch(event.request))
})
