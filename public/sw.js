// ============================================================================
// SECCIÓN 1: CONFIGURACIÓN DEL SERVICE WORKER PWA
// ============================================================================

const CACHE_NAME = 'prode-vagancia-v2';
const OFFLINE_ASSETS = [
  '/',
  '/manifest.webmanifest',
  '/icons/icon-192x192.png',
  '/icons/icon-512x512.png',
];





// ============================================================================
// SECCIÓN 2: CICLO DE INSTALACIÓN Y ACTIVACIÓN
// ============================================================================

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(OFFLINE_ASSETS)).catch(() => undefined)
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key)))
    )
  );
  self.clients.claim();
});





// ============================================================================
// SECCIÓN 3: ESTRATEGIA NETWORK-FIRST PARA DATOS FRESCOS DE PARTIDOS
// Solo cachea solicitudes same-origin (nuestra aplicación)
// Evita interferir con CDNs, APIs externas y routes de Next.js
// ============================================================================

self.addEventListener('fetch', (event) => {
  // Solo procesar peticiones GET a nuestra propia origin
  if (event.request.method !== 'GET') return;
  if (!event.request.url.startsWith(self.location.origin)) {
    // Para URLs fuera de nuestra origin, solo hacer fetch sin cacheo
    try {
      event.respondWith(fetch(event.request));
    } catch (err) {
      // Error silencioso en desarrollo para evitar "Failed to convert value to 'Response'"
      console.debug('SW: fetch error outside origin', err);
    }
    return;
  }

  // Para solicitudes same-origin: estrategia network-first con fallback a cache
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        // Cachear la respuesta para uso offline (solo respuestas exitosas)
        if (response && response.status === 200) {
          const responseClone = response.clone();
          caches.open(CACHE_NAME).then((cache) => {
            try {
              cache.put(event.request, responseClone);
            } catch (cacheErr) {
              // Error de cacheo silencioso en desarrollo
              console.debug('SW: cache put error', cacheErr);
            }
          });
        }
        return response;
      })
      .catch(() => caches.match(event.request))
  );
});
