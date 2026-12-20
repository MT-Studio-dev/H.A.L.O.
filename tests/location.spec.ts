import { test, expect } from '@playwright/test'

test('cancelling a pending position blocks late data, and location resumes only when visible', async ({
  page,
}) => {
  await page.addInitScript(() => {
    let calls = 0
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (success: PositionCallback) => {
          document.documentElement.setAttribute('data-requests', String(++calls))
          window.addEventListener(
            'location-fix',
            () =>
              success({ coords: { latitude: 13.032, longitude: 77.644 } } as GeolocationPosition),
            { once: true },
          )
        },
      },
    })
  })
  const by = (name: string) => page.getByRole('button', { name, exact: true })
  const fix = () => page.evaluate(() => window.dispatchEvent(new Event('location-fix')))
  const count = (n: number) =>
    expect(page.locator('html')).toHaveAttribute('data-requests', String(n), { timeout: 12000 })
  const visibility = (hidden: boolean) =>
    page.evaluate((hidden) => {
      Object.defineProperty(document, 'hidden', { value: hidden, configurable: true })
      document.dispatchEvent(new Event('visibilitychange'))
    }, hidden)
  await page.goto('/')
  await page.getByLabel('One-time code').fill('12345678')
  await by('Pair display').click()
  await by('Weather forecast').click()
  await by('Use current location').click()
  await count(1)
  await by('Cancel').click()
  await fix()
  await expect(by('Use current location')).toBeEnabled()
  await expect(by('Change weather location')).toContainText('Bengaluru')
  await by('Use current location').click()
  await count(2)
  await fix()
  await expect(by('Change weather location')).toContainText('Near me')
  await visibility(true)
  await expect(by('Change weather location')).toContainText('Bengaluru')
  await count(2)
  await visibility(false)
  await count(3)
  await fix()
  await expect(by('Change weather location')).toContainText('Near me')
})
