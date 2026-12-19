// sw.js — Service Worker de "El Potrero Prode"
// Estrategia segura para Streamlit: SOLO cachea assets estáticos propios
// (manifest, íconos, estilos). Nunca toca WebSockets, health checks,
// autenticación ni consultas de partidos/pronósticos de Supabase.

const CACHE_NAME = "prode-vagancia-static-v1";
const STATIC_ASSETS = [
  "/app/static/manifest.json",
  "/app/static/icon-192.png",
  "/app/static/icon-512.png",
  "/app/static/apple-touch-icon.png"
];

// Ruta de instalar: cachea únicamente los assets estáticos listados.
self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(STATIC_ASSETS.filter(Boolean));
    })
  );
  self.skipWaiting();
});

// Limpieza de cachés antiguas al activar.
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((names) => {
      return Promise.all(
        names.filter((name) => name !== CACHE_NAME).map((name) => caches.delete(name))
      );
    }).then(() => self.clients.claim())
  );
});

// Estrategia Cache-First solo para assets estáticos listados.
// Cualquier otra petición (app de Streamlit, WebSocket /_stcore/stream,
// salud /_stcore/health, auth, partidos, pronósticos, Supabase) se deja
// pasar a la red sin interceptar, para no servir datos viejos ni romper la sesión.
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);

  // Solo nos interesan peticiones del mismo origen y a assets estáticos.
  if (url.origin !== self.location.origin) {
    return;
  }

  const isStaticAsset = STATIC_ASSETS.includes(url.pathname);

  if (!isStaticAsset) {
    // No interceptar dinámicas: dejar que Streamlit / Supabase respondan por la red.
    return;
  }

  event.respondWith(
    caches.match(event.request).then((cached) => {
      if (cached) {
        return cached;
      }
      return fetch(event.request).then((response) => {
        // Solo cachear respuestas válidas de assets estáticos.
        if (response.status === 200 && response.type === "basic") {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => {
            cache.put(event.request, copy);
          });
        }
        return response;
      });
    })
  );
});
