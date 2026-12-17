import { test, expect } from '@playwright/test'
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
  for (const name of ['Monitor', 'Workspace', 'Settings', 'Control']) {
    await by(name === 'Workspace' ? 'Tools · Workspace' : name).click()
    await expect(page.locator('h1')).toHaveText(name)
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
