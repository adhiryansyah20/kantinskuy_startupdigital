// Service worker minimal agar KantinSkuy dapat dipasang ke layar utama (PWA).
// Hanya aset statis yang di-cache; halaman dan API selalu diambil dari jaringan
// supaya status pesanan tidak pernah usang.
const CACHE = "kantinskuy-static-v4";
const STATIC_ASSETS = [
  "/static/kantin/app.css?v=4",
  "/static/kantin/auth.css?v=4",
  "/static/kantin/app.js?v=4",
  "/static/kantin/icon-192.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(STATIC_ASSETS)).catch(() => {}));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin || !url.pathname.startsWith("/static/")) return;
  event.respondWith(
    fetch(request)
      .then((response) => {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(request, copy)).catch(() => {});
        return response;
      })
      .catch(() => caches.match(request)),
  );
});
