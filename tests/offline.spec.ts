import { createServer, request, type ServerResponse } from 'node:http'
import type { AddressInfo } from 'node:net'
import { test, expect } from '@playwright/test'

test('the saved app opens while the PC accepts connections but never answers', async ({
  page,
  context,
}) => {
  // Stand between the phone and the test agent, then go silent like a sleeping PC.
  let asleep = false
  const held: ServerResponse[] = []
  const proxy = createServer((req, res) => {
    if (asleep) {
      held.push(res)
      return
    }
    // The agent only accepts its own address. Everything this test loads is a plain GET.
    delete req.headers.origin
    const upstream = request(
      {
        host: '127.0.0.1',
        port: 18765,
        path: req.url,
        method: req.method,
        headers: { ...req.headers, host: '127.0.0.1:18765' },
      },
      (r) => {
        res.writeHead(r.statusCode!, r.headers)
        r.pipe(res)
      },
    )
    upstream.on('error', () => res.destroy())
    req.pipe(upstream)
  })
  await new Promise<void>((ready) => proxy.listen(0, '127.0.0.1', ready))
  const url = 'http://127.0.0.1:' + (proxy.address() as AddressInfo).port + '/'
  try {
    await page.goto(url)
    await expect(page.locator('.brand')).toBeVisible()
    await page.waitForFunction(() => !!navigator.serviceWorker.controller)
    asleep = true
    const reopened = await context.newPage()
    reopened.goto(url).catch(() => {})
    await expect(reopened.locator('.brand')).toBeVisible({ timeout: 9000 })
    expect(held.length).toBeGreaterThan(0)
    // The network is still preferred as soon as the PC answers again.
    asleep = false
    held.forEach((res) => res.destroy())
    await reopened.reload()
    await expect(reopened.getByLabel('One-time code')).toBeVisible()
  } finally {
    held.forEach((res) => res.destroy())
    proxy.closeAllConnections()
    proxy.close()
  }
})
