import { createServer, request } from 'node:http'
import type { AddressInfo } from 'node:net'
import { test, expect } from '@playwright/test'

// Stands between the phone and the test agent. It can go silent like a sleeping PC, and
// rename the script like an update of H.A.L.O.
async function sleepyPC() {
  const pc = { url: '', asleep: false, updated: false, held: [] as (() => void)[], close: () => {} }
  const proxy = createServer((req, res) => {
    const answer = () => {
      // The agent only accepts its own address. Everything these tests load is a plain GET.
      const headers = { ...req.headers, host: '127.0.0.1:18765', 'accept-encoding': 'identity' }
      delete headers.origin
      // The agent does not know about the pretended update and would answer "not modified".
      delete headers['if-none-match']
      delete headers['if-modified-since']
      const path = req.url!.replace('-updated.js', '.js')
      const upstream = request(
        { host: '127.0.0.1', port: 18765, path, method: req.method, headers },
        async (r) => {
          const parts: Buffer[] = []
          for await (const part of r) parts.push(part)
          let body = Buffer.concat(parts)
          if (pc.updated && req.url === '/')
            body = Buffer.from(
              body.toString().replace(/(src="\/assets\/[^"]+)\.js"/, '$1-updated.js"'),
            )
          delete r.headers['content-length']
          res.writeHead(r.statusCode!, r.headers)
          res.end(body)
        },
      )
      upstream.on('error', () => res.destroy())
      upstream.end()
    }
    if (pc.asleep) pc.held.push(answer)
    else answer()
  })
  await new Promise<void>((ready) => proxy.listen(0, '127.0.0.1', ready))
  pc.url = 'http://127.0.0.1:' + (proxy.address() as AddressInfo).port + '/'
  pc.close = () => {
    proxy.closeAllConnections()
    proxy.close()
  }
  return pc
}

test('the saved app opens while the PC accepts connections but never answers', async ({
  page,
  context,
}) => {
  const pc = await sleepyPC()
  try {
    await page.goto(pc.url)
    await expect(page.locator('.brand')).toBeVisible()
    await page.waitForFunction(() => !!navigator.serviceWorker.controller)
    pc.asleep = true
    const reopened = await context.newPage()
    reopened.goto(pc.url).catch(() => {})
    await expect(reopened.locator('.brand')).toBeVisible({ timeout: 9000 })
    expect(pc.held.length).toBeGreaterThan(0)
    // The network is still preferred as soon as the PC answers again.
    pc.asleep = false
    pc.held.splice(0).forEach((answer) => answer())
    await reopened.reload()
    await expect(reopened.getByLabel('One-time code')).toBeVisible()
  } finally {
    pc.close()
  }
})

test('the browser cannot bring back the page of an older version', async ({ page }) => {
  const pc = await sleepyPC()
  try {
    await page.goto(pc.url)
    await expect(page.locator('.brand')).toBeVisible()
    await page.waitForFunction(() => !!navigator.serviceWorker.controller)
    pc.updated = true
    // Chrome asks like this when it brings back an app that Android had closed.
    const page2 = await page.evaluate(async () =>
      (await fetch('/', { cache: 'force-cache' })).text(),
    )
    expect(page2).toContain('-updated.js')
  } finally {
    pc.close()
  }
})

test('the saved app survives an update that arrives while the PC wakes up', async ({
  page,
  context,
}) => {
  const pc = await sleepyPC()
  const open = async () => {
    const reopened = await context.newPage()
    reopened.goto(pc.url).catch(() => {})
    await expect(reopened.locator('.brand')).toBeVisible({ timeout: 9000 })
  }
  const savedPage = () =>
    page.evaluate(async () => (await (await caches.match('/'))!.text()).includes('-updated.js'))
  try {
    await page.goto(pc.url)
    await expect(page.locator('.brand')).toBeVisible()
    await page.waitForFunction(() => !!navigator.serviceWorker.controller)
    // The phone gives up waiting and opens the saved app. Then the new page arrives.
    pc.asleep = pc.updated = true
    await open()
    pc.asleep = false
    pc.held.splice(0).forEach((answer) => answer())
    await expect.poll(savedPage, { timeout: 5000 }).toBe(true)
    // Nobody has opened the new page yet. It must still work without the PC.
    pc.asleep = true
    await open()
  } finally {
    pc.close()
  }
})

test.describe(() => {
  // WebKit hides requests from page.route once a service worker controls the page.
  test.use({ serviceWorkers: 'block' })

  test('a dock that lost its PC offers the other link and returns quickly when the phone wakes', async ({
    page,
  }) => {
    const other = 'https://halo-1234abcd.local:8765'
    let reachable = true
    let tries = 0
    await page.route('**/api/v1/status', async (route) => {
      tries++
      if (!reachable) return route.abort()
      const reply = await route.fetch()
      if (!reply.ok()) return route.fulfill({ response: reply })
      // The real agent lists its HTTPS links. The page must ignore anything else.
      const links = [other, 'http://plain.test:8765', 'javascript:alert(1)', 7]
      await route.fulfill({ response: reply, json: { ...(await reply.json()), links } })
    })
    await page.goto('/')
    await page.getByLabel('One-time code').fill('12345678')
    await page.getByRole('button', { name: 'Pair display' }).click()
    const mute = page.getByRole('button', { name: 'Mute', exact: true })
    await expect(mute).toBeEnabled({ timeout: 12000 })

    // Reopening the page away from the PC shows the saved app and a way out.
    reachable = false
    await page.reload()
    await expect(page.getByRole('heading', { name: 'PC offline' })).toBeVisible({ timeout: 12000 })
    await expect(page.getByRole('link')).toHaveCount(1)
    await expect(page.getByRole('link')).toHaveAttribute('href', other)

    // While it stays visible, the page never waits longer than five seconds.
    await page.waitForTimeout(9000)
    const before = tries
    await page.waitForTimeout(5500)
    expect(tries).toBeGreaterThan(before)

    // Unlocking the phone starts over at once, whatever the wait was by then.
    const show = (state: string) =>
      page.evaluate((value) => {
        Object.defineProperty(document, 'hidden', {
          configurable: true,
          get: () => value === 'hidden',
        })
        document.hasFocus = () => value !== 'hidden'
        document.dispatchEvent(new Event('visibilitychange'))
      }, state)
    await show('hidden')
    const asleep = tries
    await page.waitForTimeout(6000)
    expect(tries).toBe(asleep)
    reachable = true
    await show('visible')
    await expect(mute).toBeEnabled({ timeout: 2500 })
  })

  test('only a page on the .local link suggests to give up that link', async ({ page }) => {
    const offline = page.getByRole('heading', { name: 'PC offline' })
    const hint = page.getByText('clear Stable phone link on the PC')
    await page.route('**/api/**', (route) => route.abort())
    await page.goto('/')
    await expect(offline).toBeVisible({ timeout: 12000 })
    await expect(hint).toHaveCount(0)

    // Nobody in this test answers for a .local name, so hand out the page of the test agent.
    await page.route('http://halo-1234abcd.local/**', async (route) => {
      const { pathname } = new URL(route.request().url())
      if (pathname.startsWith('/api/')) return route.abort()
      await route.fulfill({ response: await page.request.get(pathname) })
    })
    await page.goto('http://halo-1234abcd.local/')
    await expect(offline).toBeVisible({ timeout: 12000 })
    await expect(hint).toBeVisible()
  })

  test('a request from before a network change does not hold up the next one', async ({ page }) => {
    let stuck = false
    await page.route('**/api/v1/status', (route) => {
      // A connection through the old network never answers.
      if (!stuck) return route.continue()
    })
    await page.goto('/')
    await page.getByLabel('One-time code').fill('12345678')
    await page.getByRole('button', { name: 'Pair display' }).click()
    const mute = page.getByRole('button', { name: 'Mute', exact: true })
    await expect(mute).toBeEnabled({ timeout: 12000 })
    stuck = true
    const fire = (name: string) => page.evaluate((n) => window.dispatchEvent(new Event(n)), name)
    await fire('offline')
    await expect(mute).toBeDisabled()
    await page.waitForTimeout(3000)
    stuck = false
    await fire('online')
    await expect(mute).toBeEnabled({ timeout: 4000 })
  })

  test('a phone that never says it was unlocked still reconnects', async ({ page }) => {
    // Seen on an iPhone: a Home Screen app stayed on Reconnecting after a longer lock.
    await page.goto('/')
    await page.getByLabel('One-time code').fill('12345678')
    await page.getByRole('button', { name: 'Pair display' }).click()
    const mute = page.getByRole('button', { name: 'Mute', exact: true })
    await expect(mute).toBeEnabled({ timeout: 12000 })
    const set = (hidden: boolean, focus: boolean, tell: boolean) =>
      page.evaluate(
        ([hidden, focus, tell]) => {
          Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden })
          document.hasFocus = () => focus
          if (tell) document.dispatchEvent(new Event('visibilitychange'))
        },
        [hidden, focus, tell],
      )
    // 1. The page is visible again, but no event says so.
    await set(true, false, true)
    await expect(mute).toBeDisabled()
    await set(false, true, false)
    await expect(mute).toBeEnabled({ timeout: 4000 })
    // 2. The page still counts as hidden, although it has the focus.
    await set(true, false, true)
    await expect(mute).toBeDisabled()
    await set(true, true, false)
    await expect(mute).toBeEnabled({ timeout: 4000 })
    // 3. Neither is known. Then nothing happens until somebody taps the screen.
    await set(true, false, true)
    await expect(mute).toBeDisabled()
    await page.waitForTimeout(3000)
    await expect(mute).toBeDisabled()
    await page.locator('.dock').tap({ position: { x: 5, y: 5 } })
    await expect(mute).toBeEnabled({ timeout: 4000 })
  })

  test('unlocking the phone after a while sends one request and drops an old one', async ({
    page,
  }) => {
    let tries = 0
    let wait = 0
    await page.route('**/api/v1/status', async (route) => {
      tries++
      await new Promise((done) => setTimeout(done, wait))
      await route.continue().catch(() => {})
    })
    await page.goto('/')
    await page.getByLabel('One-time code').fill('12345678')
    await page.getByRole('button', { name: 'Pair display' }).click()
    const mute = page.getByRole('button', { name: 'Mute', exact: true })
    await expect(mute).toBeEnabled({ timeout: 12000 })
    // The clock jumps ahead, as it does for a page that was frozen.
    const sleep = (event: string) =>
      page.evaluate((name) => {
        const now = Date.now
        Date.now = () => now() + 60000
        if (name) window.dispatchEvent(new Event(name))
      }, event)
    const fire = (name: string) => page.evaluate((n) => window.dispatchEvent(new Event(n)), name)

    // The event comes first. The page then notices the jump while its request is on its way.
    await fire('pagehide')
    await expect(mute).toBeDisabled()
    wait = 1500
    tries = 0
    await sleep('pageshow')
    await expect(mute).toBeEnabled({ timeout: 5000 })
    expect(tries).toBe(1)

    // No event comes, and the request from before the lock never gets an answer.
    wait = 60000
    tries = 0
    await fire('offline')
    await expect.poll(() => tries, { timeout: 4000 }).toBe(1)
    wait = 0
    await sleep('')
    await expect(mute).toBeEnabled({ timeout: 4000 })
  })

  test('a reminder stays until somebody taps it', async ({ page }, testInfo) => {
    let reachable = true
    await page.route('**/api/v1/status', (route) => (reachable ? route.continue() : route.abort()))
    await page.goto('/')
    await page.getByLabel('One-time code').fill('12345678')
    await page.getByRole('button', { name: 'Pair display' }).click()
    const by = (name: string) => page.getByRole('button', { name, exact: true })
    await expect(by('Mute')).toBeEnabled({ timeout: 12000 })
    const due = (text: string, others = {}) =>
      page.evaluate(
        ([text, others]) => {
          const saved = JSON.parse(localStorage.getItem('halo-settings')!)
          const tasks = [{ id: 1, text, due: '2026-01-01T09:00', done: false }]
          const next = { ...saved, tasks, ...(others as object) }
          localStorage.setItem('halo-settings', JSON.stringify(next))
          window.dispatchEvent(new StorageEvent('storage', { key: 'halo-settings' }))
        },
        [text, others] as const,
      )
    // Whether the end of a focus session and the reminder are still to be seen.
    const waiting = () =>
      page.evaluate(() => {
        const { end, tasks } = JSON.parse(localStorage.getItem('halo-settings')!)
        return [end > 0, !tasks[0].notified]
      })
    const card = page.locator('.due')
    const close = card.getByRole('button')

    // A question covers everything else on the screen. The reminder is there afterwards.
    await by('Control').click()
    await by('Sleep').click()
    await expect(by('Cancel')).toBeVisible()
    await due('Stretch')
    await by('Cancel').click()
    await expect(card).toContainText('Stretch')
    await expect(card).toContainText(/Reminder · .*9:00/)
    // It stays on every page, and the controls below it stay in reach.
    await by('Dock').click()
    await page.waitForTimeout(4500)
    await by('Mute').click()
    await by('Apps').click()
    await by('Close').first().click()
    // It also survives closing the app.
    await page.reload()
    await expect(card).toContainText('Stretch', { timeout: 12000 })
    await expect.poll(waiting).toEqual([false, true])
    await close.click()
    await expect(card).toHaveCount(0)
    await expect.poll(waiting).toEqual([false, false])

    // Of several, the oldest comes first, and a double tap closes only that one.
    await due('Later', {
      tasks: [
        { id: 2, text: 'Second', due: '2026-01-02T09:00', done: false },
        { id: 1, text: 'First', due: '2026-01-01T09:00', done: false },
        { id: 3, text: 'Ticked off', due: '2026-01-01T08:00', done: true },
      ],
    })
    await expect(card).toContainText('First')
    await expect(card).toContainText('1 more')
    await page.waitForTimeout(600)
    // The second tap comes when the next one has just appeared.
    await close.evaluate(
      (first: HTMLElement) =>
        new Promise<void>((done) => {
          first.click()
          setTimeout(() => {
            document.querySelector<HTMLElement>('.due button')!.click()
            done()
          }, 260)
        }),
    )
    await expect(card).toContainText('Second')
    await expect(card).not.toContainText('more')
    await page.waitForTimeout(600)
    await expect(card).toContainText('Second')
    await close.click()
    await expect(card).toHaveCount(0)

    // A panel shows it below its title, and it can be closed there.
    await expect(by('Mute')).toBeEnabled({ timeout: 12000 })
    await page.locator('.host').click()
    await due('Stand up')
    const panel = page.getByRole('dialog')
    await expect(panel.getByText('Stand up')).toBeInViewport({ ratio: 1 })
    await page.screenshot({ path: testInfo.outputPath('panel.png') })
    await close.click()
    await expect(card).toHaveCount(0)
    await expect(panel).toBeVisible()
    await by('Close').click()

    // Closing it on the standby clock does not end standby.
    await due('Drink', { profile: 'Standby' })
    await expect(by('Exit standby')).toBeVisible()
    await close.click()
    await expect(card).toHaveCount(0)
    await by('Exit standby').click()

    // The PC is asleep, and the saved page opens without it. Both messages wait for their tap.
    reachable = false
    await page.evaluate(() => window.dispatchEvent(new Event('offline')))
    await expect(page.locator('.toast')).toContainText('Reconnecting')
    await due('Water plants', { end: 1 })
    await page.reload()
    await expect(page.getByRole('heading', { name: 'PC offline' })).toBeVisible({ timeout: 12000 })
    await expect(card).toContainText('Focus session complete')
    await expect.poll(waiting).toEqual([true, true])
    await close.click()
    await expect(card).toContainText('Water plants')
    await expect.poll(waiting).toEqual([false, true])
    await close.click()
    await expect(card).toHaveCount(0)
    await expect.poll(waiting).toEqual([false, false])
  })

  test('an unpaired page asks for a code without asking the PC every second', async ({ page }) => {
    let tries = 0
    page.on('request', (r) => {
      if (r.url().endsWith('/status')) tries++
    })
    await page.goto('/')
    await expect(page.getByLabel('One-time code')).toBeVisible({ timeout: 12000 })
    const before = tries
    await page.waitForTimeout(4000)
    expect(tries).toBe(before)
  })
})
