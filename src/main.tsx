import { useEffect, useRef, useState, type CSSProperties, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ChevronDown,
  Activity,
  House,
  SlidersHorizontal,
  PanelsTopLeft,
  Settings as Gear,
  ArrowRight,
  TriangleAlert,
  RotateCw,
} from 'lucide-react'
import {
  defaultLayout,
  message,
  otherLinks,
  request,
  timeOf,
  useLive,
  useSettings,
  type Profile,
  type Sound,
  type Metric,
} from './model'
import {
  Clock,
  Dialog,
  Dock,
  DockContext,
  Logo,
  Profiles,
  pIcons,
  tabs,
  type Page,
  type Panel,
} from './ui'
import { Apps, Control, Macros, MonitorPage, Sharing } from './controls'
import { useForecast, WeatherLine, WeatherPanel } from './weather'
import { Looks, useSavedLook } from './look'
import { Devices, LayoutEditor, Network, Options, Workspace } from './options'
import './style.css'

function Pair({ refresh, offline }: { refresh: () => void; offline: boolean }) {
  const [name, setName] = useState(
    /iphone/i.test(navigator.userAgent)
      ? 'iPhone'
      : /android/i.test(navigator.userAgent)
        ? 'Android'
        : 'Desk display',
  )
  const [code, setCode] = useState(''),
    [error, setError] = useState(''),
    [pending, wait] = useState(false)
  async function pair(e: FormEvent) {
    e.preventDefault()
    wait(true)
    setError('')
    try {
      await request('/pair', { code, name })
      refresh()
    } catch (e) {
      setError(message(e))
    } finally {
      wait(false)
    }
  }
  return (
    <main className="welcome">
      <div className="sky" aria-hidden="true">
        <i />
        <i />
        <i />
        <i />
        <i />
      </div>
      <section>
        <Logo />
        <h1>{offline ? 'PC offline' : 'Pair your display'}</h1>
        <p>
          {offline
            ? location.hostname.endsWith('.ts.net')
              ? 'Check Tailscale on both devices and confirm Serve is running on the PC.'
              : location.hostname.endsWith('.local')
                ? 'Check that the PC is awake, H.A.L.O. is running and both are on the same network. This page reconnects by itself.'
                : 'Check that the PC is awake and H.A.L.O. is running. This page reconnects by itself. If the PC has a new address, open the link it shows.'
            : 'Choose New pairing code in the Windows agent. Enter the eight digits here.'}
        </p>
        {offline ? (
          <div className="stack">
            <small>Trying {location.origin}</small>
            <button className="primary" onClick={refresh}>
              <RotateCw />
              Reconnect
            </button>
            {otherLinks().length > 0 ? (
              <small>If you also set up this phone for another link, try it:</small>
            ) : (
              location.hostname.endsWith('.local') && (
                <small>
                  If it stays offline although the PC is awake, clear Stable phone link on the PC,
                  press Connect and set up this phone again.
                </small>
              )
            )}
            {otherLinks().map((link) => (
              <a className="link" href={link} key={link}>
                {link.replace('https://', '')}
              </a>
            ))}
          </div>
        ) : (
          <form onSubmit={pair} className="stack">
            <label>
              Device name
              <input value={name} maxLength={40} onChange={(e) => setName(e.target.value)} />
            </label>
            <label>
              One-time code
              <input
                className="pin"
                aria-label="One-time code"
                autoComplete="one-time-code"
                inputMode="numeric"
                placeholder="0000 0000"
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 8))}
              />
            </label>
            {error && <small role="alert">{error}</small>}
            <button
              type="submit"
              className="primary"
              disabled={pending || code.length !== 8 || !name.trim()}
            >
              {pending ? 'Pairing…' : 'Pair display'}
              <ArrowRight />
            </button>
          </form>
        )}
        <small className="byline">MT STUDIO &nbsp; / &nbsp; LOCAL CONNECTION</small>
      </section>
    </main>
  )
}

function App() {
  const { s, update, warning } = useSettings()
  const { status, info, data, history, fresh, away, refresh, updateAudio } = useLive(s.refresh)
  const [now, tick] = useState(new Date()),
    [page, setPage] = useState<Page>('Dock'),
    [panel, open] = useState<Panel>(null)
  const [toast, notice] = useState(''),
    [wake, setWake] = useState('Requesting screen access…')
  const [land, rotate] = useState(matchMedia('(orientation:landscape)').matches)
  const [confirmation, confirm] = useState<{
    action: string
    fn: () => void
    detail?: string
    expires?: number
  } | null>(null)
  const countdown = confirmation?.expires
    ? Math.max(0, Math.min(20, Math.ceil((confirmation.expires - now.getTime()) / 1000)))
    : undefined
  const [idle, setIdle] = useState(false),
    [busy, setBusy] = useState(false)
  const lastAccess = useRef<{ id: string; grants: string } | null>(null)
  useEffect(() => {
    if (!info) return
    const { id, grants } = info.device
    const changed = lastAccess.current?.id === id && lastAccess.current.grants !== grants.join('/')
    lastAccess.current = { id, grants: grants.join('/') }
    if (changed) {
      confirm(null)
      open((current) => (current === 'Devices' ? current : null))
      notice('Permissions updated on your PC')
    }
  }, [info])
  const [metric, setMetric] = useState<Metric>('cpu')
  const working = useRef(false),
    lastActivity = useRef(Date.now()),
    previous = useRef<Profile>('Overview')
  const live = status === 'live'
  const forecast = useForecast(info, s, live, now, update)
  const standing = (s.profile === 'Standby' || idle) && page === 'Dock'
  useSavedLook(s, update, live, standing, () => open((current) => current || 'Saved layouts'))
  const slot = timeOf(now),
    night =
      s.automatic && (s.from < s.to ? slot >= s.from && slot < s.to : slot >= s.from || slot < s.to)
  const theme = night ? s.night : s.theme
  const layoutKey = s.profile + (land ? 'Landscape' : 'Portrait')
  const layout = s.layouts[layoutKey] || defaultLayout(s.profile)
  const style = {
    ...(s.accent && !night ? { '--accent': s.accent } : {}),
    ...(s.wallpaper ? { '--photo': 'url(' + s.wallpaper + ')' } : {}),
  } as CSSProperties
  const showReport = live && page === 'Dock' && !standing
  const weatherReady = !!forecast.current
  useEffect(() => {
    if (!live) return
    // A phone that only shows the clock lets the PC go to sleep. Told again every minute,
    // because after one lost report the PC would stay awake all night.
    const report = () => void request('/standby', { standby: standing }).catch(() => {})
    report()
    const again = setInterval(report, 60000)
    return () => clearInterval(again)
  }, [live, standing])
  useEffect(() => {
    if (!showReport) return
    let pending = 0
    const report = () => {
      if (document.hidden) return
      const dock = document.querySelector('.dock')
      if (!dock) return
      const fits = [
        ...document.querySelectorAll(
          '.frame, .content, .dock, .clockPane, .tile, .quick button, nav',
        ),
      ].every((e) => e.scrollWidth <= e.clientWidth + 3 && e.scrollHeight <= e.clientHeight + 3)
      request('/display', {
        width: window.innerWidth,
        height: window.innerHeight,
        fits,
        weather: weatherReady && !forecast.stale && !!dock.querySelector('.wxLine'),
      }).catch(() => {})
    }
    function settle() {
      clearTimeout(pending)
      pending = window.setTimeout(report, 600)
    }
    settle()
    window.addEventListener('resize', settle)
    const heartbeat = window.setInterval(report, 45000)
    return () => {
      window.removeEventListener('resize', settle)
      clearTimeout(pending)
      clearInterval(heartbeat)
    }
  }, [showReport, weatherReady, forecast.stale, s.profile, s.showWeather, layoutKey, s.layouts])
  const motion = s.shift && page === 'Dock' && !standing ? Math.floor(now.getMinutes() % 5) - 2 : 0
  useEffect(() => {
    document
      .querySelector('meta[name=theme-color]')
      ?.setAttribute(
        'content',
        getComputedStyle(document.querySelector('.halo')!).getPropertyValue('--bg').trim(),
      )
  }, [theme])
  useEffect(() => {
    const orient = matchMedia('(orientation:landscape)')
    function move() {
      rotate(orient.matches)
    }
    function touch() {
      lastActivity.current = Date.now()
    }
    orient.addEventListener('change', move)
    window.addEventListener('pointerdown', touch)
    window.addEventListener('keydown', touch)
    const timer = setInterval(() => tick(new Date()), 1000)
    return () => {
      clearInterval(timer)
      orient.removeEventListener('change', move)
      window.removeEventListener('pointerdown', touch)
      window.removeEventListener('keydown', touch)
    }
  }, [])
  useEffect(() => {
    if (!toast) return
    const timeout = setTimeout(() => notice(''), 3800)
    return () => clearTimeout(timeout)
  }, [toast])
  useEffect(() => {
    if (!live) confirm(null)
    if (status === 'pair') {
      open(null)
      setPage('Dock')
    }
  }, [status])
  useEffect(() => {
    if (
      s.idle &&
      page === 'Dock' &&
      !panel &&
      !confirmation &&
      Date.now() - lastActivity.current > 60000 * s.idle
    )
      setIdle(true)
    // Tick these off only where somebody can see them: not on a page in the background, before
    // the dock is open, behind a question or together with another message.
    if (away() || !info || confirmation || toast) return
    if (s.end && s.end <= Date.now()) {
      update({ end: 0, left: s.focus * 60 })
      notice('Focus session complete')
      return
    }
    const due = s.tasks.filter(
      (t) => !t.notified && !t.done && t.due && new Date(t.due).getTime() <= Date.now(),
    )
    if (due.length) {
      notice('Reminder · ' + due.map((t) => t.text).join(', '))
      update({ tasks: s.tasks.map((t) => (due.includes(t) ? { ...t, notified: true } : t)) })
    }
  }, [now])
  useEffect(() => {
    if (!s.awake) return
    if (!navigator.wakeLock) {
      setWake('Wake lock is unavailable in this browser.')
      return
    }
    let lock: WakeLockSentinel | undefined,
      stopped = false
    async function acquire() {
      if (document.hidden || (lock && !lock.released)) return
      try {
        const next = await navigator.wakeLock.request('screen')
        if (stopped) {
          next.release()
          return
        }
        lock = next
        setWake('Active while the display is visible')
        next.addEventListener('release', () => {
          if (!stopped) setWake('Released by the system. Toggle to retry.')
        })
      } catch {
        setWake('System declined wake lock. Check battery settings.')
      }
    }
    acquire()
    document.addEventListener('visibilitychange', acquire)
    return () => {
      stopped = true
      lock?.release()
      document.removeEventListener('visibilitychange', acquire)
    }
  }, [s.awake])
  function go(p: Page) {
    setPage(p)
    open(null)
    setIdle(false)
    document.querySelector('.content')?.scrollTo(0, 0)
  }
  function select(p: Profile) {
    if (s.profile !== 'Standby') previous.current = s.profile
    update({ profile: p })
    go('Dock')
  }
  function can(grant: string) {
    return live && !busy && !!info?.device.grants.includes(grant)
  }
  async function run(key: string, value: unknown = null, confirm = '') {
    if (!live || Date.now() - fresh.current > 6000 || working.current) {
      notice('Wait for the PC to reconnect or finish its current action.')
      return false
    }
    working.current = true
    setBusy(true)
    try {
      const r = await request<{ audio: Sound }>('/actions/' + key, { value, confirm })
      updateAudio(r.audio)
      if (!['mute', 'volume', 'mic', 'play', 'next', 'prev', 'output'].includes(key))
        notice(key === 'launch' ? 'Opened ' + value : 'Command sent')
      return true
    } catch (e) {
      notice(message(e))
      return false
    } finally {
      working.current = false
      setBusy(false)
    }
  }
  const shell = (node: React.ReactNode) => (
    <div className="halo" data-theme={theme} style={style}>
      {node}
    </div>
  )
  if (!info)
    return shell(
      status === 'connecting' ? (
        <div className="loading">
          <Logo />
          <p>Connecting to PC…</p>
        </div>
      ) : (
        <Pair refresh={refresh} offline={status === 'offline'} />
      ),
    )
  const value = {
    forecast,
    s,
    update,
    data,
    info,
    now,
    history,
    live,
    reconnect: refresh,
    notice,
    go,
    open,
    can,
    run,
    ask: (action: string, fn: () => void, detail?: string, expires?: number) =>
      confirm({ action, fn, detail, expires }),
    layout,
    layoutKey,
    select,
    land,
    inspect: (key: Metric) => {
      setMetric(key)
      go('Monitor')
    },
  }
  const Icon = pIcons[s.profile]
  const over = live && Math.max(data?.cpuTemp || 0, data?.gpuTemp || 0) >= s.alert
  const popup =
    panel === 'Weather' ? (
      <WeatherPanel />
    ) : panel === 'Profiles' ? (
      <Profiles />
    ) : panel === 'Apps' ? (
      <Apps />
    ) : panel === 'Macros' ? (
      <Macros />
    ) : panel === 'Layout' ? (
      <LayoutEditor />
    ) : panel === 'Saved layouts' ? (
      <Looks />
    ) : panel === 'Network' ? (
      <Network />
    ) : panel === 'Devices' ? (
      <Devices />
    ) : panel === 'Sharing' ? (
      <Sharing />
    ) : null
  const statusText = live
    ? data?.host || 'Connected'
    : status === 'connecting'
      ? 'Connecting'
      : 'Offline'
  const temp = Math.max(data?.cpuTemp || 0, data?.gpuTemp || 0)
  const alert = over ? (
    <button
      className="alert"
      role="alert"
      onClick={() => {
        if (standing && s.profile === 'Standby') select(previous.current)
        go('Monitor')
      }}
    >
      <TriangleAlert />
      {temp} °C · Check temperatures
    </button>
  ) : null
  return shell(
    <DockContext.Provider value={value}>
      {standing ? (
        <button
          className="standby"
          aria-label="Exit standby"
          onClick={() => {
            setIdle(false)
            if (s.profile === 'Standby') select(previous.current)
          }}
        >
          <Clock standby />
          <WeatherLine standby />
          <span className="row">
            <i className={live ? 'dot' : 'dot off'} />
            {statusText}
          </span>
          <small>Tap to return</small>
        </button>
      ) : (
        <div
          className={'frame ' + (page === 'Dock' ? 'home' : '')}
          style={{ transform: 'translateY(' + motion + 'px)' }}
        >
          <header>
            <Logo />
            <button className="host" onClick={() => open('Devices')}>
              <i className={live ? 'dot' : 'dot off'} />
              <span>{statusText}</span>
              {live && data && (
                <small>
                  {Math.floor(data.uptime / 3600)}h {Math.floor(data.uptime / 60) % 60}m
                </small>
              )}
            </button>
            <button
              className="profile"
              aria-label="Switch profile"
              onClick={() => open('Profiles')}
            >
              <Icon />
              {s.profile}
              <ChevronDown />
            </button>
          </header>
          <main className="content" key={page}>
            {page === 'Dock' ? (
              <Dock />
            ) : (
              <>
                <h1>{page}</h1>
                {page === 'Monitor' ? (
                  <MonitorPage metric={metric} />
                ) : page === 'Control' ? (
                  <Control />
                ) : page === 'Workspace' ? (
                  <Workspace />
                ) : (
                  <Options wake={wake} />
                )}
              </>
            )}
          </main>
          <nav aria-label="Main">
            {tabs.map((tab, i) => {
              const I = [House, Activity, SlidersHorizontal, PanelsTopLeft, Gear][i]
              return (
                <button
                  key={tab}
                  aria-label={tab === 'Workspace' ? 'Tools · Workspace' : tab}
                  aria-current={page === tab ? 'page' : undefined}
                  onClick={() => go(tab)}
                >
                  <I />
                  {tab === 'Workspace' ? 'Tools' : tab}
                </button>
              )
            })}
          </nav>
        </div>
      )}
      {alert}
      {panel && popup && (
        <Dialog
          key={panel}
          title={panel === 'Network' ? 'Wi-Fi QR' : panel}
          close={() => open(null)}
        >
          {popup}
          {toast && <p role="status">{toast}</p>}
        </Dialog>
      )}
      {confirmation && (
        <Dialog title={confirmation.action + '?'} close={() => confirm(null)}>
          <div className="stack">
            <p>{confirmation.detail || 'This will act on ' + (data?.host || 'your PC') + '.'}</p>
            {countdown !== undefined && (
              <>
                <progress aria-label="Confirmation time remaining" max={20} value={countdown} />
                <small>
                  {countdown
                    ? 'Confirm within ' + countdown + ' seconds'
                    : 'Confirmation expired. Cancel and select the action again.'}
                </small>
              </>
            )}
            <div className="grid2">
              <button onClick={() => confirm(null)}>Cancel</button>
              <button
                className="danger"
                disabled={!live || busy || countdown === 0}
                onClick={() => {
                  confirm(null)
                  if (confirmation.expires && Date.now() >= confirmation.expires) {
                    notice('Confirmation expired. Choose the action again.')
                    return
                  }
                  confirmation.fn()
                }}
              >
                Confirm
              </button>
            </div>
          </div>
        </Dialog>
      )}
      {(toast || warning) && !panel && (
        <div className="toast" role="status">
          {toast || warning}
        </div>
      )}
      {!live && data && !standing && !toast && (
        <div className="toast offline">
          Last reading {new Date(data.time).toLocaleTimeString()} · Reconnecting
        </div>
      )}
    </DockContext.Provider>,
  )
}

createRoot(document.getElementById('root')!).render(<App />)
if (import.meta.env.PROD && 'serviceWorker' in navigator)
  navigator.serviceWorker.register('/sw.js').catch(() => {})
