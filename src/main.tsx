import { useEffect, useRef, useState, type CSSProperties, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ChevronDown,
  Activity,
  BellRing,
  House,
  SlidersHorizontal,
  PanelsTopLeft,
  Settings as Gear,
  ArrowRight,
  TriangleAlert,
  RotateCw,
  X,
} from 'lucide-react'
import {
  defaultLayout,
  dueAt,
  fmt,
  hottest,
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
  nameOf,
  pIcons,
  tabs,
  type Page,
  type Panel,
} from './ui'
import { Apps, Control, Macros, Sharing } from './controls'
import { calm, still } from './motion'
import { MonitorPage } from './monitor'
import { useForecast, WeatherLine, WeatherPanel } from './weather'
import { Looks, useSavedLook } from './look'
import { Devices, LayoutEditor, Network, Options, Workspace } from './options'
import './style.css'
import './motion.css'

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
      <section>
        <Logo />
        <h1>{offline ? 'PC offline' : 'Pair your display'}</h1>
        {!offline && (navigator as { standalone?: boolean }).standalone === false && (
          <p>
            First tap Share → Add to Home Screen and open H.A.L.O. from there. Since iOS 26, Share
            is behind the button next to the address. The icon has its own pairing and fills the
            whole screen.
          </p>
        )}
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

// Opened from the Home Screen of an iPhone with iOS 26 or later, see [data-hazy].
const hazy =
  (navigator as { standalone?: boolean }).standalone === true &&
  CSS.supports('animation-timeline: scroll()')

/** A reminder stays until somebody taps it. */
function Due({
  title,
  detail,
  now,
  close,
}: {
  title: string
  detail: string
  now: Date
  close: () => void
}) {
  const [leaving, leave] = useState(false)
  const shown = useRef(performance.now()),
    latest = useRef(close)
  latest.current = close
  return (
    <div className={'due' + (leaving ? ' leaving' : '')} role="alert">
      <button
        onClick={() => {
          // The second half of a double tap must not close the next one as well.
          if (leaving || performance.now() - shown.current < 350) return
          leave(true)
          setTimeout(() => latest.current(), still() ? 0 : 220)
        }}
      >
        <BellRing key={now.getMinutes()} />
        <span>
          <b>{title}</b>
          <small>{detail}</small>
        </span>
        <X aria-label="Close" />
      </button>
    </div>
  )
}

function App() {
  const { s, update, warning } = useSettings()
  const { status, info, data, history, fresh, refresh, updateAudio } = useLive(s.refresh)
  const [now, tick] = useState(new Date()),
    [page, setPage] = useState<Page>('Dock'),
    [panel, open] = useState<Panel>(null)
  // The side of the tab bar that the next page comes from.
  const way = useRef(0)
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
  const [metric, setMetric] = useState<{ id: Metric }>({ id: 'cpu' })
  // The limit that a temperature has reached.
  const hot = useRef<Partial<Record<Metric, number>>>({})
  const working = useRef(false),
    lastActivity = useRef(Date.now()),
    previous = useRef<Profile>('Overview')
  const live = status === 'live'
  // The PC came back after a while, or the page was just opened: the dock wakes up with it.
  const [waking, rouse] = useState(false)
  // Each reading is a beat that moves the satellites on, see motion.css.
  // After an unlock, iOS can take the app on the screen for a hidden one. It then stops every
  // movement at its first picture, so nothing may move.
  const moving = s.motion && !calm.matches && !(live && document.hidden)
  const beats = useRef({ count: 0, last: 0 })
  if (moving && data && data.time !== beats.current.last)
    beats.current = { count: beats.current.count + 1, last: data.time }
  const lost = useRef(0)
  useEffect(() => {
    if (!live) return
    if (Date.now() - lost.current > 10000) rouse(true)
    const settled = setTimeout(() => rouse(false), 1700)
    return () => {
      clearTimeout(settled)
      rouse(false)
      lost.current = Date.now()
    }
  }, [live])
  const forecast = useForecast(info, s, live, now, update)
  const standing = (s.profile === 'Standby' || idle) && page === 'Dock'
  useSavedLook(s, update, live, standing, () => open((current) => current || 'Saved layouts'))
  const slot = timeOf(now),
    night =
      s.automatic && (s.from < s.to ? slot >= s.from && slot < s.to : slot >= s.from || slot < s.to)
  const theme = night ? s.night : s.theme
  const layoutKey = s.profile + (land ? 'Landscape' : 'Portrait')
  const layout = s.layouts[layoutKey] || defaultLayout(s.profile, info?.fps)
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
    // On the full second, so that the digits turn when the second hand passes the top.
    let timer = 0
    const next = () => {
      tick(new Date())
      timer = window.setTimeout(next, 1000 - (Date.now() % 1000))
    }
    next()
    return () => {
      clearTimeout(timer)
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
  }, [now])
  useEffect(() => {
    if (!s.awake) return
    if (!navigator.wakeLock) {
      setWake('Wake lock is unavailable in this browser.')
      return
    }
    let lock: WakeLockSentinel | undefined,
      asking = false,
      stopped = false
    async function acquire() {
      if (document.hidden || asking || (lock && !lock.released)) return
      asking = true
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
      } finally {
        asking = false
      }
    }
    acquire()
    // Safari only grants it during a tap, so the first one on the page brings it.
    document.addEventListener('click', acquire)
    document.addEventListener('visibilitychange', acquire)
    return () => {
      stopped = true
      lock?.release()
      document.removeEventListener('click', acquire)
      document.removeEventListener('visibilitychange', acquire)
    }
  }, [s.awake])
  function go(p: Page) {
    way.current = Math.sign(tabs.indexOf(p) - tabs.indexOf(page))
    setPage(p)
    open(null)
    setIdle(false)
    document.querySelector('.content')?.scrollTo(0, 0)
  }
  function inspect(id: Metric) {
    setMetric({ id })
    go('Monitor')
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
  // Both follow from what is saved, so they also wait for a phone that was locked.
  const due = s.tasks
    .filter((t) => !t.notified && !t.done && t.due && +new Date(t.due) <= +now)
    .sort((a, b) => +new Date(a.due) - +new Date(b.due))
  const card =
    s.end && s.end <= +now ? (
      <Due
        key="focus"
        now={now}
        title="Focus session complete"
        detail={s.focus + ' minutes'}
        // The next session may have been started while the message was leaving.
        close={() => update((s) => (s.end > Date.now() ? {} : { end: 0, left: s.focus * 60 }))}
      />
    ) : due.length ? (
      <Due
        key={due[0].id}
        now={now}
        title={due[0].text}
        detail={
          'Reminder · ' +
          dueAt(due[0], now, s.hour24) +
          (due.length > 1 ? ' · ' + (due.length - 1) + ' more' : '')
        }
        close={() =>
          update((s) => ({
            tasks: s.tasks.map((t) => (t.id === due[0].id ? { ...t, notified: true } : t)),
          }))
        }
      />
    ) : null
  const shell = (node: React.ReactNode) => (
    <div
      className="halo"
      data-theme={theme}
      data-motion={moving ? 'on' : 'off'}
      data-hazy={hazy || undefined}
      data-live={live}
      data-waking={waking || undefined}
      style={
        {
          ...style,
          '--tab': tabs.indexOf(page),
          '--beats': beats.current.count,
        } as CSSProperties
      }
    >
      <div className="lid" />
      <div className="sky" aria-hidden="true">
        <i />
        <i />
        <i />
        <i />
        <i />
      </div>
      {node}
      {(!info || standing) && card}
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
  // Around the limit a warning would come and go with every reading. Another limit counts at once.
  for (const id of ['cpuTemp', 'gpuTemp'] as const) {
    const near = (data?.[id] || 0) >= s.alert - (hot.current[id] === s.alert ? 3 : 0)
    hot.current[id] = live && near ? s.alert : 0
  }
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
    inspect,
    hot: hot.current,
  }
  const Icon = pIcons[s.profile]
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
  const part = hottest(data, hot.current),
    heat = fmt(data?.[part]) + ' °C'
  const alert = hot.current[part] ? (
    <>
      <span className="unseen" role="alert">
        The PC is hot.
      </span>
      <button
        className={'alert' + (card ? ' short' : '')}
        aria-label={heat + ' · Check temperatures'}
        onClick={() => {
          if (standing && s.profile === 'Standby') select(previous.current)
          inspect(part)
        }}
      >
        <i key={now.getMinutes()} />
        <TriangleAlert />
        <span>
          {heat}
          <span> · Check temperatures</span>
        </span>
      </button>
    </>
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
            {!panel && card}
            {alert}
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
          <main className="content" key={page} aria-label={nameOf(page)}>
            <div className="page" style={{ '--way': way.current } as CSSProperties}>
              {page === 'Dock' ? (
                <Dock />
              ) : page === 'Monitor' ? (
                <MonitorPage metric={metric} waking={waking} />
              ) : page === 'Control' ? (
                <Control />
              ) : page === 'Workspace' ? (
                <Workspace />
              ) : (
                <Options wake={wake} />
              )}
            </div>
          </main>
          <nav aria-label="Main">
            {tabs.map((tab, i) => {
              const I = [House, Activity, SlidersHorizontal, PanelsTopLeft, Gear][i]
              return (
                <button
                  key={tab}
                  aria-current={page === tab ? 'page' : undefined}
                  onClick={() => go(tab)}
                >
                  <I />
                  {nameOf(tab)}
                </button>
              )
            })}
          </nav>
        </div>
      )}
      {standing && alert}
      {panel && popup && (
        <Dialog
          key={panel}
          title={panel === 'Network' ? 'Wi-Fi QR' : panel}
          close={() => open(null)}
        >
          {card}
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
