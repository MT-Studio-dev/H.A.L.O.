import { useEffect, useState } from 'react'
import {
  ArrowDown,
  ArrowUp,
  Check,
  ChevronLeft,
  ChevronRight,
  Maximize2,
  Minimize2,
  Plus,
  Trash2,
  Wifi,
  Radio,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react'
import { QRCodeSVG } from 'qrcode.react'
import {
  defaultLayout,
  labels,
  measures,
  fmt,
  units,
  otherLinks,
  request,
  themes,
  timeOf,
  type Theme,
  type Metric,
  type Task,
  type CalendarEvent,
} from './model'
import { Box, FocusTimer, Health, Media, useDock } from './ui'
import { WeatherCard } from './weather'
import { calm } from './motion'

function Network() {
  const [ssid, network] = useState(''),
    [pass, password] = useState(''),
    [show, set] = useState(false)
  const escape = (str: string) => str.replace(/[;,:\\"]/g, (c) => '\\' + c)
  return (
    <div className="stack">
      <label>
        Network name
        <input
          value={ssid}
          onChange={(e) => {
            network(e.target.value)
            set(false)
          }}
          autoComplete="off"
        />
      </label>
      <label>
        Wi-Fi password
        <input
          type="password"
          value={pass}
          onChange={(e) => {
            password(e.target.value)
            set(false)
          }}
          autoComplete="off"
        />
      </label>
      <button disabled={!ssid} onClick={() => set(!show)}>
        <Wifi />
        {show ? 'Hide code' : 'Show Wi-Fi QR'}
      </button>
      {show && (
        <div className="wifi">
          <QRCodeSVG
            marginSize={4}
            size={196}
            value={
              'WIFI:T:' +
              (pass ? 'WPA' : 'nopass') +
              ';S:' +
              escape(ssid) +
              ';P:' +
              escape(pass) +
              ';;'
            }
          />
        </div>
      )}
      <small>
        Anyone scanning the code can join. These fields stay on this screen and clear when you close
        it.
      </small>
    </div>
  )
}
function localDate(d: Date) {
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, '0'),
    String(d.getDate()).padStart(2, '0'),
  ].join('-')
}
function onDate(event: CalendarEvent, day: string) {
  if (event.allDay) return event.start <= day && day < event.end
  const start = new Date(event.start)
  const finish = new Date(Math.max(+start, Date.parse(event.end) - 1))
  return localDate(start) <= day && day <= localDate(finish)
}

// Suggest 9:00, or the next full hour today. Never suggest a time that already passed.
function suggestedReminder(day: string, now: Date) {
  const time = new Date(day + 'T09:00')
  if (day === localDate(now) && time <= now) time.setHours(now.getHours() + 1)
  return time > now && localDate(time) === day ? day + 'T' + timeOf(time) : ''
}

function Agenda({ day }: { day: string }) {
  const { data, now, live, s } = useDock()
  const agenda = data?.links?.agenda
  if (agenda === undefined) return null
  if (agenda === null) return <small>Calendar unavailable. Check the file on Windows.</small>
  const events = agenda.events.filter((e) =>
    day
      ? onDate(e, day)
      : e.allDay
        ? e.end > localDate(now)
        : Date.parse(e.end) >= now.getTime() || Date.parse(e.start) >= now.getTime(),
  )
  const date = (e: CalendarEvent) => new Date(e.allDay ? e.start + 'T12:00' : e.start)
  const time = (stamp: string) =>
    new Date(stamp).toLocaleTimeString([], {
      hour: 'numeric',
      minute: '2-digit',
      hour12: !s.hour24,
    })
  return (
    <section className="agendaList" aria-label="PC calendar">
      <div className="line">
        <strong>{day ? 'On this day' : 'Coming up'}</strong>
        <small>{live ? 'PC calendar' : 'Offline'}</small>
      </div>
      {events.slice(0, day ? 50 : 5).map((e, i) => (
        <div className="agendaItem" key={i}>
          <time dateTime={e.start}>
            {date(e).toLocaleDateString([], { month: 'short', day: 'numeric' })}
          </time>
          <span>
            {e.title}
            <small>
              {e.allDay
                ? 'All day'
                : time(e.start) + (e.end === e.start ? '' : ' – ' + time(e.end))}
            </small>
          </span>
        </div>
      ))}
      {!events.length && (
        <small>
          {day && (day > agenda.until || day < localDate(now))
            ? 'This date is outside the 14-day calendar.'
            : 'No events to show.'}
        </small>
      )}
      {!!agenda.skipped && (
        <small>Some calendar entries could not be read. Check Services on Windows.</small>
      )}
      {agenda.more && <small>Showing the first 50 events in the next 14 days.</small>}
    </section>
  )
}

export function Workspace() {
  const { s, update, now, data, info, can, run, ask } = useDock()
  const [item, text] = useState(''),
    [due, date] = useState('')
  const [month, setMonth] = useState(new Date(now.getFullYear(), now.getMonth(), 1))
  const [day, setDay] = useState('')
  const [editing, editTask] = useState<number | null>(null)
  const showAll = () => {
    setDay('')
    if (editing === null) date('')
  }
  const resetTask = () => {
    editTask(null)
    text('')
    date('')
    setDay('')
  }
  const events = data?.links?.agenda?.events || []
  const y = month.getFullYear(),
    m = month.getMonth()
  const allDays = Array.from({ length: new Date(y, m + 1, 0).getDate() }, (_, i) => i + 1)
  const key = (n: number) =>
    [y, String(m + 1).padStart(2, '0'), String(n).padStart(2, '0')].join('-')
  const reminder = (t: Task) =>
    t.due
      ? new Date(t.due).toLocaleString([], {
          month: 'short',
          day: 'numeric',
          hour: 'numeric',
          minute: '2-digit',
        })
      : ''
  return (
    <div className="columns workspace">
      <div className="stack">
        <Box
          title="Focus timer"
          extra={
            <select
              aria-label="Timer duration"
              value={s.focus}
              onChange={(e) =>
                update({ focus: +e.target.value, left: +e.target.value * 60, end: 0 })
              }
            >
              {[5, 15, 25, 45, 60].map((t) => (
                <option key={t} value={t}>
                  {t} min
                </option>
              ))}
            </select>
          }
        >
          <FocusTimer />
        </Box>
        <Box title="Now playing">
          <Media />
        </Box>
        <Box title="Weather" order={2}>
          <WeatherCard />
        </Box>
        <Box title="Smart devices" order={4}>
          {data?.links?.homeError && <small>Check Home Assistant settings on the PC.</small>}
          {data?.links?.mqttStatus && (
            <div className="line">
              <span>MQTT broker</span>
              <b className={data.links.mqttStatus === 'Connected' ? 'ok' : 'warn'}>
                {data.links.mqttStatus}
              </b>
            </div>
          )}
          {Object.entries(data?.links?.home || {}).map(([n, v]) => (
            <div key={n} className="line">
              {n} · {v ?? 'Unavailable'}
              {info.home.includes(n) && (
                <button
                  disabled={!can('integrations') || (v !== 'on' && v !== 'off')}
                  onClick={() => ask('Toggle ' + n, () => run('home', n))}
                >
                  Toggle
                </button>
              )}
            </div>
          ))}
          {Object.entries(data?.links?.sensors || {}).map(([n, v]) => (
            <div key={n} className="line">
              <span>{n}</span>
              <b className={v.state === 'Live' ? '' : 'warn'}>
                {v.state === 'Live'
                  ? v.value + (v.unit ? ' ' + v.unit : '') + ' · ' + v.age + 's ago'
                  : v.state}
              </b>
            </div>
          ))}
          {info.mqtt.map((n) => (
            <button
              key={n}
              disabled={!can('integrations') || data?.links?.mqttStatus !== 'Connected'}
              onClick={() => ask(n, () => run('mqtt', n))}
            >
              {n}
            </button>
          ))}
          {!info.device.grants.includes('integrations') && (
            <p>Enable Connected services on the PC to see smart devices.</p>
          )}
          {info.device.grants.includes('integrations') &&
            !data?.links?.mqttStatus &&
            !data?.links?.homeError &&
            !info.mqtt.length &&
            !Object.keys(data?.links?.home || {}).length &&
            !Object.keys(data?.links?.sensors || {}).length && (
              <p>Connect an ESP32 over MQTT or add Home Assistant entities on the PC.</p>
            )}
        </Box>
      </div>
      <div className="stack">
        <Box title="Tasks & reminders" order={1}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault()
              if (!item.trim()) return
              const task = { id: editing ?? Date.now(), text: item.trim(), due, done: false }
              update({
                tasks:
                  editing === null
                    ? [...s.tasks, task]
                    : s.tasks.map((t) =>
                        t.id === editing
                          ? { ...t, text: task.text, due, notified: t.due === due && t.notified }
                          : t,
                      ),
              })
              resetTask()
            }}
          >
            <input
              placeholder="Add a task"
              aria-label="Task"
              maxLength={120}
              value={item}
              onChange={(e) => text(e.target.value)}
            />
            <label>
              Remind me while H.A.L.O. is open
              <input type="datetime-local" value={due} onChange={(e) => date(e.target.value)} />
            </label>
            <button disabled={!item.trim()} type="submit">
              <Plus />
              {editing === null ? 'Add task' : 'Save task'}
            </button>
            {editing !== null && (
              <button type="button" onClick={resetTask}>
                Cancel edit
              </button>
            )}
          </form>
          {day && <button onClick={showAll}>{day} · Show all</button>}
          {s.tasks
            .filter((t) => !day || t.due.startsWith(day))
            .map((t) => (
              <div key={t.id} className="row taskRow">
                <label className="check">
                  <input
                    type="checkbox"
                    checked={t.done}
                    onChange={() =>
                      update({ tasks: s.tasks.map((v) => (v === t ? { ...v, done: !v.done } : v)) })
                    }
                  />
                  <span className={t.done ? 'done' : ''}>
                    {t.text}
                    <small>{reminder(t)}</small>
                  </span>
                </label>
                <button
                  aria-label={'Edit task ' + t.text}
                  onClick={() => {
                    editTask(t.id)
                    text(t.text)
                    date(t.due)
                  }}
                >
                  Edit
                </button>
                <button
                  className="icon"
                  aria-label="Remove task"
                  onClick={() => {
                    if (editing === t.id) resetTask()
                    update({ tasks: s.tasks.filter((v) => v !== t) })
                  }}
                >
                  <Trash2 />
                </button>
              </div>
            ))}
        </Box>
        <Box
          title={month.toLocaleDateString('en', { month: 'long', year: 'numeric' })}
          order={1}
          extra={
            <div className="row">
              <button
                className="icon"
                aria-label="Previous month"
                onClick={() => setMonth(new Date(y, m - 1, 1))}
              >
                <ChevronLeft />
              </button>
              <button
                className="icon"
                aria-label="Next month"
                onClick={() => setMonth(new Date(y, m + 1, 1))}
              >
                <ChevronRight />
              </button>
            </div>
          }
        >
          <div className="calendar">
            {'SMTWTFS'.split('').map((v, i) => (
              <small key={i}>{v}</small>
            ))}
            {allDays.map((n) => (
              <button
                key={n}
                style={n === 1 ? { gridColumnStart: month.getDay() + 1 } : {}}
                aria-pressed={day === key(n)}
                className={
                  (s.tasks.some((t) => !t.done && t.due.startsWith(key(n))) ||
                  events.some((e) => onDate(e, key(n)))
                    ? 'marked '
                    : '') + (new Date(y, m, n).toDateString() === now.toDateString() ? 'today' : '')
                }
                onClick={() => {
                  setDay(key(n))
                  const suggested = suggestedReminder(key(n), now)
                  if (suggested || editing === null) date(suggested)
                }}
              >
                {n}
              </button>
            ))}
          </div>
          {day && <button onClick={showAll}>{day} · Show upcoming</button>}
          <Agenda day={day} />
          {data?.links && data.links.agenda === undefined && (
            <small>
              To see upcoming events, choose an .ics file in Services → Calendar on Windows.
            </small>
          )}
        </Box>
        <Box title="Developer" order={3}>
          <Health />
        </Box>
      </div>
    </div>
  )
}

type Probe = { secure: boolean; sampleAgeMs: number | null; version: string }

function Connection() {
  const { live, info, data, reconnect, land } = useDock()
  const [sample, setSample] = useState<(Probe & { delay: number }) | null>(null)
  const [loading, check] = useState(false)
  const [error, warn] = useState(false)
  const [retry, retest] = useState(0)
  useEffect(() => {
    let active = true
    setSample(null)
    warn(false)
    if (!live) return
    check(true)
    const start = performance.now()
    request<Probe>('/connection')
      .then(
        (r) => {
          if (active) setSample({ ...r, delay: Math.round(performance.now() - start) })
        },
        () => {
          if (active) warn(true)
        },
      )
      .finally(() => {
        if (active) check(false)
      })
    return () => {
      active = false
    }
  }, [live, retry])
  const expiry = info.device.expires
  const version = sample?.version || info.version
  const healthy = sample && sample.sampleAgeMs !== null && sample.sampleAgeMs < 6000
  return (
    <section className="connection" aria-label="Connection details">
      <div className="line">
        <h3>{data?.host || 'PC'}</h3>
        <span className={'row ' + (live ? 'ok' : 'warn')}>
          <i className={live ? 'dot' : 'dot off'} />
          {live ? 'Live' : 'Offline'}
        </span>
      </div>
      <small>
        {location.host}
        {location.hostname.endsWith('.local') && ' · Stable link'}
        {location.hostname.endsWith('.ts.net') && ' · Tailscale Serve'}
        {version && ' · H.A.L.O. ' + version}
      </small>
      <div className="connectionStats">
        <div>
          <small>PC response</small>
          <b>{live && sample ? sample.delay + ' ms' : '—'}</b>
        </div>
        <div>
          <small>Data at test</small>
          <b>{live && sample ? (healthy ? 'Fresh' : 'Waiting') : '—'}</b>
        </div>
      </div>
      <div className="line">
        <span className="row">
          <Radio />
          Display
        </span>
        <small>
          {land ? 'Landscape' : 'Portrait'} · {window.innerWidth} × {window.innerHeight}
        </small>
      </div>
      <div className="line">
        <span className="row">
          <ShieldCheck />
          {location.protocol === 'https:' ? 'HTTPS' : 'Local'}
        </span>
        {expiry && (
          <small>
            Paired until{' '}
            {new Date(expiry).toLocaleDateString('en-GB', {
              day: 'numeric',
              month: 'short',
              year: 'numeric',
            })}
          </small>
        )}
      </div>
      {!live && (
        <small role="status">
          {location.hostname.endsWith('.ts.net')
            ? 'Check that both devices are signed in to Tailscale and Serve is running on your PC.'
            : location.hostname.endsWith('.local')
              ? 'Check that the PC is awake and H.A.L.O. is running on the same network. This link reconnects by itself.'
              : 'Check that the PC is awake and H.A.L.O. is running. If the PC has a new address, open the link it shows.'}
        </small>
      )}
      {!live &&
        otherLinks().map((link) => (
          <a className="link" href={link} key={link}>
            Open {link.replace('https://', '')}, if this phone was set up for it
          </a>
        ))}
      {live && error && (
        <small role="status">Couldn’t test the connection. Try again shortly.</small>
      )}
      <button
        disabled={live && loading}
        onClick={() => (live ? retest((n) => n + 1) : reconnect())}
      >
        <RefreshCw />
        {!live ? 'Reconnect now' : loading ? 'Checking…' : 'Check connection'}
      </button>
    </section>
  )
}

export function Devices() {
  const { s, update, info, notice, ask } = useDock()
  const [name, setName] = useState(''),
    [url, setUrl] = useState('')
  function add() {
    try {
      const u = new URL(url)
      if (u.protocol !== 'https:' || u.username || u.password || !name.trim()) throw Error()
      update({ hosts: [...s.hosts, { name: name.trim(), url: u.origin }] })
      setUrl('')
      setName('')
    } catch {
      notice('Enter a PC name and an HTTPS address')
    }
  }
  return (
    <div className="stack">
      <Connection />
      <h3>{info.device.name}</h3>
      <small>Device {info.device.id.slice(-6).toUpperCase()} · Monitoring is always on</small>
      {[
        ['control', 'PC controls & apps'],
        ['power', 'Sleep, restart & off'],
        ['share', 'Files, clipboard & screenshots'],
        ['integrations', 'Connected services'],
      ].map(([key, label]) => {
        const allowed = info.device.grants.includes(key)
        return (
          <div className="line" key={key}>
            <span>{label}</span>
            <b className={allowed ? 'ok' : ''}>{allowed ? 'On' : 'Off'}</b>
          </div>
        )
      })}
      <small>
        To change access, select this device in H.A.L.O. on Windows and choose Edit permissions.
      </small>
      <h3>Other PCs</h3>
      <small>
        To control another PC, open its own dock, pair with it and save the link here. To watch
        several PCs on this dock, choose Other PCs in H.A.L.O. on Windows.
      </small>
      {s.hosts.map((h, i) => (
        <div className="line" key={i}>
          <a className="link" href={h.url}>
            {h.name}
          </a>
          <button
            aria-label="Remove PC shortcut"
            className="icon"
            onClick={() => update({ hosts: s.hosts.filter((_, j) => i !== j) })}
          >
            <Trash2 />
          </button>
        </div>
      ))}
      <input
        placeholder="PC name"
        aria-label="PC name"
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      <input
        type="url"
        aria-label="PC address"
        placeholder="https://halo-1234abcd.local:8765"
        value={url}
        onChange={(e) => setUrl(e.target.value)}
      />
      <button onClick={add}>Save PC link</button>
      <button
        className="danger"
        onClick={() =>
          ask('Unpair this device', async () => {
            try {
              await request('/forget', {})
              location.reload()
            } catch {
              notice('Reconnect to unpair, or revoke on the PC')
            }
          })
        }
      >
        Unpair this device
      </button>
    </div>
  )
}

export function LayoutEditor() {
  const { s, layout, layoutKey, update, land, data, info } = useDock()
  const other = s.profile + (land ? 'Portrait' : 'Landscape')
  const save = (v: typeof layout) => update({ layouts: { ...s.layouts, [layoutKey]: v } })
  function move(i: number, j: number) {
    const next = [...layout]
    ;[next[i], next[j]] = [next[j], next[i]]
    save(next)
  }
  const used = layout.reduce((n, v) => n + (v.wide ? 2 : 1), 0)
  return (
    <div className="stack">
      <p>
        {s.profile} · {land ? 'Landscape' : 'Portrait'} · {used}/4 spaces
      </p>
      <div className="layoutPreview" aria-label="Widget preview">
        {layout.map(({ id, wide }) => (
          <div key={id} className={wide || layout.length === 1 ? 'double' : ''}>
            <span>{labels[id]}</span>
            <b>{data?.[id] != null ? fmt(data[id]) + ' ' + units[id] : 'Unavailable'}</b>
          </div>
        ))}
      </div>
      {layout.map(({ id, wide }, i) => (
        <div key={id} className="editor">
          <span>{labels[id]}</span>
          <button aria-label="Move up" disabled={!i} onClick={() => move(i, i - 1)}>
            <ArrowUp />
          </button>
          <button
            aria-label="Move down"
            disabled={i === layout.length - 1}
            onClick={() => move(i, i + 1)}
          >
            <ArrowDown />
          </button>
          <button
            aria-label="Resize"
            disabled={!wide && used === 4}
            onClick={() => save(layout.map((t) => (t.id === id ? { id, wide: !wide } : t)))}
          >
            {wide ? <Minimize2 /> : <Maximize2 />}
          </button>
          <button
            aria-label="Hide"
            disabled={layout.length === 1}
            onClick={() => save(layout.filter((v) => v.id !== id))}
          >
            <Trash2 />
          </button>
        </div>
      ))}
      <label>
        Add a widget
        <select
          value=""
          disabled={used === 4}
          onChange={(e) => save([...layout, { id: e.target.value as Metric, wide: false }])}
        >
          <option value="" disabled>
            {used === 4 ? 'Hide a widget to free space' : 'Choose a widget'}
          </option>
          {measures
            .filter((n) => !layout.some((item) => item.id === n))
            .map((n) => (
              <option value={n} key={n}>
                {labels[n]}
              </option>
            ))}
        </select>
      </label>
      <button onClick={() => save(s.layouts[other] || defaultLayout(s.profile, info.fps))}>
        Copy from {land ? 'portrait' : 'landscape'}
      </button>
      <button onClick={() => save(defaultLayout(s.profile, info.fps))}>Reset this layout</button>
    </div>
  )
}
export function Options({ wake }: { wake: string }) {
  const { s, update, open, notice, land } = useDock()
  const upload = (file?: File) => {
    if (!file) return
    const src = URL.createObjectURL(file),
      img = new Image()
    img.onload = () => {
      const scale = Math.min(1, 1366 / Math.max(img.width, img.height)),
        canvas = document.createElement('canvas')
      canvas.width = img.width * scale
      canvas.height = img.height * scale
      canvas.getContext('2d')!.drawImage(img, 0, 0, canvas.width, canvas.height)
      update({ wallpaper: canvas.toDataURL('image/jpeg', 0.75) })
      URL.revokeObjectURL(src)
    }
    img.onerror = () => {
      URL.revokeObjectURL(src)
      notice('Could not open that image')
    }
    img.src = src
  }
  const toggle = (
    k: 'hour24' | 'awake' | 'shift' | 'motion' | 'automatic' | 'showWeather',
    label: string,
  ) => (
    <label className="check">
      <input type="checkbox" checked={s[k]} onChange={() => update({ [k]: !s[k] })} />
      {label}
    </label>
  )
  return (
    <div className="columns">
      <div className="stack">
        <Box title="Appearance">
          {(Object.keys(themes) as Theme[]).map((t) => (
            <button
              className="option"
              key={t}
              onClick={() => update({ theme: t, accent: '', automatic: false })}
            >
              <i className="swatch" style={{ background: themes[t][0], color: themes[t][1] }} />
              <span>
                {t}
                <small>{themes[t][2]}</small>
              </span>
              {s.theme === t && <Check />}
            </button>
          ))}
          <label className="line">
            Custom accent
            <input
              type="color"
              value={s.accent || themes[s.theme][1]}
              onChange={(e) => update({ accent: e.target.value })}
            />
          </label>
          {s.accent && <button onClick={() => update({ accent: '' })}>Use theme accent</button>}
          <label>
            Wallpaper
            <input type="file" accept="image/*" onChange={(e) => upload(e.target.files?.[0])} />
          </label>
          {s.wallpaper && (
            <button onClick={() => update({ wallpaper: '' })}>Clear wallpaper</button>
          )}
        </Box>
        <Box title="Connections" order={1}>
          <button onClick={() => open('Devices')}>PCs & permissions</button>
          <button onClick={() => open('Network')}>Share Wi-Fi by QR</button>
          <p>Use the Windows agent to pair phones and configure optional services.</p>
        </Box>
      </div>
      <div className="stack">
        <Box title="Display">
          {toggle('automatic', 'Schedule a night theme')}
          {s.automatic && (
            <>
              <label>
                Night theme
                <select
                  value={s.night}
                  onChange={(e) => update({ night: e.target.value as Theme })}
                >
                  {Object.keys(themes).map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </label>
              <div className="grid2">
                <label>
                  From
                  <input
                    type="time"
                    value={s.from}
                    onChange={(e) => update({ from: e.target.value })}
                  />
                </label>
                <label>
                  Until
                  <input
                    type="time"
                    value={s.to}
                    onChange={(e) => update({ to: e.target.value })}
                  />
                </label>
              </div>
            </>
          )}
          {toggle('hour24', '24-hour clock')}
          {toggle('awake', 'Keep screen awake')}
          {s.awake && <small>{wake}</small>}
          {toggle('shift', 'Shift standby clock slightly')}
          {toggle('motion', 'Animations')}
          {s.motion && calm.matches && (
            <small>
              Nothing moves because this phone asks for it: Reduce Motion on iPhone, Remove
              animations on Android.
            </small>
          )}
          <label>
            Enter standby after
            <select value={s.idle} onChange={(e) => update({ idle: +e.target.value })}>
              {[0, 1, 5, 10, 30].map((n) => (
                <option key={n} value={n}>
                  {n ? n + ' minutes' : 'Never'}
                </option>
              ))}
            </select>
          </label>
          <button
            onClick={() => {
              if (document.fullscreenElement) document.exitFullscreen()
              else if (document.fullscreenEnabled)
                document.documentElement
                  .requestFullscreen()
                  .catch(() => notice('Open from the Home Screen for full screen'))
              else notice('Add H.A.L.O. to the Home Screen for full screen')
            }}
          >
            Toggle full screen
          </button>
        </Box>
        <Box title="Dashboard">
          <WeatherCard />
          {toggle('showWeather', 'Weather on dock and standby')}
          <button onClick={() => open('Profiles')}>{s.profile} profile</button>
          {['Overview', 'Gaming'].includes(s.profile) ? (
            <button onClick={() => open('Layout')}>
              Edit {land ? 'landscape' : 'portrait'} widgets
            </button>
          ) : (
            <small>Choose Overview or Gaming to edit performance widgets.</small>
          )}
          <button onClick={() => open('Saved layouts')}>Copy from another display</button>
          <label>
            Display updates
            <select value={s.refresh} onChange={(e) => update({ refresh: +e.target.value })}>
              {[2, 4, 6, 10].map((n) => (
                <option key={n} value={n}>
                  {n} seconds
                </option>
              ))}
            </select>
          </label>
          <label>
            CPU and GPU alert · {s.alert} °C
            <input
              type="range"
              min="50"
              max="105"
              value={s.alert}
              onChange={(e) => update({ alert: +e.target.value })}
            />
          </label>
        </Box>
      </div>
    </div>
  )
}
export { Network }
