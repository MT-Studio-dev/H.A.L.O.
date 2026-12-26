import { randomBytes } from 'node:crypto'
import { test, expect, type Page } from '@playwright/test'

const by = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const halo = (page: Page) => page.locator('.halo')
const offer = (page: Page) => page.getByRole('dialog', { name: 'Saved layouts' })
const choice = (page: Page) => offer(page).locator('.option')

async function pair(page: Page, name: string) {
  await page.goto('/')
  await expect(page.getByLabel('One-time code')).toBeVisible()
  // As in the setup guide: the browser opens the page first, then the Home Screen icon.
  await page.reload()
  await page.getByLabel('Device name').fill(name)
  await page.getByLabel('One-time code').fill('12345678')
  await by(page, 'Pair display').click()
  await expect(by(page, 'Mute')).toBeEnabled({ timeout: 12000 })
}
// The PC has the look as soon as it contains the given text.
const kept = (page: Page, text: string) =>
  page.waitForResponse(
    (r) => r.url().endsWith('/layout') && r.ok() && r.request().postData()!.includes(text),
  )
async function copy(page: Page, from: string) {
  await by(page, 'Settings').click()
  await by(page, 'Copy from another display').click()
  await choice(page).filter({ hasText: from }).click()
}
async function paint(page: Page, theme: string) {
  await by(page, 'Settings').click()
  const saved = kept(page, `"theme":"${theme}"`)
  await page.locator('.option').filter({ hasText: theme }).click()
  await saved
}

async function make(page: Page, macro: string) {
  await by(page, 'Control').click()
  await by(page, 'Edit').click()
  await page.getByLabel('Macro name').fill(macro)
  await page.getByLabel('Add action').selectOption({ label: 'Mute' })
  await by(page, 'Save macro').click()
  await by(page, 'Close').click()
}

test('a layout is kept on the PC, returns by itself and can be copied to another phone', async ({
  page,
  browser,
}) => {
  const name = 'Look ' + randomBytes(4).toString('hex')
  await pair(page, name + ' one')
  // Another profile alone is no layout that somebody else could want.
  await by(page, 'Switch profile').click()
  await page.locator('.option').filter({ hasText: 'Gaming' }).click()
  const context = await browser.newContext({ viewport: page.viewportSize()! })
  try {
    const second = await context.newPage()
    const asked = kept(second, '"theme":"Orbit"')
    await pair(second, name + ' two')
    await asked
    await expect(offer(second)).toHaveCount(0)

    await by(page, 'Switch profile').click()
    await page.locator('.option').filter({ hasText: 'Overview' }).click()
    await by(page, 'Settings').click()
    await by(page, 'Edit portrait widgets').click()
    await by(page, 'Hide').first().click()
    await by(page, 'Close').click()
    await paint(page, 'Ember')
    await by(page, 'Switch profile').click()
    await page.locator('.option').filter({ hasText: 'Standby' }).click()

    // The browser threw away the storage, but the pairing is still there. Even a visit
    // while the PC does not answer must not cost the layout.
    await page.evaluate(() => localStorage.clear())
    await page.context().setOffline(true)
    await page.reload().catch(() => {})
    await page.context().setOffline(false)
    await page.goto('/')
    await expect(halo(page)).toHaveAttribute('data-theme', 'Ember', { timeout: 12000 })
    await expect(page.locator('.tile')).toHaveCount(3)
    await expect(offer(page)).toHaveCount(0)

    // A phone that is paired now gets the question, and only once.
    const third = await (await browser.newContext({ viewport: page.viewportSize()! })).newPage()
    await pair(third, name + ' three')
    await expect(choice(third)).toHaveCount(1)
    await expect(offer(third)).toContainText(name + ' one')
    await by(third, 'Keep the current layout').click()
    await third.reload()
    await expect(by(third, 'Mute')).toBeEnabled({ timeout: 12000 })
    await third.waitForTimeout(1000)
    await expect(offer(third)).toHaveCount(0)
    await third.context().close()

    // The second phone has its own macro and takes over the look of the first.
    await second.evaluate(() => {
      const saved = JSON.parse(localStorage.getItem('halo-settings')!)
      const steps = [{ key: 'mute', value: true }]
      saved.macros = [{ name: 'My evening', profile: 'Focus', steps }]
      localStorage.setItem('halo-settings', JSON.stringify(saved))
    })
    await second.reload()
    await expect(by(second, 'Mute')).toBeEnabled({ timeout: 12000 })
    // The browser tab stays open next to the Home Screen app, with the same storage.
    const tab = await context.newPage()
    await tab.goto('/')
    await expect(by(tab, 'Mute')).toBeEnabled({ timeout: 12000 })
    await second.bringToFront()
    const copied = kept(second, '"theme":"Ember"')
    await copy(second, 'one')
    await expect(halo(second)).toHaveAttribute('data-theme', 'Ember')
    await copied
    // Keyboards and screen readers go on from here.
    await expect(by(second, 'Show the dock')).toBeFocused()
    await by(second, 'Show the dock').click()
    await expect(second.locator('.tile')).toHaveCount(3)
    await expect(halo(tab)).toHaveAttribute('data-theme', 'Ember')
    // Seeing the dock is what makes somebody want the old one back.
    await by(second, 'Settings').click()
    await by(second, 'Copy from another display').click()
    const back = kept(second, 'My evening')
    await by(second, 'Back to my earlier layout').click()
    await expect(halo(second)).toHaveAttribute('data-theme', 'Orbit')
    await expect(by(second, 'Back to my earlier layout')).toHaveCount(0)
    await back
    await by(second, 'Close').click()
    // From here on both go their own way.
    await paint(second, 'Pulse')
    await expect(halo(page)).toHaveAttribute('data-theme', 'Ember')
  } finally {
    await context.close()
  }
})

test('the way back to the earlier layout keeps macros that were made since', async ({
  page,
  browser,
}) => {
  const name = 'Look ' + randomBytes(4).toString('hex')
  await pair(page, name + ' one')
  const told = kept(page, 'Theirs')
  await make(page, 'Theirs')
  await told
  const context = await browser.newContext({ viewport: page.viewportSize()! })
  try {
    const second = await context.newPage()
    await pair(second, name + ' two')
    await by(second, 'Keep the current layout').click()
    const macros = () =>
      second.evaluate(() =>
        JSON.parse(localStorage.getItem('halo-settings')!).macros.map(
          (macro: { name: string }) => macro.name,
        ),
      )
    const take = async () => {
      await copy(second, 'one')
      await by(second, 'Show the dock').click()
      await expect.poll(macros).toEqual(['Theirs'])
    }
    const back = async () => {
      await by(second, 'Settings').click()
      await by(second, 'Copy from another display').click()
      await by(second, 'Back to my earlier layout').click()
      await by(second, 'Close').click()
    }
    await make(second, 'Mine')
    await take()
    await make(second, 'Later')
    await back()
    await expect.poll(macros).toEqual(['Mine', 'Later'])
    // Nor may copying again after a change lose any of them.
    await take()
    await make(second, 'Last')
    await take()
    await take()
    await back()
    await expect.poll(macros).toEqual(['Mine', 'Later', 'Theirs', 'Last'])
  } finally {
    await context.close()
  }
})

test('a phone that pairs again on the open page tells the PC its layout again', async ({
  page,
}) => {
  const name = 'Look ' + randomBytes(4).toString('hex')
  await pair(page, name)
  await paint(page, 'Ember')
  // As after Revoke on Windows. A dock can stay open for weeks, so do not reload it.
  await page.context().clearCookies()
  await page.evaluate(() => window.dispatchEvent(new Event('offline')))
  const told = kept(page, '"theme":"Ember"')
  await page.getByLabel('Device name').fill(name)
  await page.getByLabel('One-time code').fill('12345678')
  await by(page, 'Pair display').click()
  await told
})

test('the standard look stays when somebody goes back to it', async ({ page }) => {
  await pair(page, 'Look ' + randomBytes(4).toString('hex'))
  await paint(page, 'Ember')
  const told = kept(page, '"theme":"Orbit"')
  await page.locator('.option').filter({ hasText: 'Orbit' }).click()
  // Closed before the PC heard of it, and it still knows the other look.
  await page.reload()
  await told
  await expect(halo(page)).toHaveAttribute('data-theme', 'Orbit')
})

test('the question about saved layouts waits for the end of standby', async ({
  page,
  browser,
  baseURL,
}) => {
  const name = 'Look ' + randomBytes(4).toString('hex')
  await pair(page, name + ' one')
  await paint(page, 'Ember')
  // An earlier version left this phone in standby, with the standard look.
  const saved = [{ name: 'halo-settings', value: '{"profile":"Standby"}' }]
  const context = await browser.newContext({
    viewport: page.viewportSize()!,
    storageState: { cookies: [], origins: [{ origin: baseURL!, localStorage: saved }] },
  })
  try {
    const second = await context.newPage()
    await second.goto('/')
    await second.getByLabel('Device name').fill(name + ' two')
    await second.getByLabel('One-time code').fill('12345678')
    await by(second, 'Pair display').click()
    await expect(second.locator('.standby .dot:not(.off)')).toBeVisible({ timeout: 12000 })
    await second.waitForTimeout(1000)
    await expect(offer(second)).toHaveCount(0)
    await by(second, 'Exit standby').click()
    await expect(choice(second)).toHaveCount(1)
  } finally {
    await context.close()
  }
})

test.describe(() => {
  // WebKit hides requests from page.route once a service worker controls the page.
  test.use({ serviceWorkers: 'block' })

  test('a lost answer does not cost the layout that the PC keeps', async ({ page }) => {
    let lose = false
    await page.route('**/api/v1/layouts', (route) => {
      if (!lose) return route.continue()
      lose = false
      return route.abort()
    })
    await pair(page, 'Look ' + randomBytes(4).toString('hex'))
    await paint(page, 'Ember')
    await page.evaluate(() => localStorage.clear())
    lose = true
    await page.reload()
    await expect(by(page, 'Mute')).toBeEnabled({ timeout: 12000 })
    await expect.poll(() => lose).toBe(false)
    await expect(halo(page)).toHaveAttribute('data-theme', 'Orbit')
    // The phone does not know yet what the PC keeps, so it must ask before it sends its own.
    await by(page, 'Settings').click()
    await page.getByLabel('24-hour clock').click()
    await expect(halo(page)).toHaveAttribute('data-theme', 'Ember')
  })

  test('a damaged or hostile layout changes nothing that this app does not know', async ({
    page,
  }) => {
    const steps = [{ key: 'shutdown', value: 'now' }]
    const look = {
      theme: 'Nope',
      night: 7,
      accent: 'url(https://example.com/a.png)',
      profile: 'Standby',
      layouts: { OverviewPortrait: [{ id: 'nothing', wide: 'yes' }] },
      alert: 5000,
      refresh: 100000,
      from: '99:99',
      macros: [{ name: 'Trap', profile: 'Overview', steps }],
      tasks: [{ id: 1, text: 'Not yours', due: '', done: false }],
      hosts: [{ name: 'Trap', url: 'https://example.com' }],
      hour24: true,
      showWeather: false,
    }
    // The last one was never changed, only its phone has another clock and an older version.
    const list = [null, 5, look, { hour24: true, awake: false }].map((entry) => ({
      own: false,
      name: 'Odd',
      saved: 0,
      look: entry,
    }))
    await page.route('**/api/v1/layouts', (route) => route.fulfill({ json: list }))
    await pair(page, 'Look damaged')
    // Only one of them has anything to offer.
    await expect(choice(page)).toHaveCount(1)
    const before = await page.evaluate(() => localStorage.getItem('halo-settings'))
    await choice(page).click()
    await by(page, 'Show the dock').click()
    await expect(page.locator('.tile')).toHaveCount(4)
    const after = await page.evaluate(() => localStorage.getItem('halo-settings'))
    const taken = { hour24: true, showWeather: false }
    expect(JSON.parse(after!)).toEqual({ ...JSON.parse(before!), ...taken })
    await page.reload()
    await expect(page.locator('.tile')).toHaveCount(4)
  })
})
