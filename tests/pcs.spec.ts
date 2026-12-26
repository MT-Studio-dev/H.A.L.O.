import { test, expect, type Page, type WebSocketRoute } from '@playwright/test'

const by = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
async function pair(page: Page) {
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await by(page, 'Pair display').click()
  await expect(by(page, 'Mute')).toBeEnabled({ timeout: 12000 })
}

test('one dock shows how all PCs are doing', async ({ page }, testInfo) => {
  let stream: WebSocketRoute | undefined
  let most = 3
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    stream = ws
    ws.connectToServer().onMessage((text) => {
      const data = JSON.parse(text as string)
      data.links.pcs = Object.fromEntries(Object.entries(data.links.pcs).slice(0, most))
      ws.send(JSON.stringify(data))
    })
  })
  await pair(page)
  await by(page, 'Switch profile').click()
  await page.locator('.option').filter({ hasText: 'All your PCs' }).click()
  const pc = (name: string) => page.getByRole('region', { name, exact: true })
  await expect(page.locator('.pc')).toHaveCount(4)
  await expect(page.locator('.pc').first()).toContainText('Studio PC')
  await expect(pc('Studio PC')).toContainText('This PC')
  await expect(pc('Render box')).toContainText(/123h 36m.*CPU100%.*GPU100%.*RAM100%.*Temp104°C/)
  await expect(pc('Render box').locator('.hot')).toContainText('104')
  await expect(pc('Laptop')).toContainText('Offline')
  await expect(pc('Attic server')).toContainText('Renew on Windows')
  await page.evaluate(() => document.fonts.ready)
  // The emulated iPhone ignores the new height when only that changes at first.
  const sizes = [
    [844, 390],
    [390, 844],
    [390, 664],
    [375, 667],
    [667, 375],
    [740, 320],
    [320, 568],
  ]
  // With a single other PC the cards are larger, and so are the numbers in them.
  for (const [w, h, others] of [3, 1].flatMap((n) => sizes.map(([w, h]) => [w, h, n]))) {
    most = others
    await expect(page.locator('.pc')).toHaveCount(others + 1, { timeout: 8000 })
    await page.setViewportSize({ width: w, height: h })
    await page.waitForTimeout(250)
    const name = `pcs-${others}-${w}-${h}`
    await page.screenshot({ scale: 'css', path: testInfo.outputPath(name + '.png') })
    // Only the list itself may scroll, and only downwards.
    const wrong = await page.evaluate(() =>
      [
        ...document.querySelectorAll(
          '.content,.frame,header,nav,.dock,.clockPane,.digits,.quick button,.pcs,.pc,.pcReadings,.pcReadings span',
        ),
      ]
        .filter(
          (e) =>
            e.scrollWidth > e.clientWidth + 3 ||
            (!e.classList.contains('pcs') && e.scrollHeight > e.clientHeight + 3),
        )
        .map((e) => e.className || e.tagName),
    )
    expect.soft(wrong, name).toEqual([])
    const list = await page.locator('.pcs').boundingBox()
    const last = await page.locator('.pc').nth(Math.min(2, others)).boundingBox()
    expect.soft(last!.width, name).toBeGreaterThan(list!.width * 0.85)
    // Three PCs must be readable without scrolling, except on the smallest screens.
    if (w > 320 && h > 320)
      expect.soft(last!.y + last!.height, name).toBeLessThan(list!.y + list!.height)
  }
  // Without this PC, nobody can say how the others are doing.
  await stream!.close({ code: 1000 })
  await expect(pc('Render box')).toContainText('No data')
  await expect(pc('Render box')).toContainText('104', { timeout: 14000 })
})

test('the row of this PC names the same temperature as the alert', async ({ page }) => {
  let [cpuTemp, gpuTemp] = [70, 86]
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    ws.connectToServer().onMessage((text) =>
      ws.send(JSON.stringify({ ...JSON.parse(text as string), cpuTemp, gpuTemp })),
    )
  })
  await pair(page)
  await by(page, 'Switch profile').click()
  await page.locator('.option').filter({ hasText: 'All your PCs' }).click()
  const row = page.getByRole('region', { name: 'Studio PC', exact: true })
  const alert = page.getByRole('button', { name: /Check temperatures/ })
  await expect(alert).toContainText('86 °C')
  await expect(row).toContainText('Temp86°C')
  // The graphics chip was too hot and is still close to the limit. The processor never was.
  ;[cpuTemp, gpuTemp] = [84, 83]
  await expect(alert).toContainText('83 °C', { timeout: 6000 })
  await expect(row).toContainText('Temp83°C')
})

test('with a single PC the profile stays out of the way', async ({ page }) => {
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    const server = ws.connectToServer()
    server.onMessage((text) => {
      const data = JSON.parse(text as string)
      data.links.pcs = {}
      ws.send(JSON.stringify(data))
    })
  })
  await pair(page)
  const options = page.locator('dialog .option')
  await by(page, 'Switch profile').click()
  await expect(options).toHaveCount(5)
  await expect(options.filter({ hasText: 'All your PCs' })).toHaveCount(0)
  // The page stores the answer of the PC first. It must not overwrite the next step.
  const stored = () => page.evaluate(() => localStorage.getItem('halo-settings'))
  await expect.poll(stored).toContain('"kept":true')
  // Whoever removes the last PC still finds the way out, and what to do.
  await page.evaluate(() => {
    const saved = JSON.parse(localStorage.getItem('halo-settings')!)
    localStorage.setItem('halo-settings', JSON.stringify({ ...saved, profile: 'PCs' }))
  })
  await page.reload()
  await expect(page.locator('.pcs')).toContainText('choose Other PCs', { timeout: 12000 })
  await by(page, 'Switch profile').click()
  await expect(options).toHaveCount(6)
  // A profile of another version must not leave an empty page behind.
  await page.evaluate(() => {
    const saved = JSON.parse(localStorage.getItem('halo-settings')!)
    localStorage.setItem('halo-settings', JSON.stringify({ ...saved, profile: 'Arcade' }))
  })
  await page.reload()
  await expect(page.locator('.tile')).toHaveCount(4, { timeout: 12000 })
})

test('a phone in standby tells the PC that it may sleep', async ({ page }) => {
  const told: boolean[] = []
  page.on('request', (r) => {
    if (r.url().endsWith('/api/v1/standby')) told.push(r.postDataJSON().standby)
  })
  await pair(page)
  await expect.poll(() => told).toEqual([false])
  await by(page, 'Switch profile').click()
  await page.locator('.option').filter({ hasText: 'Standby' }).click()
  await expect.poll(() => told).toEqual([false, true])
  await page.reload()
  await expect(by(page, 'Exit standby')).toBeVisible({ timeout: 12000 })
  await expect.poll(() => told.at(-1), { timeout: 12000 }).toBe(true)
  await by(page, 'Exit standby').click()
  await expect.poll(() => told.at(-1)).toBe(false)
})

test.describe(() => {
  // WebKit hides requests from page.route once a service worker controls the page.
  test.use({ serviceWorkers: 'block' })

  test('a lost standby report is repeated', async ({ page }) => {
    await page.addInitScript(() => {
      const every = window.setInterval
      window.setInterval = ((fn: () => void, ms: number) =>
        every(fn, ms === 60000 ? 1000 : ms)) as typeof window.setInterval
    })
    let lost = 0
    let told = false
    await page.route('**/api/v1/standby', (route) => {
      const { standby } = route.request().postDataJSON()
      if (standby && lost++ < 2) return route.abort()
      told = standby
      return route.continue()
    })
    await pair(page)
    await by(page, 'Switch profile').click()
    await page.locator('.option').filter({ hasText: 'Standby' }).click()
    await expect.poll(() => told).toBe(true)
  })
})
