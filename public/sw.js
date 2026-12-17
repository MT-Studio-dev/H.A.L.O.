// Cache only the app shell. No API data, commands or transfers are stored.
const cacheId = 'halo-shell-v1'
self.addEventListener('install', (e) =>
  e.waitUntil(
    (async () => {
      const cache = await caches.open(cacheId)
      const page = await fetch('/', { cache: 'reload' })
      if (!page.ok) throw Error('Offline')
      const html = await page.clone().text()
      const files = [...html.matchAll(/(?:href|src)="(\/assets\/[^"]+)"/g)].map((m) => m[1])
      await cache.addAll([...files, '/icon-192.png', '/icon-180.png', '/manifest.webmanifest'])
      await cache.put('/', page)
      await self.skipWaiting()
    })(),
  ),
)
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()))
self.addEventListener('fetch', (e) => {
  const u = new URL(e.request.url)
  if (
    u.origin !== self.location.origin ||
    e.request.method !== 'GET' ||
    !/^\/(assets\/|icon-|manifest\.webmanifest|$)/.test(u.pathname)
  )
    return
  e.respondWith(
    (async () => {
      const cache = await caches.open(cacheId)
      try {
        const r = await fetch(e.request)
        if (r.ok) await cache.put(e.request, r.clone())
        return r
      } catch {
        return (await cache.match(e.request)) || Response.error()
      }
    })(),
  )
})
