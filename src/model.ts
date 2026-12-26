import { useEffect, useRef, useState } from 'react'

export const themes = {
  Orbit: ['#08151c', '#5af0ce', 'Teal on midnight'],
  Pulse: ['#120e20', '#c79aff', 'Violet performance'],
  Daylight: ['#edf3fb', '#115fbe', 'Cool porcelain'],
  Ember: ['#110b08', '#ffa75d', 'Warm amber'],
  'AMOLED Black': ['#000000', '#f3f5f9', 'Pure black'],
} as const
export type Theme = keyof typeof themes
export const profiles = ['Overview', 'Gaming', 'PCs', 'Developer', 'Focus', 'Standby'] as const
export type Profile = (typeof profiles)[number]
export const measures = [
  'cpu',
  'ram',
  'gpu',
  'disk',
  'gpuTemp',
  'cpuTemp',
  'fps',
  'down',
  'up',
  'battery',
  'vramLoad',
  'gpuPower',
  'fanRpm',
  'cpuClock',
  'gpuClock',
] as const
export type Metric = (typeof measures)[number]
/** The hotter part. One that has reached its limit comes before one that has not. */
export function hottest(d: Partial<Data> | null, hot: Partial<Record<Metric, number>>) {
  const rank = (id: Metric) => (d?.[id] ?? -1) + (hot[id] ? 1000 : 0)
  return rank('cpuTemp') >= rank('gpuTemp') ? 'cpuTemp' : 'gpuTemp'
}
export const labels: Record<Metric, string> = {
  cpu: 'CPU',
  gpu: 'GPU',
  ram: 'Memory',
  disk: 'Storage',
  cpuTemp: 'CPU temp',
  gpuTemp: 'GPU temp',
  fps: 'FPS',
  down: 'Download',
  up: 'Upload',
  battery: 'PC battery',
  vramLoad: 'VRAM',
  gpuPower: 'GPU power',
  fanRpm: 'Fan',
  cpuClock: 'CPU clock',
  gpuClock: 'GPU clock',
}
export const units: Record<Metric, string> = {
  cpu: '%',
  ram: '%',
  disk: '%',
  gpu: '%',
  battery: '%',
  vramLoad: '%',
  cpuTemp: '°C',
  gpuTemp: '°C',
  down: 'Mbps',
  up: 'Mbps',
  fps: 'fps',
  gpuPower: 'W',
  fanRpm: 'rpm',
  cpuClock: 'MHz',
  gpuClock: 'MHz',
}
export const sensorHelp: Partial<Record<Metric, string>> = {
  cpuTemp:
    'Windows does not report it. Start the free LibreHardwareMonitor on the PC and choose Options → Remote Web Server → Run in its window.',
  fanRpm:
    'No fan reports RPM. Check your hardware monitor on the PC. A fan percentage cannot be converted to RPM.',
  fps: 'Windows does not report it. Open Sensors on the PC to choose where the frame rate comes from, then start a game.',
  gpuPower: 'This GPU or driver is not reporting power draw.',
  battery: 'The PC has no battery reading available.',
  gpuTemp: 'GPU temperature requires driver or hardware monitor support.',
  vramLoad: 'Dedicated video memory usage requires a supported GPU driver.',
}
export const sensorGroups = [measures.slice(0, 9), measures.slice(9)]
export type Layout = { id: Metric; wide: boolean }[]
/** Most PCs cannot tell the frame rate, and a tile that stays empty helps nobody. */
export const defaultLayout = (p: Profile, fps?: boolean): Layout =>
  (p === 'Gaming'
    ? ['gpu', 'gpuTemp', 'cpu', fps ? 'fps' : 'ram']
    : ['cpu', 'ram', 'gpu', 'disk']
  ).map((id) => ({ id: id as Metric, wide: false }))
export type Macro = {
  name: string
  steps: { key: string; value: string | boolean | number | null }[]
  profile: Profile
}
export type Task = { id: number; text: string; due: string; done: boolean; notified?: boolean }
export type Place = { name: string; region: string; lat: number; lon: number }
export type Settings = {
  weatherLocationFor: string
  showWeather: boolean
  place: Place | null
  fahrenheit: boolean
  theme: Theme
  night: Theme
  automatic: boolean
  from: string
  to: string
  accent: string
  wallpaper: string
  profile: Profile
  layouts: Record<string, Layout>
  hour24: boolean
  awake: boolean
  idle: number
  shift: boolean
  motion: boolean
  refresh: number
  alert: number
  macros: Macro[]
  hosts: { name: string; url: string }[]
  tasks: Task[]
  focus: number
  end: number
  left: number
  shortcuts: string[] | null
  kept: boolean
}
export const defaults: Settings = {
  weatherLocationFor: '',
  showWeather: true,
  place: null,
  fahrenheit: false,
  theme: 'Orbit',
  night: 'Ember',
  automatic: false,
  from: '21:00',
  to: '07:00',
  accent: '',
  wallpaper: '',
  profile: 'Overview',
  layouts: {},
  // The way most people in the region of this phone read a clock.
  hour24: !new Intl.DateTimeFormat([], { hour: 'numeric' }).resolvedOptions().hour12,
  // A dock whose screen goes dark after half a minute is no dock. The screen of a PC may.
  awake: matchMedia('(pointer: coarse)').matches,
  idle: 0,
  shift: true,
  motion: true,
  refresh: 2,
  alert: 85,
  macros: [],
  hosts: [],
  tasks: [],
  focus: 25,
  end: 0,
  left: 1500,
  shortcuts: null,
  // Whether the PC knows this phone's look. A new or emptied storage says no.
  kept: false,
}
export type Info = {
  version?: string
  fps?: boolean
  weatherPlace?: Place | null
  device: { id: string; name: string; grants: string[]; expires?: number }
  links?: string[]
  apps: string[]
  outputs: Record<string, string>
  home: string[]
  obs: boolean
  wake: string[]
  mqtt: string[]
}
export type Point = Partial<Record<Metric, number | null>> & { time: number }
export type Sound = { volume?: number; muted?: boolean; mic?: boolean | null; output?: string }
export type CalendarEvent = {
  title: string
  allDay: boolean
  start: string
  end: string
}
export type OtherPC = Partial<Record<Metric, number>> & { state: string; uptime?: number }
export type Links = {
  pcs?: Record<string, OtherPC>
  agenda?: { events: CalendarEvent[]; more: boolean; until: string; skipped?: number } | null
  services: Record<string, { ms: number; code: number; status?: string } | null>
  serviceHistory?: Record<string, ('up' | 'warn' | 'down')[]>
  home: Record<string, string | null>
  sensors: Record<string, { value: string | null; age: number | null; state: string; unit: string }>
  mqttStatus?: string
  homeError?: boolean
  github?: { name: string; issues: number; stars: number; events: string[] } | null
  obs?: { recording: boolean; streaming: boolean } | null
  weather?: {
    now: number
    days: { time: string[]; temperature_2m_max: number[]; temperature_2m_min: number[] }
  } | null
}
export type Data = Point & {
  grants?: string[]
  host: string
  uptime: number
  cores: number[]
  plugged?: boolean | null
  batteryMinutes?: number | null
  gpuName?: string
  ramTotal: number
  ramFree: number
  vram?: number
  vramTotal?: number
  gpuFan?: number
  cpuTempSource?: string
  fpsSource?: string
  fpsApp?: string
  fanSource?: string
  ping?: number
  read: number
  write: number
  drives: { name: string; total: number; used: number; load: number }[]
  processes: { name: string; cpu: number; ram: number }[]
  fans?: { name: string; rpm: number }[]
  audio: Sound
  media?: {
    title: string
    artist: string
    art?: string
    playing: boolean
    duration: number
    position: number
  } | null
  history?: Point[]
  links?: Links
}
export const API = '/api/v1'
export class HttpError extends Error {
  constructor(
    msg: string,
    public status: number,
  ) {
    super(msg)
  }
}
export async function request<T = unknown>(
  path: string,
  body?: unknown,
  file?: File,
  cancel?: AbortSignal,
): Promise<T> {
  const ctl = new AbortController(),
    t = window.setTimeout(() => ctl.abort(), file ? 90000 : 10000)
  cancel?.addEventListener('abort', () => ctl.abort())
  try {
    const r = await fetch(API + path, {
      method: body === undefined && !file ? 'GET' : 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: file
        ? { 'X-Halo': 'dock', 'X-Name': encodeURIComponent(file.name) }
        : { 'X-Halo': 'dock', 'Content-Type': 'application/json' },
      body: file || JSON.stringify(body),
      signal: ctl.signal,
    })
    if (!r.ok) {
      const detail = (await r.json().catch(() => ({}))).detail
      throw new HttpError(
        typeof detail === 'string' ? detail : 'Request failed (' + r.status + ')',
        r.status,
      )
    }
    return path === '/capture' ? ((await r.blob()) as T) : await r.json()
  } catch (e) {
    if (e instanceof HttpError) throw e
    throw new Error('PC did not respond. Check the agent and Wi-Fi.')
  } finally {
    clearTimeout(t)
  }
}
// This PC's links, kept for the offline screen. Only the paired PC can fill the list.
export function otherLinks(): string[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem('halo-links') || '[]')
    return (Array.isArray(saved) ? saved : []).filter(
      (link) => /^https:\/\/[a-z0-9.-]+:\d+$/.test(link) && link !== location.origin,
    )
  } catch {
    return []
  }
}
export const message = (e: unknown) => (e instanceof Error ? e.message : 'Request failed')
function readSettings(stored: string | null): Settings {
  try {
    const s: Settings = { ...defaults, ...JSON.parse(stored || '{}') }
    // Another version may have had other profiles.
    return profiles.includes(s.profile) ? s : { ...s, profile: defaults.profile }
  } catch {
    return defaults
  }
}
export function useSettings() {
  // Only the page that made a change stores it. Two pages that also wrote back what they
  // received could undo newer changes and go on correcting each other forever.
  const [{ s, mine }, set] = useState(() => {
    try {
      return { s: readSettings(localStorage.getItem('halo-settings')), mine: true }
    } catch {
      return { s: defaults, mine: true }
    }
  })
  const [warning, warn] = useState('')
  useEffect(() => {
    if (!mine) return
    try {
      localStorage.setItem('halo-settings', JSON.stringify(s))
      warn('')
    } catch {
      warn('Storage full. Remove the wallpaper to save settings.')
    }
  }, [s])
  useEffect(() => {
    // On Android the browser tab and the Home Screen app share one storage.
    const follow = (e: StorageEvent) => {
      // The event can be older than the last change made here, so read what is stored now.
      const now = e.key === 'halo-settings' && localStorage.getItem('halo-settings')
      if (now) set({ s: readSettings(now), mine: false })
    }
    window.addEventListener('storage', follow)
    return () => window.removeEventListener('storage', follow)
  }, [])
  const update: Save = (v) =>
    set((old) => ({ s: { ...old.s, ...(typeof v === 'function' ? v(old.s) : v) }, mine: true }))
  return { s, update, warning }
}
export function useLive(interval: number) {
  const [info, setInfo] = useState<Info | null>(null),
    [data, setData] = useState<Data | null>(null)
  const [status, setStatus] = useState<'connecting' | 'pair' | 'offline' | 'live'>('connecting')
  const [history, setHistory] = useState<Point[]>([])
  const [version, restart] = useState(0)
  const delay = useRef(interval)
  delay.current = interval
  const fresh = useRef(0)
  const touched = useRef(false)
  const running = useRef('')
  // iOS can leave a Home Screen app marked as hidden after the phone was unlocked.
  // Focus or a tap shows that somebody is looking at it.
  const away = () => document.hidden && !document.hasFocus() && !touched.current
  useEffect(() => {
    let ws: WebSocket | undefined,
      disposed = false,
      timeout = 0,
      watchdog = 0,
      retries = 0,
      rendered = 0,
      opening = false,
      unpaired = false,
      pulse = Date.now(),
      started = 0,
      attempt: AbortController | undefined
    function retry() {
      if (disposed) return
      clearTimeout(timeout)
      clearInterval(watchdog)
      fresh.current = 0
      setStatus('offline')
      later(Math.min(5000, 1000 * 2 ** retries++))
    }
    function later(wait: number) {
      clearTimeout(timeout)
      timeout = window.setTimeout(() => {
        timeout = 0
        connect()
      }, wait)
    }
    async function connect() {
      if (disposed || away() || opening || ws) return
      clearTimeout(timeout)
      timeout = 0
      opening = true
      started = Date.now()
      attempt = new AbortController()
      try {
        const result = await request<Info>('/status', undefined, undefined, attempt.signal)
        unpaired = false
        if (disposed || away()) return
        // The PC was updated while the dock was open. An app on the Home Screen has no button
        // to load its new page.
        if (running.current && running.current !== result.version) return location.reload()
        running.current = result.version || ''
        setInfo(result)
        try {
          if (result.links?.length) localStorage.setItem('halo-links', JSON.stringify(result.links))
        } catch {
          // Storage is full. The dock works without the list.
        }
        const channel = new WebSocket(
          (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + API + '/live',
        )
        ws = channel
        rendered = 0
        let received = Date.now()
        watchdog = window.setInterval(() => {
          if (channel === ws && Date.now() - received > 6000) {
            ws = undefined
            channel.close()
            retry()
          }
        }, 500)
        channel.onmessage = (event) => {
          if (disposed || channel !== ws) return
          const d: Data = JSON.parse(event.data)
          if (d.grants && d.grants.join('/') !== result.device.grants.join('/')) {
            // Refresh the entire status (apps, outputs, services and weather) using
            // the same HttpOnly cookie. Drop any data from the old access level.
            ws = undefined
            channel.close()
            clearInterval(watchdog)
            fresh.current = 0
            setData(null)
            setInfo(null)
            setStatus('connecting')
            restart((previous) => previous + 1)
            return
          }
          if (d.fps != null && !result.fps) {
            // Somebody has just chosen a file with the frame rate on the PC.
            result.fps = true
            setInfo({ ...result })
          }
          received = Date.now()
          fresh.current = received
          retries = 0
          setStatus('live')
          setHistory(
            (old) =>
              d.history ||
              [
                ...old,
                { time: d.time, ...Object.fromEntries(measures.map((k) => [k, d[k]])) },
              ].slice(-180),
          )
          if (received - rendered >= delay.current * 1000 - 250) {
            rendered = received
            setData(d)
          }
        }
        channel.onclose = () => {
          if (channel === ws) {
            ws = undefined
            retry()
          }
        }
      } catch (e) {
        if (disposed) return
        unpaired = e instanceof HttpError && e.status === 401
        if (unpaired) {
          setInfo(null)
          setData(null)
          setHistory([])
          setStatus('pair')
        } else retry()
      } finally {
        opening = false
      }
    }
    const pause = () => {
      attempt?.abort()
      clearTimeout(timeout)
      timeout = 0
      clearInterval(watchdog)
      fresh.current = 0
      ws?.close()
      ws = undefined
      setStatus((old) => (old === 'pair' ? 'pair' : 'offline'))
    }
    // The phone woke up or changed networks, so start over with short waits.
    const wake = () => {
      retries = 0
      connect()
    }
    const online = () => {
      // A request from before the change can only time out.
      attempt?.abort()
      wake()
    }
    const visible = () => {
      touched.current = false
      if (document.hidden) pause()
      else wake()
    }
    const offline = () => {
      pause()
      later(2000)
    }
    const touch = () => {
      if (!document.hidden) return
      touched.current = true
      wake()
    }
    // A phone can also wake up without any of these events, so look every second.
    const heart = window.setInterval(() => {
      const now = Date.now()
      const slept = now - pulse > 5000
      pulse = now
      if (away() || unpaired) return
      // Leave a request alone that an event has sent since the phone woke up.
      if (slept && now - started > 5000) online()
      else if (!ws && !opening && !timeout) wake()
    }, 1000)
    window.addEventListener('online', online)
    window.addEventListener('offline', offline)
    window.addEventListener('pagehide', pause)
    window.addEventListener('pageshow', wake)
    window.addEventListener('pointerdown', touch)
    document.addEventListener('visibilitychange', visible)
    connect()
    return () => {
      disposed = true
      attempt?.abort()
      clearTimeout(timeout)
      clearInterval(watchdog)
      clearInterval(heart)
      fresh.current = 0
      ws?.close()
      window.removeEventListener('online', online)
      window.removeEventListener('offline', offline)
      window.removeEventListener('pagehide', pause)
      window.removeEventListener('pageshow', wake)
      window.removeEventListener('pointerdown', touch)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [version])
  return {
    info,
    data,
    history,
    status,
    fresh,
    refresh: () => {
      fresh.current = 0
      setStatus('connecting')
      restart((n) => n + 1)
    },
    updateAudio: (audio: Sound) => setData((old) => old && { ...old, audio }),
  }
}
export const fmt = (n?: number | null, digits = 0) =>
  n == null ? '—' : Number(n.toFixed(digits)).toString()
export const minutes = (v: number) =>
  Math.floor(v / 60) + ':' + String(Math.floor(v % 60)).padStart(2, '0')
export const timeOf = (dt: Date) =>
  String(dt.getHours()).padStart(2, '0') + ':' + String(dt.getMinutes()).padStart(2, '0')
/** When a reminder is due. The date only matters on another day. */
export const dueAt = (task: Task, now: Date, hour24: boolean) => {
  const due = new Date(task.due)
  const day: Intl.DateTimeFormatOptions =
    due.toDateString() === now.toDateString() ? {} : { day: 'numeric', month: 'short' }
  return due.toLocaleString([], { ...day, hour: 'numeric', minute: '2-digit', hour12: !hour24 })
}
/** Changes some settings. A function gets the latest ones. */
export type Save = (v: Partial<Settings> | ((s: Settings) => Partial<Settings>)) => void
