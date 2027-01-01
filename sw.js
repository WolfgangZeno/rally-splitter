// Keeps the app usable without a connection, for example in a sports hall.
// Raise VERSION with every change, otherwise phones keep the old files.
const VERSION = 'rally-13';
const FILES = ['./', 'index.html', 'style.css', 'app.js', 'worker.js', 'detector.js', 'language.js', 'mediabunny.min.mjs',
  'app.webmanifest', 'icon-180.png', 'icon-192.png', 'icon-512.png'];

addEventListener('install', event => event.waitUntil(
  caches.open(VERSION).then(cache => cache.addAll(FILES.map(f => new Request(f, { cache: 'reload' })))).then(() => skipWaiting())));
addEventListener('activate', event => event.waitUntil(
  caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith('rally-') && k !== VERSION).map(k => caches.delete(k))))));
addEventListener('fetch', event => {
  if (event.request.method === 'GET' && new URL(event.request.url).origin === location.origin)
    event.respondWith(caches.open(VERSION).then(cache => cache.match(event.request, { ignoreSearch: true }))
      .then(hit => hit ?? fetch(event.request)));
});
