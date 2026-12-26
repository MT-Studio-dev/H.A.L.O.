// What a phone shows before anybody has changed a setting on it.
import { test, expect, type Page, type WebSocketRoute } from '@playwright/test'

const by = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
async function pair(page: Page) {
  await page.getByLabel('One-time code').fill('12345678')
  await by(page, 'Pair display').click()
  await expect(by(page, 'Mute')).toBeEnabled({ timeout: 12000 })
}

for (const [locale, own] of [
  ['de-DE', true],
  ['en-IN', false],
] as const)
  test(`the clock starts the way people read it in ${locale}`, async ({ browser }) => {
    const context = await browser.newContext({ locale })
    try {
      const page = await context.newPage()
      await page.clock.setFixedTime(new Date(2026, 11, 26, 15, 4))
      await page.goto('/')
      await pair(page)
      const clock = page.locator('.digits')
      await expect(clock).toHaveAttribute('aria-label', own ? '15:04' : /^0?3:04 PM$/)
      await by(page, 'Settings').click()
      await expect(page.getByLabel('24-hour clock')).toBeChecked({ checked: own })
      // The choice of the user counts from then on.
      await page.getByLabel('24-hour clock').click()
      await page.reload()
      await expect(clock).toHaveAttribute('aria-label', own ? /^0?3:04 PM$/ : '15:04')
    } finally {
      await context.close()
    }
  })

test('a new display keeps its screen on, also where that needs a tap', async ({ page }) => {
  await page.addInitScript(() => {
    const granted: EventTarget[] = []
    const request = async () => {
      // Safari refuses it as long as nobody touches the page.
      if (window.event?.type !== 'click') throw new DOMException('No tap', 'NotAllowedError')
      const lock = Object.assign(new EventTarget(), {
        released: false,
        release: async () => {
          lock.released = true
          lock.dispatchEvent(new Event('release'))
        },
      })
      granted.push(lock)
      return lock
    }
    Object.defineProperty(navigator, 'wakeLock', { value: { request } })
    Object.assign(window, { granted })
  })
  const held = () =>
    page.evaluate(() => {
      const { granted } = window as unknown as { granted: { released: boolean }[] }
      return [granted.length, granted.filter((lock) => !lock.released).length]
    })
  await page.goto('/')
  await pair(page)
  expect(await held()).toEqual([1, 1])
  await by(page, 'Settings').click()
  const box = page.getByLabel('Keep screen awake')
  await expect(box).toBeChecked()
  await expect(page.getByText('Active while the display is visible')).toBeVisible()
  // More taps do not collect more locks, and none stays when the user does not want it.
  await by(page, 'Dock').click()
  await by(page, 'Settings').click()
  expect(await held()).toEqual([1, 1])
  await box.click()
  await by(page, 'Dock').click()
  expect(await held()).toEqual([1, 0])
})

test('a browser on the PC itself lets the screen go dark', async ({ browser }) => {
  const context = await browser.newContext({ isMobile: false, hasTouch: false })
  try {
    const page = await context.newPage()
    await page.goto('/')
    await pair(page)
    await by(page, 'Settings').click()
    await expect(page.getByLabel('Keep screen awake')).not.toBeChecked()
  } finally {
    await context.close()
  }
})

test('an iPhone is told to pair the icon and not the Safari page', async ({ page }) => {
  const hint = page.getByText('Add to Home Screen')
  await page.goto('/')
  await expect(page.getByLabel('One-time code')).toBeVisible()
  await expect(hint).toHaveCount(0)
  // Only Safari on an iPhone or iPad knows this property.
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'standalone', { get: () => location.hash === '#icon' })
  })
  await page.reload()
  await expect(hint).toBeVisible()
  const box = (await page.getByLabel('One-time code').boundingBox())!
  expect(box.y + box.height).toBeLessThan(page.viewportSize()!.height)
  await page.goto('/#icon')
  await page.reload()
  await expect(page.getByLabel('One-time code')).toBeVisible()
  await expect(hint).toHaveCount(0)
})

test.describe(() => {
  // WebKit hides requests from page.route once a service worker controls the page.
  test.use({ serviceWorkers: 'block' })

  for (const fps of [true, false])
    test(`Gaming ${fps ? 'shows' : 'leaves out'} a frame rate that the PC ${fps ? 'has' : 'cannot tell'}`, async ({
      page,
    }) => {
      await page.route('**/api/v1/status', async (route) => {
        const answer = await route.fetch()
        await route.fulfill({ response: answer, json: { ...(await answer.json()), fps } })
      })
      await page.goto('/')
      await pair(page)
      await by(page, 'Switch profile').click()
      await page.locator('.option').filter({ hasText: 'Gaming' }).click()
      const tiles = page.locator('.tile')
      await expect(tiles).toHaveCount(4)
      await expect(tiles.filter({ hasText: fps ? 'FPS' : 'Memory' })).toHaveCount(1)
      await expect(tiles.filter({ hasText: fps ? 'Memory' : 'FPS' })).toHaveCount(0)
    })

  test('Gaming shows a frame rate that the PC learns while the dock is open', async ({ page }) => {
    let rate: number | undefined
    await page.routeWebSocket('**/api/v1/live', (ws) => {
      ws.connectToServer().onMessage((message) =>
        ws.send(JSON.stringify({ ...JSON.parse(String(message)), fps: rate })),
      )
    })
    await page.goto('/')
    await pair(page)
    await by(page, 'Switch profile').click()
    await page.locator('.option').filter({ hasText: 'Gaming' }).click()
    const tiles = page.locator('.tile')
    await expect(tiles.filter({ hasText: 'Memory' })).toHaveCount(1)
    rate = 144
    await expect(tiles.filter({ hasText: 'FPS' })).toContainText('144')
    await expect(tiles.filter({ hasText: 'Memory' })).toHaveCount(0)
  })

  test('an open dock loads its page again after an update of the PC, and only then', async ({
    page,
  }) => {
    let version: string | undefined
    let channel: WebSocketRoute
    await page.route('**/api/v1/status', async (route) => {
      const answer = await route.fetch()
      const status = await answer.json()
      await route.fulfill({
        response: answer,
        json: { ...status, version: version || status.version },
      })
    })
    await page.routeWebSocket('**/api/v1/live', (ws) => {
      channel = ws
      ws.connectToServer()
    })
    let loads = 0
    page.on('load', () => loads++)
    await page.goto('/')
    await pair(page)
    const interrupt = async () => {
      await channel.close({ code: 1000 })
      await expect(by(page, 'Mute')).toBeDisabled()
      await expect(by(page, 'Mute')).toBeEnabled({ timeout: 14000 })
    }
    await interrupt()
    expect(loads).toBe(1)
    version = '99.0.0'
    await interrupt()
    expect(loads).toBe(2)
    await interrupt()
    expect(loads).toBe(2)
  })
})
