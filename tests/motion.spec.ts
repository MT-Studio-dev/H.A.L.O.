import { test, expect, type Page } from '@playwright/test'

const by = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
async function pair(page: Page) {
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await by(page, 'Pair display').click()
  await expect(by(page, 'Mute')).toBeEnabled({ timeout: 12000 })
}
const moving = (page: Page) => page.evaluate(() => document.getAnimations().length)

test('nothing moves when the phone or the user asks for that', async ({ page }) => {
  await pair(page)
  expect(await moving(page)).toBeGreaterThan(3)
  await by(page, 'Settings').click()
  await page.getByLabel('Animations').uncheck()
  for (const name of ['Monitor', 'Control', 'Tools', 'Settings', 'Dock']) {
    await by(page, name).click()
    expect(await moving(page), name).toBe(0)
    // Neither does the wallpaper give way to the page.
    const photo = await page.evaluate(
      () => getComputedStyle(document.querySelector('.halo')!, '::before').transform,
    )
    expect(photo, name).toBe('none')
  }
  // Without a transition the satellites would jump on with every reading.
  const places = () =>
    page.evaluate(() =>
      [getComputedStyle(document.querySelector('.brand i')!)]
        .concat(getComputedStyle(document.querySelector('.sky i')!, '::after'))
        .map((s) => s.transform),
    )
  const before = await places()
  await page.waitForTimeout(4500)
  expect(await places()).toEqual(before)
  await expect(page.locator('.tile').first()).toContainText(/\d+%/)
  await by(page, 'Settings').click()
  await page.getByLabel('Animations').check()
  await expect(page.getByText('Reduce Motion')).toHaveCount(0)

  await page.emulateMedia({ reducedMotion: 'reduce' })
  await by(page, 'Dock').click()
  expect(await moving(page)).toBe(0)
  await by(page, 'Settings').click()
  await expect(page.getByText('Nothing moves because')).toBeVisible()
})

test('without animations, numbers and rings show each reading at once', async ({ page }) => {
  await busy(page, () => ({ ...heavy, cpu: Math.floor(Date.now() / 2500) % 2 ? 10 : 90 }))
  await pair(page)
  await by(page, 'Settings').click()
  await page.getByLabel('Animations').uncheck()
  // Everything that can be seen until both readings were there, picture by picture.
  const seen = (selector: string, attribute = '') =>
    page.evaluate(
      ([selector, attribute]) =>
        new Promise<string[]>((done) => {
          const values = new Set<string>()
          const start = performance.now()
          const look = () => {
            const e = document.querySelector(selector)
            values.add(((attribute ? e?.getAttribute(attribute) : e?.textContent) || '').trim())
            const time = performance.now() - start
            if (time < 6000 || (values.size < 2 && time < 15000)) requestAnimationFrame(look)
            else done([...values].sort())
          }
          look()
        }),
      [selector, attribute],
    )
  await by(page, 'Dock').click()
  await expect(page.locator('.tile .value').first()).toContainText(/^[19]0%$/, { timeout: 9000 })
  expect(await seen('.tile .value')).toEqual(['10%', '90%'])
  await by(page, 'Monitor').click()
  expect(await seen('.rings .load', 'stroke-dasharray')).toHaveLength(2)
})

test('everything can be seen although iOS takes the open app for a hidden one', async ({
  page,
}) => {
  await pair(page)
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => true })
  })
  // Whatever still moved now would stay at its first picture on the phone.
  await expect(page.locator('.halo')).toHaveAttribute('data-motion', 'off')
  expect(await moving(page)).toBe(0)
  await by(page, 'Monitor').click()
  expect(await moving(page)).toBe(0)
})

/** Readings as wide as they get. The demo PC hardly does anything, and may have no battery. */
async function busy(page: Page, readings: () => object) {
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    const server = ws.connectToServer()
    server.onMessage((m) => ws.send(JSON.stringify({ ...JSON.parse(m as string), ...readings() })))
  })
}
const heavy = {
  host: 'DESKTOP-4F7K2QX',
  cpu: 100,
  gpu: 100,
  ram: 99.6,
  down: 938.4,
  up: 112.6,
  fps: 239.6,
  cpuTemp: 81,
  gpuTemp: 79,
  cpuClock: 4920,
  gpuPower: 285,
  ramTotal: 127.7,
  ramFree: 11.2,
  battery: 100,
}

test('Monitor uses both sides of a phone in landscape', async ({ page }, testInfo) => {
  // Without a game there is a text in place of the chart, the longest one.
  await busy(page, () => ({ ...heavy, fps: null }))
  await page.setViewportSize({ width: 844, height: 390 })
  await pair(page)
  await by(page, 'Monitor').click()
  await expect(page.locator('.live')).toBeVisible()
  for (const [width, height] of [
    [844, 390],
    [915, 412],
    [667, 375],
    [740, 320],
  ]) {
    await page.setViewportSize({ width, height })
    for (const group of ['Performance', 'FPS', 'Sensors', 'CPU clock', 'GPU temp']) {
      if (group === 'GPU temp') await by(page, 'Performance').click()
      await by(page, group).click()
      await page.waitForTimeout(400)
      const size = width + 'x' + height + ' ' + group
      await page.screenshot({ scale: 'css', path: testInfo.outputPath(size + '.png') })
      // How much of the visible height either side covers, and what does not fit.
      const { left, right, sight, help, cut } = await page.evaluate(() => {
        const area = document.querySelector('.content')!.getBoundingClientRect()
        const covered = [0, 0]
        for (const box of document.querySelectorAll('.monitor .box')) {
          const { left, top, bottom } = box.getBoundingClientRect()
          const seen = Math.min(bottom, area.bottom) - Math.max(top, area.top)
          covered[left < area.left + area.width / 3 ? 0 : 1] += Math.max(0, seen) / area.height
        }
        const plot = document.querySelector('.chart, .sensorHelp')!,
          chart = plot.getBoundingClientRect(),
          frame = document.querySelector('.readings')!.getBoundingClientRect()
        const cut = [...document.querySelectorAll('.stat, .plot .line, .legend b, .sensorHelp')]
          .filter((e) => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 4)
          .map((e) => e.className + ' ' + e.textContent)
        if (chart.height < 27 || chart.bottom > frame.bottom) cut.push('flat ' + chart.height)
        // The name of the reading stays in one piece.
        const name = document.querySelector('.plot strong')!
        if (name.getClientRects().length !== 1 || name.getBoundingClientRect().height > 30)
          cut.push('broken ' + name.textContent)
        // On a very low screen a long text ends below. It can be scrolled to.
        const help = plot.matches('.sensorHelp'),
          sight = help || area.bottom >= chart.bottom
        return { left: covered[0], right: covered[1], sight, help, cut }
      })
      expect(left, size).toBeGreaterThan(0.93)
      expect(right, size).toBeGreaterThan(0.93)
      // The chart of the chosen reading is in sight without scrolling.
      expect(sight, size).toBe(true)
      expect(help, size).toBe(group === 'FPS')
      expect(cut, size).toEqual([])
    }
  }
})

test('the alert opens the chart of the hot part and stays calm around the limit', async ({
  page,
}) => {
  let [cpuTemp, gpuTemp] = [70, 90]
  await busy(page, () => ({ ...heavy, cpuTemp, gpuTemp }))
  await pair(page)
  const alert = page.getByRole('button', { name: /Check temperatures/ })
  await expect(alert).toContainText('90 °C')
  await by(page, 'Switch profile').click()
  await page.locator('.option').filter({ hasText: 'Gaming' }).click()
  // One degree below the limit is not worth to come and go with every reading.
  gpuTemp = 84
  await expect(alert).toContainText('84 °C', { timeout: 6000 })
  await expect(page.locator('.tile.hot')).toHaveText(/GPU temp84/)
  await alert.click()
  await expect(by(page, 'GPU temp')).toHaveAttribute('aria-pressed', 'true')
  await by(page, 'CPU').click()
  await alert.click()
  await expect(by(page, 'GPU temp')).toHaveAttribute('aria-pressed', 'true')
  // The halo on this page agrees with it.
  await expect(page.locator('.live.hot')).toHaveCount(1)
  // Another limit counts at once.
  const limit = (alert: number) =>
    page.evaluate((alert) => {
      const saved = JSON.parse(localStorage.getItem('halo-settings')!)
      localStorage.setItem('halo-settings', JSON.stringify({ ...saved, alert }))
      window.dispatchEvent(new StorageEvent('storage', { key: 'halo-settings' }))
    }, alert)
  await limit(86)
  await expect(alert).toHaveCount(0)
  await expect(page.locator('.live.hot')).toHaveCount(0)
  await limit(84)
  await expect(alert).toBeVisible()
  // It is about the part that has reached the limit, even if the other one is warmer by now.
  ;[cpuTemp, gpuTemp] = [83, 82]
  await expect(alert).toContainText('82 °C', { timeout: 6000 })
  await expect(page.locator('.rings')).toContainText('82°GPU')
  ;[cpuTemp, gpuTemp] = [70, 79]
  await expect(alert).toHaveCount(0, { timeout: 6000 })
})

test('a reminder and the alert share the header and cover nothing', async ({
  page,
  browserName,
}, testInfo) => {
  let cpuTemp = 96
  await busy(page, () => ({ ...heavy, cpuTemp }))
  await pair(page)
  const set = (changes: object) =>
    page.evaluate((changes) => {
      const saved = JSON.parse(localStorage.getItem('halo-settings')!)
      localStorage.setItem('halo-settings', JSON.stringify({ ...saved, ...changes }))
      window.dispatchEvent(new StorageEvent('storage', { key: 'halo-settings' }))
    }, changes)
  const sizes = [
    [320, 568],
    [390, 844],
    [844, 390],
    [667, 375],
  ]
  // Without a reminder the alert stands between the other parts of the header.
  for (const [width, height] of sizes) {
    await page.setViewportSize({ width, height })
    await page.waitForTimeout(300)
    const parts = await page.evaluate(() => {
      const all = [...document.querySelectorAll('.brand, .alert, .host, .profile, .content')]
      const seen = all.map((e) => e.getBoundingClientRect()).filter((b) => b.width)
      const [alert, below] = [document.querySelector('.alert')!, seen.at(-1)!]
      return {
        order: seen.slice(0, -1).every((b, i) => !i || b.left >= seen[i - 1].right),
        fits: seen.at(-2)!.right <= innerWidth && alert.getBoundingClientRect().bottom <= below.top,
      }
    })
    expect(parts, width + 'x' + height).toEqual({ order: true, fits: true })
  }
  const text = 'Send the invoice to the printing company before the weekend starts'
  const due = '2026-01-01T09:00'
  await set({ tasks: [{ id: 1, text, due, done: false }] })
  for (const [width, height] of sizes) {
    await page.setViewportSize({ width, height })
    for (const name of ['Dock', 'Monitor']) {
      await by(page, name).click()
      await page.waitForTimeout(700)
      const size = width + 'x' + height + ' ' + name
      await page.screenshot({ scale: 'css', path: testInfo.outputPath(size + '.png') })
      await expect(page.locator('.alert')).toHaveCount(1)
      const covered = await page.evaluate(() => {
        const box = (selector: string) => document.querySelector(selector)!.getBoundingClientRect()
        const [card, alert, page] = [box('.due'), box('.alert'), box('.content')]
        return {
          over: Math.max(0, Math.min(card.right, alert.right) - Math.max(card.left, alert.left)),
          low: Math.max(card.bottom, alert.bottom) - page.top,
        }
      })
      expect(covered.over, size).toBe(0)
      // A long reminder has two lines on a narrow phone and may reach into the gap below.
      expect(covered.low, size).toBeLessThan(12)
    }
  }
  // It stays below the finger that presses it.
  const alert = page.locator('.alert'),
    box = (await alert.boundingBox())!
  await page.mouse.move(box.x + box.width - 6, box.y + box.height / 2)
  await page.mouse.down()
  await page.waitForTimeout(250)
  expect(Math.abs((await alert.boundingBox())!.x - box.x)).toBeLessThan(6)
  await page.mouse.up()
  await expect(by(page, 'CPU temp')).toHaveAttribute('aria-pressed', 'true')
  // Next to a reminder alone, the button of the PC loses its name only for the eyes.
  cpuTemp = 60
  await expect(alert).toHaveCount(0, { timeout: 6000 })
  const host = (await page.getByRole('button', { name: /^DESKTOP-4F7K2QX/ }).boundingBox())!
  expect(Math.min(host.width, host.height)).toBeGreaterThanOrEqual(44)
  cpuTemp = 96
  await expect(alert).toHaveCount(1, { timeout: 6000 })
  await by(page, 'Dock').click()
  await set({ profile: 'Standby', tasks: [{ id: 1, text: text + ' ' + text, due, done: false }] })
  await page.setViewportSize({ width: 844, height: 390 })
  if (browserName === 'chromium') {
    // The camera of an iPhone takes some of the width.
    const phone = await page.context().newCDPSession(page)
    const insets = { left: 47, leftMax: 47, right: 47, rightMax: 47 }
    await phone.send('Emulation.setSafeAreaInsetsOverride', { insets })
  }
  await expect(by(page, 'Exit standby')).toBeVisible()
  await page.waitForTimeout(700)
  await page.screenshot({ scale: 'css', path: testInfo.outputPath('standby.png') })
  const over = await page.evaluate(() => {
    const box = (selector: string) => document.querySelector(selector)!.getBoundingClientRect()
    return [
      Math.max(box('.due').bottom, box('.alert').bottom) - box('.standby .digits').top,
      box('.due').right - box('.alert').left,
    ]
  })
  // The box of the digits is a little higher than what can be seen of them.
  expect(over[0]).toBeLessThan(24)
  expect(over[1]).toBeLessThanOrEqual(0)
})

/** The worst that can be seen of the chart for a while: how far it jumps ahead, how far its dot is
    from the line, and what is missing at the left edge. */
const watchChart = (page: Page, time: number) =>
  page.evaluate(
    (time) =>
      new Promise<{ way: number; dot: number; gap: number }>((done) => {
        const worst = { way: 0, dot: 0, gap: 0 }
        const end = performance.now() + time
        const look = () => {
          const chart = document.querySelector('.chart')!.getBoundingClientRect(),
            svg = document.querySelector('.chart .spark')!,
            { a, e } = new DOMMatrix(getComputedStyle(svg).transform)
          const line = svg.querySelector('g:last-of-type polyline')!.getAttribute('points')!
          const points = line.split(' ').map((p) => {
            const [x, y] = p.split(',').map(Number)
            return [a * (x / 300) * chart.width + e, (y / 50) * chart.height]
          })
          // Where the line meets the right edge of the chart right now.
          const n = points.findIndex(([x]) => x >= chart.width)
          const [from, to] = points.slice(n < 0 ? -2 : n - 1)
          const height = from[1] + ((to[1] - from[1]) * (chart.width - from[0])) / (to[0] - from[0])
          const dot = document.querySelector('.chart .tip')!.getBoundingClientRect().top - chart.top
          worst.way = Math.max(worst.way, e)
          worst.dot = Math.max(worst.dot, Math.abs(dot - height))
          worst.gap = Math.max(worst.gap, points[0][0])
          if (performance.now() < end) requestAnimationFrame(look)
          else done(worst)
        }
        look()
      }),
    time,
  )

test('the chart glides from edge to edge, with its dot at the end of the line', async ({
  page,
}) => {
  let cpu = 15,
    count = 0,
    time = 0
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    const server = ws.connectToServer()
    server.onMessage((m) => {
      const d = JSON.parse(m as string)
      // A busy PC leaves out a reading now and then. Here it is every third one, however slow
      // the PC of this test is: after a longer gap, the page starts a new line.
      if (!d.history && ++count % 3 === 0) return
      time = d.time = d.history ? d.time : time + (count % 3 === 1 ? 4000 : 2000)
      // Two of three came a moment early, so that three at once leave the chart after a pause.
      const past = (_: unknown, i: number) => ({
        time: time - (39 - i) * 2000 - (i % 3 ? 10 : 0),
        cpu: 15 + i,
      })
      if (d.history) d.history = Array.from({ length: 40 }, past)
      cpu = 100 - cpu
      ws.send(JSON.stringify({ ...d, cpu }))
    })
  })
  await pair(page)
  await by(page, 'Monitor').click()
  await by(page, 'Time range, 6 min').click()
  await page.waitForTimeout(2500)
  const worst = await watchChart(page, 9000)
  // One reading further is about a thirtieth of the width.
  expect(worst.way).toBeGreaterThan(7)
  expect(worst.dot).toBeLessThan(2)
  expect(worst.gap).toBeLessThan(1)
})

test('the dot stays on the line when two readings come together', async ({ page }) => {
  const all: { time: number; cpu: number }[] = []
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    ws.connectToServer().onMessage((m) => {
      const d = JSON.parse(m as string)
      const first = !all.length
      const time = first ? d.time : all.at(-1)!.time + 2000
      if (first) for (let i = 40; i; i--) all.push({ time: time - i * 2000, cpu: 15 + i })
      all.push({ time, cpu: all.length % 2 ? 90 : 10 })
      // One reading gets lost. After a short interruption, the PC sends the whole history again.
      const lost = all.length % 3 === 0,
        again = all.length % 3 === 1
      if (!first && lost) return
      ws.send(JSON.stringify({ ...d, ...all.at(-1), history: first || again ? all : undefined }))
    })
  })
  await pair(page)
  await by(page, 'Monitor').click()
  await by(page, 'Time range, 6 min').click()
  await page.waitForTimeout(2500)
  const worst = await watchChart(page, 9000)
  // Single readings still glide.
  expect(worst.way).toBeGreaterThan(7)
  expect(worst.dot).toBeLessThan(2)
})

test('the numbers beside and inside of the rings keep their place', async ({ page }) => {
  let [cpuClock, ramFree, cpuTemp] = [2900, 7.1, 104]
  await busy(page, () => ({ ...heavy, ramTotal: 16, cpuClock, ramFree, cpuTemp }))
  await pair(page)
  await by(page, 'Monitor').click()
  const look = () =>
    page.evaluate(() => {
      const units = [...document.querySelectorAll('.legend small')].map(
        (e) => e.getBoundingClientRect().left,
      )
      const text = document.querySelector<SVGTextElement>('.rings text')!.getBBox()
      return { units, end: text.x + text.width }
    })
  await expect(page.locator('.legend')).toContainText('2.9GHz')
  await page.waitForTimeout(700)
  const before = await look()
  // 100 degrees with their sign stay on the disc, which has a radius of 38.
  await expect(page.locator('.rings text').first()).toHaveText('104°')
  expect(before.end).toBeLessThan(36)
  ;[cpuClock, ramFree, cpuTemp] = [1000, 7, 60]
  await expect(page.locator('.legend')).toContainText('1.0GHz', { timeout: 6000 })
  await expect(page.locator('.legend')).toContainText('9.0GB')
  const after = await look()
  expect(before.units).toHaveLength(3)
  for (const [i, left] of before.units.entries())
    expect(Math.abs(after.units[i] - left)).toBeLessThan(0.6)
})

test('a graphics chip that wakes up gets its ring at once', async ({ page }) => {
  let gpu: number | null = null
  const past = (d: { time: number }) =>
    Array.from({ length: 100 }, (_, i) => ({ time: d.time - (100 - i) * 2000, cpu: 20, ram: 50 }))
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    const server = ws.connectToServer()
    server.onMessage((m) => {
      const d = JSON.parse(m as string)
      if (d.history) d.history = past(d)
      ws.send(JSON.stringify({ ...d, ...heavy, cpu: 20, ram: 50, gpu, gpuTemp: null }))
    })
  })
  await pair(page)
  await by(page, 'Settings').click()
  await page.getByLabel('Display updates').selectOption('10')
  await by(page, 'Monitor').click()
  await expect(page.locator('.legend')).toContainText('Storage')
  gpu = 40
  // Its first reading is in the history before the page shows it.
  await expect(page.locator('.legend')).toContainText('GPU', { timeout: 12000 })
  const lines = await page
    .locator('.rings .load')
    .evaluateAll((all) => all.map((e) => e.getAttribute('stroke-dasharray')))
  expect(lines).toHaveLength(3)
  expect(lines).not.toContain(null)
})

test('the dock wakes up with the PC, but not at every change of the page', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await by(page, 'Pair display').click()
  const waking = page.locator('.halo[data-waking]')
  await expect(waking).toHaveCount(1, { timeout: 12000 })
  await expect(waking).toHaveCount(0, { timeout: 4000 })
  await by(page, 'Monitor').click()
  await by(page, 'Dock').click()
  await expect(waking).toHaveCount(0)
  // Neither at a short interruption.
  let woke = 0
  await page.exposeFunction('wokeUp', () => woke++)
  await page.evaluate(() => {
    const halo = document.querySelector('.halo')!
    new MutationObserver(() => {
      if (halo.hasAttribute('data-waking')) (window as unknown as { wokeUp(): void }).wokeUp()
    }).observe(halo, { attributes: true, attributeFilter: ['data-waking'] })
    window.dispatchEvent(new Event('offline'))
  })
  await expect(page.locator('.host')).toContainText('Offline')
  await page.evaluate(() => window.dispatchEvent(new Event('online')))
  await expect(by(page, 'Mute')).toBeEnabled({ timeout: 12000 })
  await page.waitForTimeout(600)
  expect(woke).toBe(0)
})

test('the dock rests between two readings, and nothing moves without the PC', async ({ page }) => {
  let silent = false
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    const server = ws.connectToServer()
    server.onMessage((m) => {
      if (!silent) ws.send(m)
    })
  })
  await pair(page)
  await expect(page.locator('.halo[data-waking]')).toHaveCount(0, { timeout: 6000 })
  // One beat moves everything on. Afterwards the phone has nothing to draw.
  const seen = await page.evaluate(
    () =>
      new Promise<boolean[]>((done) => {
        const seen: boolean[] = []
        const look = setInterval(() => {
          seen.push(document.getAnimations().length > 0)
          if (seen.length === 60) {
            clearInterval(look)
            done(seen)
          }
        }, 100)
      }),
  )
  const quiet = seen.filter((moves) => !moves).length / seen.length
  expect(quiet).toBeGreaterThan(0.25)
  expect(quiet).toBeLessThan(0.95)

  // Not even a small thing may go on forever here.
  const endless = () =>
    page.evaluate(() =>
      document
        .getAnimations()
        .filter((a) => a.effect!.getComputedTiming().iterations === Infinity)
        .map((a) => (a as CSSAnimation).animationName),
    )
  expect(await endless()).toEqual([])

  // The satellite on Monitor goes on from reading to reading, but only while the PC is there.
  await by(page, 'Monitor').click()
  const satellite = page.locator('.rings > i')
  const place = () => satellite.evaluate((e) => getComputedStyle(e).transform)
  const start = await place()
  await expect.poll(place, { timeout: 6000 }).not.toBe(start)
  expect(await endless()).toEqual([])
  silent = true
  await page.waitForTimeout(3500)
  const before = await place()
  await page.waitForTimeout(700)
  expect(await place()).toBe(before)
  // Neither do the bars of a song dance on.
  await by(page, 'Control').click()
  const bars = page.locator('.beat i').first()
  await expect
    .poll(() => bars.evaluate((e) => getComputedStyle(e).animationPlayState), { timeout: 20000 })
    .toBe('paused')

  await by(page, 'Switch profile').click()
  await page.locator('.option').filter({ hasText: 'Standby' }).click()
  expect(await endless()).toEqual(['orbit'])
})

test('nothing leaves its box while it moves', async ({ page }) => {
  await busy(page, () => heavy)
  await pair(page)
  for (const [width, height] of [
    [844, 390],
    [390, 844],
  ]) {
    await page.setViewportSize({ width, height })
    await by(page, 'Monitor').click()
    await page.waitForTimeout(300)
    // From the tap on Dock over the whole next beat, picture by picture.
    const worst = await page.evaluate(
      () =>
        new Promise<string[]>((done) => {
          const found = new Set<string>()
          const end = performance.now() + 3200
          const boxes = '.content,.frame,header,nav,.tiles,.tile,.dock,.clockPane,.quick button'
          const look = () => {
            for (const e of document.querySelectorAll(boxes)) {
              const wide = e.scrollWidth - e.clientWidth,
                high = e.scrollHeight - e.clientHeight
              if (e.closest('.monitor') || document.querySelector('.monitor')) continue
              if (wide > 3 || high > 3)
                found.add((e.className || e.tagName) + ' ' + wide + ' ' + high)
            }
            if (performance.now() < end) requestAnimationFrame(look)
            else done([...found])
          }
          ;[...document.querySelectorAll<HTMLElement>('nav button')][0].click()
          look()
        }),
    )
    expect(worst, width + 'x' + height).toEqual([])
  }
})

test('in standby a dot goes around the clock once a minute', async ({ page }) => {
  await pair(page)
  await by(page, 'Switch profile').click()
  await page.locator('.option').filter({ hasText: 'Standby' }).click()
  const angle = () =>
    page.locator('.seconds i').evaluate((e) => {
      const { a, b } = new DOMMatrix(getComputedStyle(e).transform)
      return [(Math.atan2(b, a) * 180) / Math.PI, (Date.now() % 60000) / 1000]
    })
  const late = async () => {
    const [degrees, second] = await angle()
    const late = (((degrees - second * 6) % 360) + 360) % 360
    return Math.min(late, 360 - late)
  }
  // It ticks, so it may be one second behind.
  expect(await late()).toBeLessThan(8)
  // iOS took the page for a hidden one for a while, see above.
  const hide = (hidden: boolean) =>
    page.evaluate((hidden) => {
      Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden })
    }, hidden)
  await hide(true)
  await expect(page.locator('.halo')).toHaveAttribute('data-motion', 'off')
  await page.waitForTimeout(3000)
  await hide(false)
  await expect(page.locator('.halo')).toHaveAttribute('data-motion', 'on')
  await expect.poll(late, { timeout: 3000 }).toBeLessThan(8)
})

test('an installed iPhone app starts below the strip that iOS blurs', async ({
  page,
  browserName,
}) => {
  test.skip(browserName !== 'chromium', 'Only Chrome can pretend to have a status bar')
  await page.addInitScript(() => {
    const installed = !new URLSearchParams(location.search).has('tab')
    Object.defineProperty(navigator, 'standalone', { value: installed })
  })
  const phone = await page.context().newCDPSession(page)
  const bar = (top: number) =>
    phone.send('Emulation.setSafeAreaInsetsOverride', { insets: { top, topMax: top } })
  // The dock moves by up to two pixels to protect the screen.
  const off = (top: number) => async () => {
    const box = await page.locator('header').boundingBox()
    return Math.abs(box!.y - top)
  }
  await pair(page)
  await bar(47)
  await expect.poll(off(47 + 36)).toBeLessThanOrEqual(2)
  // A long panel keeps its title out of it as well.
  await page.locator('.host').click()
  // It still moves up for a moment.
  await page.waitForTimeout(600)
  const panel = await page.getByRole('dialog').boundingBox()
  expect(panel!.y).toBeGreaterThanOrEqual(47 + 36)
  await page.getByRole('dialog').getByRole('button', { name: 'Close' }).click()
  // There is less room now, but no number touches the bar below it.
  await by(page, 'Settings').click()
  await page.locator('.option').filter({ hasText: 'Pulse' }).click()
  await by(page, 'Dock').click()
  for (const [width, height] of [
    [390, 844],
    [375, 812],
  ]) {
    await page.setViewportSize({ width, height })
    await expect
      .poll(() =>
        page.evaluate(() => {
          const edge = (selector: string, side: 'top' | 'bottom') =>
            document.querySelector('.tile ' + selector)!.getBoundingClientRect()[side]
          return edge('.segments', 'top') - edge('.value', 'bottom')
        }),
      )
      .toBeGreaterThan(2)
  }
  // An app that was installed since then starts below the status bar by itself.
  await bar(0)
  await expect.poll(off(10)).toBeLessThanOrEqual(2)
  // Neither does a page in the browser waste the space.
  await page.goto('/?tab')
  await bar(47)
  await expect.poll(off(47)).toBeLessThanOrEqual(2)
})
