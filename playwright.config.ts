import { defineConfig, devices } from '@playwright/test'
export default defineConfig({
  testDir: './tests',
  timeout: 90000,
  workers: 2,
  reporter: 'list',
  use: { baseURL: 'http://127.0.0.1:18765', trace: 'off', screenshot: 'only-on-failure' },
  projects: [
    { name: 'iphone', use: { ...devices['iPhone 12'], browserName: 'webkit' } },
    { name: 'android', use: { ...devices['Pixel 7'], browserName: 'chromium', channel: 'chrome' } },
  ],
  webServer: {
    command: '"' + (process.env.HALO_PYTHON || 'python') + '" -m tests.demo_host',
    url: 'http://127.0.0.1:18765/',
    timeout: 55000,
    reuseExistingServer: false,
  },
})
