// Cache only the app shell. No API data, commands or transfers are stored.
const cacheId = 'halo-shell-v1'
const assets = (html) => [...html.matchAll(/(?:href|src)="(\/assets\/[^"]+)"/g)].map((m) => m[1])
self.addEventListener('install', (e) =>
  e.waitUntil(
    (async () => {
      const cache = await caches.open(cacheId)
      const page = await fetch('/', { cache: 'reload' })
      if (!page.ok) throw Error('Offline')
      const files = assets(await page.clone().text())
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
      const saved = await cache.match(e.request)
      // Asset names change with their content, so a saved copy is always current.
      if (saved && u.pathname.startsWith('/assets/')) return saved
      // A browser that brings back the closed app asks for its own old copy of the page. The PC
      // decides, or the phone would keep an old version after an update.
      const ask = u.pathname === '/' ? { cache: 'no-cache' } : undefined
      const network = fetch(e.request, ask).then(async (r) => {
        if (!r.ok) return r
        // Without its files, a saved page stays blank. Save those of a new version first.
        if (u.pathname === '/')
          for (const file of assets(await r.clone().text()))
            if (!(await cache.match(file))) await cache.add(file)
        await cache.put(e.request, r.clone())
        return r
      })
      if (!saved) return network.catch(() => Response.error())
      // A sleeping PC never answers. Open the saved shell instead of waiting on it.
      const patience = new Promise((resolve) => setTimeout(resolve, 3000))
      return (await Promise.race([network.catch(() => null), patience])) || saved
    })(),
  )
})
