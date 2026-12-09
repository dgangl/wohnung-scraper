const CACHE_NAME = "wohnung-shell-v10";
const DATA_PATH = "data/listings.json";
const SHELL_FILES = [
  "./",
  "index.html",
  "css/app.css",
  "manifest.webmanifest",
  "icons/icon.svg",
  "icons/apple-touch-icon.png",
  "js/app.js",
  "js/celebrate.js",
  "js/data.js",
  "js/dom.js",
  "js/filter-panel.js",
  "js/filters.js",
  "js/format.js",
  "js/gallery.js",
  "js/list-view.js",
  "js/listing-parts.js",
  "js/map-view.js",
  "js/marks.js",
  "js/motion.js",
  "js/swipe-view.js",
  "js/sync-dialog.js",
  "js/sync.js",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_FILES)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) => Promise.all(names.filter((name) => name !== CACHE_NAME).map((name) => caches.delete(name))))
      .then(() => self.clients.claim()),
  );
});

async function networkFirst(request) {
  const cache = await caches.open(CACHE_NAME);
  try {
    const response = await fetch(request);
    if (response.ok) cache.put(request, response.clone());
    return response;
  } catch (error) {
    const cached = await cache.match(request);
    if (cached) return cached;
    throw error;
  }
}

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  const isOwnOrigin = url.origin === self.location.origin;
  if (event.request.method !== "GET" || !isOwnOrigin) return;
  event.respondWith(networkFirst(event.request));
});
