import { randomBytes } from 'node:crypto'
import { writeFileSync } from 'node:fs'
import { test, expect, type Page } from '@playwright/test'
test('pair, rotate, use all themes, open tabs and confirm controls', async ({ page }, testInfo) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/')
  const by = (name: string) => page.getByRole('button', { name, exact: true })
  await page.getByLabel('One-time code').waitFor()
  await page.screenshot({ scale: 'css', path: testInfo.outputPath('pair.png') })
  await page.getByLabel('One-time code').fill('12345678')
  await by('Pair display').click()
  await expect(page.locator('.host .dot')).toBeVisible({ timeout: 12000 })
  await expect(page.locator('.host .off')).toHaveCount(0)
  await expect(page.locator('.tile').first()).not.toContainText('—')
  await expect(page.locator('.halo')).toHaveAttribute('data-theme', 'Orbit')
  await expect(by('Weather forecast')).toContainText('Bengaluru')
  await page.evaluate(() => document.fonts.ready)
  const size = page.viewportSize()!
  await page.locator('.host').click()
  const details = page.getByRole('region', { name: 'Connection details' })
  await expect(details).toContainText('Paired until')
  await expect(details).toContainText('Fresh')
  await expect(details).toContainText('Portrait')
  await by('Check connection').click()
  await expect(details).toContainText(/\d+ ms/)
  await page.screenshot({ scale: 'css', path: testInfo.outputPath('connection.png') })
  await page.setViewportSize({ width: size.height, height: size.width })
  await expect(details).toContainText('Landscape')
  await by('Close').click()
  for (const [w, h] of [
    [size.width, size.height],
    [size.height, size.width],
    [375, 667],
    [667, 375],
    [740, 320],
    [390, 744],
    [390, 797],
    [320, 568],
    [844, 390],
    [390, 844],
  ]) {
    await page.setViewportSize({ width: w, height: h })
    await page.waitForTimeout(250)
    const issues = await page.evaluate(() => {
      const els = document.querySelectorAll<HTMLElement>(
        '.content,.frame,header,nav,.tiles,.tile,.dock,.clockPane,.digits,.quick button',
      )
      return [...els]
        .filter((e) => e.scrollWidth > e.clientWidth + 3 || e.scrollHeight > e.clientHeight + 3)
        .map((e) => [e.className, e.scrollWidth - e.clientWidth, e.scrollHeight - e.clientHeight])
    })
    console.log(testInfo.project.name, w, h, JSON.stringify(issues))
    if (w === 390 || w === 844 || w === 320 || w === 740)
      await page.screenshot({
        scale: 'css',
        path: testInfo.outputPath('dock-' + w + '-' + h + '.png'),
      })
    expect.soft(issues).toEqual([])
  }
  await by('Weather forecast').click()
  await expect(page.locator('.wxDays>div')).toHaveCount(5)
  await expect(page.locator('.wxHours>div')).toHaveCount(6)
  await expect(page.getByRole('dialog')).toContainText('US AQI')
  await page.screenshot({ scale: 'css', path: testInfo.outputPath('weather.png') })
  await by('Switch temperature unit').click()
  await expect(by('Switch temperature unit')).toHaveText('°F')
  await by('Change weather location').click()
  await page.getByLabel('City or neighbourhood').fill('Mumbai')
  await by('Search cities').click()
  await page.locator('dialog .option').first().click()
  await expect(by('Change weather location')).toContainText('Mumbai')
  await by('Close').click()
  await expect(by('Weather forecast')).toContainText('Mumbai')
  for (const name of ['Monitor', 'Tools', 'Settings', 'Control']) {
    await by(name).click()
    // The tab bar already shows the name, so the page only tells it to screen readers.
    await expect(page.getByRole('main', { name })).toBeVisible()
    await expect(page.getByText(name, { exact: true })).toHaveCount(1)
    await page.waitForTimeout(300)
    await page.screenshot({ scale: 'css', path: testInfo.outputPath(name + '.png') })
  }
  await by('Shut down').click()
  await expect(by('Confirm')).toBeVisible()
  await by('Cancel').click()
  await by('Apps').click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await by('Close').click()
  await by('Settings').click()
  for (const theme of ['Daylight', 'Ember', 'AMOLED Black', 'Pulse', 'Orbit']) {
    await page.locator('.option').filter({ hasText: theme }).click()
    await expect(page.locator('.halo')).toHaveAttribute('data-theme', theme)
    await by('Dock').click()
    await page.waitForTimeout(240)
    await page.screenshot({ scale: 'css', path: testInfo.outputPath(theme + '.png') })
    await by('Settings').click()
  }
  await by('Edit portrait widgets').click()
  await by('Hide').first().click()
  await by('Close').click()
  await by('Dock').click()
  await expect(page.locator('.tile')).toHaveCount(3)
  await page.setViewportSize({ width: 844, height: 390 })
  await expect(page.locator('.tile')).toHaveCount(4)
  for (const profile of ['Gaming', 'Developer', 'Focus', 'Standby']) {
    await by('Switch profile').click()
    await page.locator('.option').filter({ hasText: profile }).click()
    await page.screenshot({ scale: 'css', path: testInfo.outputPath(profile + '.png') })
  }
  await by('Exit standby').click()
  await page.reload()
  await expect(page.locator('.host')).toBeVisible()
  await expect(page.locator('.profile')).toContainText('Focus')
  expect(errors).toEqual([])
})

test('loss of telemetry disables controls, then resumes without replaying commands', async ({
  page,
}) => {
  let channel: import('@playwright/test').WebSocketRoute | undefined
  const sent: string[] = []
  page.on('request', (r) => {
    if (r.url().includes('/actions/')) sent.push(r.url())
  })
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    channel = ws
    ws.connectToServer()
  })
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await page.getByRole('button', { name: 'Pair display' }).click()
  const mute = page.getByRole('button', { name: 'Mute', exact: true })
  await expect(mute).toBeEnabled({ timeout: 12000 })
  await mute.click()
  await expect.poll(() => sent.length).toBe(1)
  await expect(page.getByRole('slider', { name: 'Volume' })).toBeEnabled()
  await page.getByRole('slider', { name: 'Volume' }).press('ArrowRight')
  await expect.poll(() => sent.length).toBe(2)
  const slider = page.getByRole('slider', { name: 'Volume' })
  await expect(slider).toBeEnabled()
  await slider.tap({ position: { x: 34, y: 22 } })
  await expect.poll(() => sent.length).toBe(3)
  await expect(slider).toBeEnabled()
  await channel!.close({ code: 1000 })
  await expect(mute).toBeDisabled()
  await expect(mute).toBeEnabled({ timeout: 14000 })
  expect(sent.length).toBe(3)
  await page.getByRole('button', { name: 'Settings' }).click()
  await page.getByRole('button', { name: 'PCs & permissions' }).click()
  await page.getByRole('button', { name: 'Unpair this device' }).click()
  await page.getByRole('button', { name: 'Confirm' }).click()
  await expect(page.getByLabel('One-time code')).toBeVisible({ timeout: 12000 })
})

test('a silent stream times out and returning from offline opens one new stream', async ({
  page,
}) => {
  let streams = 0
  let hold = false
  let commands = 0
  page.on('request', (r) => {
    if (r.url().includes('/actions/')) commands++
  })
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    streams++
    const server = ws.connectToServer()
    server.onMessage((message) => {
      if (!hold) ws.send(message)
    })
  })
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await page.getByRole('button', { name: 'Pair display' }).click()
  const mute = page.getByRole('button', { name: 'Mute', exact: true })
  await expect(mute).toBeEnabled({ timeout: 12000 })
  hold = true
  await expect(mute).toBeDisabled({ timeout: 10000 })
  hold = false
  await expect(mute).toBeEnabled({ timeout: 12000 })
  expect(streams).toBe(2)
  await page.evaluate(() => window.dispatchEvent(new Event('offline')))
  await expect(mute).toBeDisabled()
  await page.locator('.host').click()
  await expect(page.getByRole('button', { name: 'Reconnect now' })).toBeVisible()
  await page.evaluate(() => window.dispatchEvent(new Event('online')))
  await expect(page.getByRole('region', { name: 'Connection details' })).toContainText('Fresh', {
    timeout: 12000,
  })
  await page.getByRole('button', { name: 'Close' }).click()
  await expect(mute).toBeEnabled()
  expect(streams).toBe(3)
  expect(commands).toBe(0)
})

test('desk layout respects iPhone safe areas, sensor cards and power expiry', async ({
  page,
}, testInfo) => {
  const by = (name: string) => page.getByRole('button', { name, exact: true })
  const requests: string[] = []
  page.on('request', (r) => {
    if (r.url().includes('/actions/')) requests.push(r.url())
  })
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await by('Pair display').click()
  await expect(by('Weather forecast')).toContainText('26°', { timeout: 12000 })
  await page.evaluate(() => document.fonts.ready)
  const checkFit = async (w: number, h: number) => {
    await page.setViewportSize({ width: w, height: h })
    await page.evaluate((portrait) => {
      const style = document.querySelector<HTMLElement>('.halo')!.style
      style.setProperty('--top', portrait ? '47px' : '4px')
      style.setProperty('--bottom', portrait ? '34px' : '21px')
      style.setProperty('--gutter', portrait ? '16px' : '47px')
    }, w < h)
    await page.waitForTimeout(350)
    expect(
      await page.evaluate(() =>
        [
          ...document.querySelectorAll(
            '.frame,.content,.dock,.clockPane,.tile,.digits,.quick button,nav,.wxLine,.level',
          ),
        ]
          .filter((e) => e.scrollHeight > e.clientHeight + 3 || e.scrollWidth > e.clientWidth + 3)
          .map((e) => e.className),
      ),
    ).toEqual([])
  }
  for (const [w, h] of [
    [390, 797],
    [390, 844],
    [844, 390],
    [390, 797],
  ])
    await checkFit(w, h)
  await by('Monitor').click()
  await by('Sensors').click()
  await by('Fan').click()
  await expect(by('Fan')).toContainText('2200')
  await expect(page.getByText('Fastest reported fan · ASUS WMI')).toBeVisible()
  await by('VRAM').click()
  await expect(page.getByText(/^low .* avg .* peak .* %$/)).toBeVisible({ timeout: 12000 })
  await page.screenshot({ scale: 'css', path: testInfo.outputPath('hardware.png') })
  await by('Performance').click()
  await by('CPU temp').click()
  await expect(by('CPU temp')).toContainText('61')
  await expect(page.getByText('NVIDIA FrameView', { exact: true }).first()).toBeVisible()
  await by('FPS').click()
  await expect(page.locator('.sensorHelp')).toContainText('Open Sensors on the PC')
  await by('Settings').click()
  await by('Edit portrait widgets').click()
  await by('Hide').first().click()
  await page.getByLabel('Add a widget').selectOption('battery')
  await expect(page.locator('.layoutPreview')).toContainText('PC battery')
  await page.screenshot({ scale: 'css', path: testInfo.outputPath('layout.png') })
  await by('Close').click()
  await by('Dock').click()
  await expect(page.locator('.tiles')).toContainText('PC battery')
  await checkFit(390, 797)
  await checkFit(844, 390)
  await expect(page.locator('.tiles')).not.toContainText('PC battery')
  await by('Settings').click()
  await by('Edit landscape widgets').click()
  await by('Copy from portrait').click()
  await by('Close').click()
  await by('Dock').click()
  await expect(page.locator('.tiles')).toContainText('PC battery')
  await checkFit(844, 390)
  await by('Control').click()
  await by('Restart').click()
  await expect(page.getByText(/Confirm within/)).toBeVisible()
  await expect(by('Confirm')).toBeDisabled({ timeout: 24000 })
  await expect(page.getByText(/Confirmation expired/)).toBeVisible()
  await by('Cancel').click()
  expect(requests).toEqual([])
})

test('workspace shows healthy and unavailable services without endpoint details', async ({
  page,
}) => {
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await page.getByRole('button', { name: 'Pair display' }).click()
  await page.getByRole('button', { name: 'Tools' }).click()
  const row = (name: string) => page.locator('.line').filter({ hasText: name })
  await expect(row('Dock health')).toContainText('200 ·', { timeout: 24000 })
  await expect(row('Protected demo')).toContainText('401 ·', { timeout: 24000 })
  await row('Protected demo').click()
  const checks = page.locator('details.service').filter({ hasText: 'Protected demo' })
  await expect(checks).toContainText(/0 healthy · 0 warnings · [1-9][0-9]* failed/)
  await expect(checks.locator('.down').first()).toBeVisible()
  await expect(page.locator('body')).not.toContainText('/api/v1/status')
  await expect(page.locator('.host .off')).toHaveCount(0)
})

test('workspace agenda, media and task editing stay usable after rotation', async ({
  page,
}, testInfo) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await button('Pair display').click()
  await button('Tools').click()
  const agenda = page.getByRole('region', { name: 'PC calendar' })
  await expect(agenda).toContainText('Desk review', { timeout: 14000 })
  await expect(agenda).toContainText('All day')
  await expect(agenda).not.toContainText('private details')
  await expect(page.locator('.media')).toContainText('Test track')
  await expect(page.locator('.media progress')).toHaveAttribute('value', '43')
  const change = page.waitForResponse((r) => r.url().endsWith('/actions/play'))
  await button('Pause').click()
  expect((await change).status()).toBe(200)
  const today = page.locator('.calendar .today')
  await expect(today).toHaveClass(/marked/)
  await today.click()
  await expect(agenda).toContainText('On this day')
  await page.getByLabel('Task', { exact: true }).fill('First draft')
  await button('Add task').click()
  await button('Edit task First draft').click()
  await page.getByLabel('Task', { exact: true }).fill('Final review')
  await button('Save task').click()
  await expect(button('Edit task Final review')).toBeVisible()
  await expect(page.getByText('First draft')).toHaveCount(0)
  await page.setViewportSize({ width: 844, height: 390 })
  await expect(agenda).toContainText('Desk review')
  await agenda.scrollIntoViewIfNeeded()
  await page.screenshot({ path: testInfo.outputPath('agenda.png'), scale: 'css' })
  await page.setViewportSize({ width: 320, height: 568 })
  expect(
    await page
      .locator('.columns .box')
      .evaluateAll((boxes) =>
        boxes
          .filter((b) => b.scrollWidth > b.clientWidth + 2)
          .map((b) => b.querySelector('h3')?.textContent),
      ),
  ).toEqual([])
  await button('Remove task').click()
  await expect(page.getByText('Final review')).toHaveCount(0)
})

test('smart device values, offline states and approved buttons', async ({ page }, testInfo) => {
  const by = (name: string) => page.getByRole('button', { name, exact: true })
  const actions: string[] = []
  page.on('request', (r) => {
    if (r.url().includes('/actions/')) actions.push(r.url())
  })
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await by('Pair display').click()
  await by('Tools').click()
  const box = page.locator('.box').filter({ hasText: 'Smart devices' })
  await expect(box).toContainText('23.5 °C', { timeout: 14000 })
  await expect(box).toContainText('Retained')
  await expect(box).not.toContainText(/demo\/|private-retained-data/)
  await expect(box.locator('.line').filter({ hasText: 'Spare' }).getByRole('button')).toBeDisabled()
  await box.scrollIntoViewIfNeeded()
  await page.screenshot({ path: testInfo.outputPath('devices.png'), scale: 'css' })
  await by('Demo lamp on').click()
  await by('Cancel').click()
  expect(actions).toEqual([])
  await by('Demo lamp on').click()
  const sent = page.waitForResponse((r) => r.url().endsWith('/actions/mqtt'))
  await by('Confirm').click()
  const receipt = await sent
  expect(receipt.status()).toBe(200)
  expect(receipt.request().postDataJSON().value).toBe('Demo lamp on')
  const row = box.locator('.line').filter({ hasText: 'Demo light' })
  await expect(row.getByRole('button')).toBeEnabled()
  const state = (await row.innerText()).includes('· on') ? 'off' : 'on'
  await row.getByRole('button').click()
  await by('Confirm').click()
  await expect(row).toContainText('· ' + state, { timeout: 10000 })
  expect(actions.length).toBe(2)
})

test('a live permission change refreshes the dock without another code', async ({ page }) => {
  const by = (name: string) => page.getByRole('button', { name, exact: true })
  const name = 'Access-' + randomBytes(6).toString('hex')
  const setDesktopAccess = (state: 'monitor' | 'weather') =>
    writeFileSync('test-results/' + name + '.txt', state)
  let codes = 0
  page.on('request', (request) => {
    if (request.url().endsWith('/api/v1/pair')) codes++
  })
  await page.goto('/')
  await page.getByLabel('Device name').fill(name)
  await page.getByLabel('One-time code').fill('12345678')
  await by('Pair display').click()
  await expect(by('Mute')).toBeEnabled({ timeout: 12000 })
  await expect(by('Weather forecast')).toBeVisible()
  setDesktopAccess('monitor')
  await expect(by('Mute')).toBeDisabled({ timeout: 12000 })
  await expect(by('Weather forecast')).toHaveCount(0)
  await page.locator('.host').click()
  await expect(page.getByText(/Device [A-F0-9]{6}/)).toBeVisible()
  await expect(page.getByText('Off', { exact: true })).toHaveCount(4)
  setDesktopAccess('weather')
  await expect(page.getByText('On', { exact: true })).toHaveCount(2, { timeout: 12000 })
  await by('Close').click()
  await expect(by('Mute')).toBeEnabled()
  await expect(by('Weather forecast')).toBeVisible()
  expect(codes).toBe(1)
})

test('phone weather is opt-in, rounded, refreshable and reversible', async ({ page, context }) => {
  await context.setGeolocation({ latitude: 19.076543, longitude: 72.872468 })
  await context.grantPermissions(['geolocation'])
  const by = (name: string) => page.getByRole('button', { name, exact: true })
  const requests: { lat: number; lon: number }[] = []
  page.on('request', (r) => {
    if (r.url().endsWith('/weather/forecast')) requests.push(r.postDataJSON())
  })
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await by('Pair display').click()
  await expect(by('Weather forecast')).toContainText('Bengaluru', { timeout: 12000 })
  await by('Weather forecast').click()
  expect(requests.every((r) => r.lat === 12.97 && r.lon === 77.59)).toBeTruthy()
  await by('Use current location').click()
  await expect(by('Change weather location')).toContainText('Near me')
  await expect.poll(() => requests.at(-1)).toEqual({ lat: 19.08, lon: 72.87 })
  await expect(page.locator('.wxHours>div')).toHaveCount(6)
  expect(await page.evaluate(() => localStorage.getItem('halo-settings'))).not.toMatch(
    /19\.07|19\.08|72\.87/,
  )
  await page.reload()
  await expect(by('Weather forecast')).toContainText('Near me', { timeout: 12000 })
  await by('Weather forecast').click()
  await context.setGeolocation({ latitude: 28.612345, longitude: 77.224567 })
  await by('Update location').click()
  await expect.poll(() => requests.at(-1), { timeout: 16000 }).toEqual({ lat: 28.61, lon: 77.22 })
  await by('Stop using location').click()
  await expect(by('Change weather location')).toContainText('Bengaluru')
  await page.reload()
  await expect(by('Weather forecast')).toContainText('Bengaluru')
})

test('location denial keeps the configured city', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (_ok: unknown, fail: (e: { code: number }) => void) =>
          fail({ code: 1 }),
      },
    })
  })
  const by = (name: string) => page.getByRole('button', { name, exact: true })
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await by('Pair display').click()
  await by('Weather forecast').click()
  await by('Use current location').click()
  await expect(
    page.getByRole('status').filter({ hasText: 'Location permission is off' }),
  ).toContainText('Showing Bengaluru')
  await expect(by('Change weather location')).toContainText('Bengaluru')
  await expect(page.locator('.wxDays>div')).toHaveCount(5)
})

test('of two open pages only the one in use stores changes and reminds', async ({
  page,
  context,
}) => {
  await context.addInitScript(() => {
    const set = Storage.prototype.setItem
    Storage.prototype.setItem = function (key: string, value: string) {
      const page = window as unknown as { writes?: number }
      if (key === 'halo-settings') page.writes = (page.writes || 0) + 1
      return set.call(this, key, value)
    }
  })
  const by = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
  const stored = () => page.evaluate(() => localStorage.getItem('halo-settings'))
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await by(page, 'Pair display').click()
  await expect.poll(stored, { timeout: 12000 }).toContain('"kept":true')
  // On Android the browser tab and the Home Screen app share one storage.
  const tab = await context.newPage()
  await tab.goto('/')
  await expect(by(tab, 'Mute')).toBeEnabled({ timeout: 12000 })
  const writes = () => tab.evaluate(() => (window as unknown as { writes: number }).writes)
  const before = await writes()
  await page.bringToFront()
  await by(page, 'Settings').click()
  await page.locator('.option').filter({ hasText: 'Pulse' }).click()
  await expect(tab.locator('.halo')).toHaveAttribute('data-theme', 'Pulse')
  // Writing it back could undo something newer, and both pages would never come to rest.
  await tab.waitForTimeout(500)
  expect(await writes()).toBe(before)
  // News from another page can be older than what this one has stored since.
  await tab.evaluate(() => {
    const saved = JSON.parse(localStorage.getItem('halo-settings')!)
    const newValue = JSON.stringify({ ...saved, theme: 'Daylight', hour24: true })
    window.dispatchEvent(new StorageEvent('storage', { key: 'halo-settings', newValue }))
  })
  await tab.waitForTimeout(300)
  await expect(tab.locator('.halo')).toHaveAttribute('data-theme', 'Pulse')

  await tab.evaluate(() => {
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => true })
    document.hasFocus = () => false
    document.dispatchEvent(new Event('visibilitychange'))
  })
  await page.evaluate(() => {
    const saved = JSON.parse(localStorage.getItem('halo-settings')!)
    const tasks = [{ id: 1, text: 'Call home', due: '2026-01-01T09:00', done: false }]
    localStorage.setItem('halo-settings', JSON.stringify({ ...saved, tasks }))
  })
  // Time enough for the page in the background to tick the reminder off unseen.
  await tab.waitForTimeout(2500)
  await page.reload()
  await expect(page.locator('.due')).toContainText('Call home', { timeout: 12000 })
})

test('calendar days never prefill a reminder that is already due', async ({ page }) => {
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await page.clock.setFixedTime(new Date(2026, 11, 15, 15, 30))
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await button('Pair display').click()
  await button('Tools').click()
  const reminder = page.locator('input[type=datetime-local]')
  const pick = (day: string) => page.locator('.calendar').getByText(day, { exact: true }).click()

  await pick('15')
  await expect(reminder).toHaveValue('2026-12-15T16:00')
  await page.getByLabel('Task', { exact: true }).fill('Call the bank')
  await button('Add task').click()
  await expect(button('Edit task Call the bank')).toBeVisible()
  await page.waitForTimeout(1500)
  await expect(page.getByText(/^Reminder ·/)).toHaveCount(0)

  await pick('20')
  await expect(reminder).toHaveValue('2026-12-20T09:00')
  await button('2026-12-20 · Show all').click()
  await expect(reminder).toHaveValue('')
  await pick('10')
  await expect(reminder).toHaveValue('')

  // Browsing past days while editing keeps the reminder that is already set.
  await button('2026-12-10 · Show all').click()
  await button('Edit task Call the bank').click()
  await pick('10')
  await expect(reminder).toHaveValue('2026-12-15T16:00')
})
