// Takes every picture of the README and the guides from the demo PC, which has invented readings.
// Build the page first, then run: node tools/pictures.mjs [names]
// The moving picture needs ffmpeg. HALO_PYTHON chooses the Python that has the requirements.
import { spawn, spawnSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { chromium } from '@playwright/test'

const PORT = 18765
const URL = `http://127.0.0.1:${PORT}/`
const OUT = 'docs/images'
const wide = { width: 844, height: 390 }
const tall = { width: 390, height: 844 }
const wanted = process.argv.slice(2)
const want = (name) => !wanted.length || wanted.includes(name)
mkdirSync(OUT, { recursive: true })

const python = process.env.HALO_PYTHON || 'python'
const demo = spawn(python, ['-m', 'tests.demo_host'], { stdio: 'ignore' })
const browser = await chromium.launch({ channel: 'chrome' })

/** The dock of an invented PC, on the day of the sample forecast. Every call is a new phone.
    A busy PC moves, a calm one stands still, so that no picture shows half a movement. */
async function phone(viewport, { theme = 'Orbit', busy = false } = {}) {
  const context = await browser.newContext({
    viewport,
    hasTouch: true,
    deviceScaleFactor: 2,
    timezoneId: 'Asia/Kolkata',
    locale: 'en-US',
    reducedMotion: busy ? 'no-preference' : 'reduce',
  })
  await context.addInitScript(() => {
    const shift = new Date('2026-12-13T12:30:05+05:30').getTime() - Date.now()
    const Real = Date
    globalThis.Date = class extends Real {
      constructor(...a) {
        super(...(a.length ? a : [Real.now() + shift]))
      }
      static now() {
        return Real.now() + shift
      }
    }
  })
  const page = await context.newPage()
  page.setDefaultTimeout(15000)
  // One curve for the history and for what follows, so that the line goes on without a jump.
  const wave = (n, a, p, q = 0) => a * Math.sin(n / p + q)
  const curve = (n) =>
    busy
      ? {
          cpu: 44 + wave(n, 24, 3.1) + wave(n, 9, 1.2),
          gpu: 38 + wave(n, 22, 3.7, 1),
          ram: 58 + wave(n, 2, 9),
          disk: 61,
          down: 26 + wave(n, 18, 2.3),
        }
      : {
          cpu: 34 + wave(n, 12, 11) + wave(n, 6, 2.7),
          gpu: 23 + wave(n, 12, 16),
          ram: 58 + wave(n, 3, 25),
          disk: 61,
          down: 12.4 + wave(n, 8, 7),
        }
  let n = 0
  const threads = [38, 12, 51, 25, 9, 44, 16, 33, 68, 21, 5, 47, 42, 14, 29, 8]
  await page.routeWebSocket('**/api/v1/live', (ws) => {
    ws.connectToServer().onMessage((m) => {
      let d = JSON.parse(m)
      if (busy) n++
      if (d.history)
        d.history = Array.from({ length: 170 }, (_, i) => ({
          time: d.time - (169 - i) * 2000,
          ...curve(n + i - 169),
        }))
      // Nothing of the real PC may stay in a reading: not its programs, drives or battery.
      const { time, history, links, audio, media, grants } = d
      d = { time, history, links, audio, media, grants }
      Object.assign(d, curve(n), {
        host: 'Studio PC',
        gpuName: 'GeForce RTX 4070',
        processes: [
          { name: 'Blender', cpu: 14, ram: 5230 },
          { name: 'Figma', cpu: 6, ram: 1480 },
          { name: 'Spotify', cpu: 2, ram: 610 },
        ],
        drives: [{ name: 'C:', total: 953, used: 581, load: 61 }],
        read: 18.2,
        write: 4.6,
        vram: 3120,
        vramTotal: 12282,
        gpuClock: 1920,
        fans: [{ name: 'CPU fan', rpm: 1180 }],
        fanRpm: 1180,
        up: 1.8,
        cpuTemp: busy ? Math.round(57 + 5 * Math.sin(n / 2)) : 58,
        gpuTemp: 46,
        cpuClock: busy ? 3700 + ((n * 370) % 900) : 3400,
        gpuPower: 31,
        ramTotal: 31.8,
        ramFree: 13.4,
        uptime: 124620,
        fps: null,
        cores: threads.map((c, i) => (busy ? c + 28 * Math.abs(Math.sin(n + i)) : c)),
      })
      if (d.media) Object.assign(d.media, { title: 'Night Drive', artist: 'The Afterglow' })
      if (d.links?.pcs)
        d.links.pcs = {
          'Living room': { state: 'Live', cpu: 12, gpu: 8, ram: 41, cpuTemp: 44, uptime: 260000 },
          'Render box': { state: 'Live', cpu: 88, gpu: 97, ram: 72, gpuTemp: 71, uptime: 445000 },
        }
      ws.send(JSON.stringify(d))
    })
  })
  for (let i = 0; ; i++) {
    try {
      await page.goto(URL)
      break
    } catch (error) {
      if (i > 40) throw error
      await new Promise((r) => setTimeout(r, 300))
    }
  }
  await page.getByLabel('One-time code').fill('12345678')
  await page.getByRole('button', { name: 'Pair display' }).click()
  await page.locator('.host .dot').waitFor()
  await page.evaluate(
    (change) => {
      const saved = JSON.parse(localStorage.getItem('halo-settings') || '{}')
      localStorage.setItem('halo-settings', JSON.stringify({ ...saved, ...change, kept: true }))
      window.dispatchEvent(new StorageEvent('storage', { key: 'halo-settings' }))
    },
    { theme },
  )
  await page.evaluate(() => document.fonts.ready)
  await page.waitForTimeout(2600)
  const tab = (name) =>
    page.getByRole('navigation').getByRole('button', { name, exact: true }).click()
  const show = async (name) => {
    await tab(name)
    await page.waitForTimeout(2600)
  }
  const profile = async (text) => {
    await page.getByRole('button', { name: 'Switch profile' }).click()
    await page.locator('.option').filter({ hasText: text }).click()
    await page.waitForTimeout(1600)
  }
  return { page, show, profile, shot: () => page.screenshot() }
}

const save = (name, picture) => writeFileSync(join(OUT, name + '.png'), picture)
const data = (picture) => 'data:image/png;base64,' + picture.toString('base64')

/** Puts pictures of the page into plain phones, on a quiet background with the rings of the logo. */
async function stage(name, { width, height, scale = 1 }, body) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: scale })
  await page.setContent(`<style>
    * { box-sizing: border-box; margin: 0 }
    body { width: ${width}px; height: ${height}px; background: transparent }
    .stage { position: relative; width: 100%; height: 100%; overflow: hidden; border-radius: 28px;
      background: radial-gradient(120% 130% at 72% 8%, #123a42 0, #0a1c23 46%, #050e12 100%) }
    .rings { position: absolute; border-radius: 50%; border: 1.5px solid #5af0ce22 }
    .phone { position: absolute; padding: var(--rim); border-radius: calc(var(--round) + var(--rim));
      background: linear-gradient(145deg, #39464b, #10181b 30%, #0a1012 70%, #2b373c);
      box-shadow: 0 2px 0 #ffffff24 inset, 0 0 0 1.5px #000, 0 46px 80px -18px #000c, 0 18px 30px #0008 }
    .phone img { display: block; width: 100%; border-radius: var(--round) }
    .stand { position: absolute; background: linear-gradient(#0d1518, #2c3b41 34%, #18242a); border-radius: 0 0 22px 22px;
      box-shadow: 0 1px 0 #ffffff1f inset, 0 30px 44px -8px #000c }
    .stand::after { content: ''; position: absolute; left: -46px; right: -46px; bottom: -13px; height: 16px;
      border-radius: 9px; background: linear-gradient(#3a4a51, #1a262b) }
  </style><div class="stage">${body}</div>`)
  await page.evaluate(() => Promise.all([...document.images].map((i) => i.decode())))
  save(name, await page.screenshot({ omitBackground: true }))
  await page.close()
}

const jobs = {
  async tall() {
    const { show, shot, page } = await phone(tall)
    save('dock-portrait', await shot())
    for (const name of ['Monitor', 'Control']) {
      await show(name)
      save(name.toLowerCase() + '-portrait', await shot())
    }
    await show('Dock')
    await page.locator('.wxLine').click()
    await page.waitForTimeout(900)
    save('weather', await shot())
  },
  async wide() {
    const { show, shot, profile } = await phone(wide)
    save('dock', await shot())
    await show('Monitor')
    save('monitor', await shot())
    await show('Dock')
    await profile('All your PCs')
    save('pcs', await shot())
    // Only the moving clock has its second hand.
    const night = await phone(wide, { busy: true })
    await night.profile('Standby')
    save('standby', await night.shot())
  },
  async themes() {
    const shots = await Promise.all(
      ['Pulse', 'Daylight', 'Ember', 'AMOLED Black'].map(async (theme) =>
        (await phone(wide, { theme })).shot(),
      ),
    )
    const place = (shot, i) => `<div class="phone" style="--rim:7px;--round:20px;width:560px;
      left:${50 + (i % 2) * 600}px;top:${46 + (i >> 1) * 306}px"><img src="${data(shot)}"></div>`
    await stage('themes', { width: 1260, height: 666 }, shots.map(place).join(''))
  },
  async hero() {
    const [dock, monitor] = await Promise.all([
      phone(wide).then((p) => p.shot()),
      phone(tall).then(async (p) => {
        await p.show('Monitor')
        return p.shot()
      }),
    ])
    const ring = (r) =>
      `<i class="rings" style="width:${2 * r}px;height:${2 * r}px;left:${1310 - r}px;top:${90 - r}px"></i>`
    await stage(
      'hero',
      { width: 1600, height: 800 },
      [170, 300, 450, 620, 810].map(ring).join('') +
        `<div class="stand" style="left:454px;top:600px;width:270px;height:92px"></div>
        <div class="phone" style="--rim:13px;--round:40px;width:1010px;left:84px;top:140px">
          <img src="${data(dock)}"></div>
        <div class="phone" style="--rim:11px;--round:38px;width:322px;left:1190px;top:62px">
          <img src="${data(monitor)}"></div>`,
    )
  },
  async motion() {
    const { page } = await phone(wide, { busy: true })
    const cdp = await page.context().newCDPSession(page)
    const frames = []
    cdp.on('Page.screencastFrame', (f) => {
      frames.push([f.metadata.timestamp, f.data])
      cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }).catch(() => {})
    })
    await cdp.send('Page.startScreencast', { format: 'png', everyNthFrame: 2 })
    await page.waitForTimeout(3000)
    await page.getByRole('navigation').getByRole('button', { name: 'Monitor', exact: true }).click()
    await page.waitForTimeout(7600)
    await page.getByRole('navigation').getByRole('button', { name: 'Dock', exact: true }).click()
    await page.waitForTimeout(1700)
    await cdp.send('Page.stopScreencast')
    const folder = mkdtempSync(join(tmpdir(), 'halo-pictures-'))
    try {
      const list = frames.map(([time, picture], i) => {
        writeFileSync(join(folder, i + '.png'), Buffer.from(picture, 'base64'))
        const next = frames[i + 1]?.[0] ?? time + 0.05
        return `file '${i}.png'\nduration ${(next - time).toFixed(4)}`
      })
      writeFileSync(join(folder, 'list.txt'), list.join('\n') + '\n')
      const filter =
        'fps=15,scale=844:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];' +
        '[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle'
      const target = join(process.cwd(), OUT, 'halo.gif')
      const made = spawnSync(
        'ffmpeg',
        ['-y', '-loglevel', 'error', '-f', 'concat', '-i', 'list.txt', '-vf', filter, target],
        { cwd: folder, encoding: 'utf8' },
      )
      if (made.status) throw Error('ffmpeg: ' + (made.stderr || made.error))
      console.log('halo.gif', frames.length, 'frames,', readFileSync(target).length >> 10, 'KB')
    } finally {
      rmSync(folder, { recursive: true, force: true })
    }
  },
  windows() {
    const made = spawnSync(python, ['tools/window.py', OUT + '/windows.png'], { encoding: 'utf8' })
    if (made.status) throw Error('windows.png: ' + (made.stderr || made.error))
  },
}
try {
  for (const [name, job] of Object.entries(jobs)) if (want(name)) await job()
} finally {
  await browser.close()
  demo.kill()
}
