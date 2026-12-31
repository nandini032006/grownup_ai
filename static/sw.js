/* GrowAgain AI — service worker for the installable mobile web app.
 *
 * Streamlit serves ./static at /app/static/, so this worker's scope is
 * /app/static/. It only pre-caches our own icons and manifest (cache-first
 * with a network fallback) and never touches the Streamlit app or its
 * WebSocket traffic. Live data always comes from the running server.
 */
const CACHE = "growagain-static-v1";
const ASSETS = [
  "/app/static/manifest.webmanifest",
  "/app/static/icons/icon-192.png",
  "/app/static/icons/icon-512.png",
  "/app/static/icons/icon-maskable-192.png",
  "/app/static/icons/icon-maskable-512.png",
  "/app/static/icons/apple-touch-icon.png",
  "/app/static/icons/favicon-32.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(ASSETS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith("/app/static/")) return;
  event.respondWith(
    caches.match(request).then(
      (cached) =>
        cached ||
        fetch(request)
          .then((response) => {
            if (response && response.ok) {
              const copy = response.clone();
              caches.open(CACHE).then((cache) => cache.put(request, copy));
            }
            return response;
          })
          .catch(() => cached)
    )
  );
});
