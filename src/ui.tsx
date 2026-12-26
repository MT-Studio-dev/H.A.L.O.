import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from 'react'
import { Count, Digits, still, useGlide } from './motion'
import { WeatherLine, type useForecast } from './weather'
import {
  X,
  Check,
  Cpu,
  MemoryStick,
  HardDrive,
  Gpu,
  ArrowDown,
  ArrowUp,
  Thermometer,
  Gauge,
  BatteryMedium,
  Fan,
  Zap,
  CircuitBoard,
  Volume2,
  VolumeX,
  SkipBack,
  SkipForward,
  Play,
  Pause,
  Music2,
  LockKeyhole,
  LayoutGrid,
  Monitor,
  Gamepad2,
  Code2,
  Timer,
  Moon,
  MonitorSmartphone,
  type LucideIcon,
} from 'lucide-react'
import {
  fmt,
  hottest,
  minutes,
  labels,
  units,
  profiles,
  type Info,
  type Data,
  type Point,
  type Metric,
  type Profile,
  type Settings,
  type Save,
  type Layout,
  type OtherPC,
} from './model'

export const tabs = ['Dock', 'Monitor', 'Control', 'Workspace', 'Settings'] as const
export type Page = (typeof tabs)[number]
export const nameOf = (page: Page) => (page === 'Workspace' ? 'Tools' : page)
export type Panel =
  | 'Profiles'
  | 'Apps'
  | 'Devices'
  | 'Sharing'
  | 'Layout'
  | 'Saved layouts'
  | 'Macros'
  | 'Network'
  | 'Weather'
  | null
type Context = {
  forecast: ReturnType<typeof useForecast>
  s: Settings
  update: Save
  data: Data | null
  info: Info
  now: Date
  history: Point[]
  live: boolean
  reconnect: () => void
  notice: (text: string) => void
  go: (p: Page) => void
  open: (p: Panel) => void
  can: (permission: string) => boolean
  run: (key: string, value?: unknown, confirm?: string) => Promise<boolean>
  ask: (action: string, fn: () => void, detail?: string, expires?: number) => void
  layout: Layout
  layoutKey: string
  select: (p: Profile) => void
  land: boolean
  inspect: (id: Metric) => void
  hot: Partial<Record<Metric, number>>
}
export const DockContext = createContext<Context>(null!)
export const useDock = () => useContext(DockContext)
const icons: Record<Metric, LucideIcon> = {
  cpu: Cpu,
  ram: MemoryStick,
  disk: HardDrive,
  gpu: Gpu,
  gpuTemp: Thermometer,
  cpuTemp: Thermometer,
  fps: Gauge,
  down: ArrowDown,
  up: ArrowUp,
  battery: BatteryMedium,
  fanRpm: Fan,
  gpuPower: Zap,
  vramLoad: CircuitBoard,
  cpuClock: Cpu,
  gpuClock: Gpu,
}
export const pIcons = {
  Overview: Monitor,
  Gaming: Gamepad2,
  PCs: MonitorSmartphone,
  Developer: Code2,
  Focus: Timer,
  Standby: Moon,
}
export function Logo() {
  return (
    <span className="brand">
      <i />
      H.A.L.O.
    </span>
  )
}
export function Dialog({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <div className="sheet">
        <div className="row spread sheetTitle">
          <h2>{title}</h2>
          <button className="icon" aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
/** One column takes every box in this order, two columns keep each to its own side. */
export function Box({
  title,
  children,
  extra,
  order,
}: {
  title: string
  children: ReactNode
  extra?: ReactNode
  order?: number
}) {
  return (
    <section className="box" style={{ order }}>
      <div className="row spread">
        <h3>{title}</h3>
        {extra}
      </div>
      {children}
    </section>
  )
}
export function Profiles() {
  const { s, select, data } = useDock()
  const desc = [
    'Clock, system load and shortcuts',
    'Graphics and temperatures first',
    'All your PCs at a glance',
    'Service health and GitHub activity',
    'Focus timer, tasks and music',
    'Minimal clock with gentle movement',
  ]
  return (
    <div className="stack">
      {profiles.map((p, i) => {
        const I = pIcons[p]
        // With a single PC this would only push the other profiles out of sight.
        if (p === 'PCs' && s.profile !== p && !Object.keys(data?.links?.pcs || {}).length) return
        return (
          <button key={p} className="option" onClick={() => select(p)}>
            <I />
            <span>
              {p}
              <small>{desc[i]}</small>
            </span>
            {p === s.profile && <Check />}
          </button>
        )
      })}
    </div>
  )
}
export function Clock({ standby = false }: { standby?: boolean }) {
  const { now, s, data } = useDock()
  const hour = now.getHours()
  const hours = s.hour24 ? String(hour).padStart(2, '0') : String(hour % 12 || 12)
  const mins = String(now.getMinutes()).padStart(2, '0')
  const half = s.hour24 ? '' : hour >= 12 ? 'PM' : 'AM'
  const offset = standby && s.shift ? Math.floor(now.getTime() / 60000) : 0
  const shift = offset
    ? { transform: 'translate(' + ((offset % 7) - 3) + 'px,' + ((offset % 5) - 2) + 'px)' }
    : {}
  const clock = (
    <div className="when" style={shift}>
      <div className="digits" role="img" aria-label={(hours + ':' + mins + ' ' + half).trim()}>
        <Digits text={hours} />
        <b key={data?.time}>:</b>
        <Digits text={mins} />
        {half && <small>{half}</small>}
      </div>
      <div className="date">
        {now.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}
      </div>
    </div>
  )
  if (!standby) return clock
  return (
    <>
      <div className="seconds" style={shift}>
        <SecondHand key={mins + still()} />
      </div>
      {clock}
    </>
  )
}
/** Goes around once a minute. Every minute starts a new one, and so does the end of a pause in
    which nothing moved. So it is never late. */
function SecondHand() {
  const [passed] = useState(() => -(Date.now() % 60000) + 'ms')
  return <i style={{ animationDelay: passed }} />
}
export function Spark({
  id,
  full = false,
  limit = 180,
}: {
  id: Metric
  full?: boolean
  limit?: number
}) {
  const { history, s } = useDock()
  const end = history.at(-1)?.time || 0
  const points = history.slice(-limit).filter((p) => p.time >= end - limit * 2000)
  const start = points[0]?.time || 0
  const nums = points.map((p) => p[id]).filter((x): x is number => x != null && Number.isFinite(x))
  const max = Math.max(...nums, ['%', '°C'].includes(units[id]) ? 100 : 1)
  const segments: { x: number; y: number }[][] = []
  let prev = 0
  // While the large chart glides, the readings that just left it still fill its left edge.
  const older = full ? history.slice(-points.length - 3, -points.length) : []
  for (const p of [...older, ...points]) {
    const v = p[id]
    if (v == null || !Number.isFinite(v)) {
      prev = 0
      continue
    }
    if (!prev || p.time - prev > 6000 || p.time < prev) segments.push([])
    const x = Math.round((3000 * (p.time - start)) / Math.max(1, end - start)) / 10
    const y = Math.round(10 * (46 - (v / max) * 42)) / 10
    segments.at(-1)!.push({ x, y })
    prev = p.time
  }
  // The heights of the last two points, if the last reading is there.
  const tail =
    prev === end
      ? segments
          .at(-1)!
          .slice(-2)
          .map((p) => p.y * 2)
      : []
  // Over six minutes, one reading is not even two pixels.
  const [line, tip] = useGlide(full && limit <= 30, start, end, history.at(-2)?.time, tail)
  if (nums.length < 2)
    return (
      <div className="noSpark">
        {full ? (nums.length ? 'Collecting readings…' : 'No readings in this range') : ''}
      </div>
    )
  const chart = (
    <svg
      ref={line}
      viewBox="0 0 300 50"
      className="spark"
      preserveAspectRatio="none"
      role="img"
      aria-label={
        labels[id] +
        ' trend, ' +
        fmt(Math.min(...nums), 1) +
        ' to ' +
        fmt(Math.max(...nums), 1) +
        ' ' +
        units[id]
      }
    >
      {full && (
        <linearGradient id="glow" x1="0" x2="0" y1="0" y2="1">
          <stop stopColor="currentColor" stopOpacity=".42" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      )}
      {full && units[id] === '°C' && (
        <line
          x2="300"
          y1={46 - (s.alert / max) * 42}
          y2={46 - (s.alert / max) * 42}
          stroke="var(--danger)"
          strokeDasharray="4 5"
          vectorEffect="non-scaling-stroke"
        />
      )}
      {segments.map((segment, i) => {
        const coords = segment.map((p) => p.x + ',' + p.y).join(' ')
        const first = segment[0],
          last = segment.at(-1)!
        if (segment.length === 1)
          return <circle key={i} cx={first.x} cy={first.y} r={1.8} fill="currentColor" />
        return (
          <g key={i}>
            <polygon
              points={first.x + ',50 ' + coords + ' ' + last.x + ',50'}
              opacity={full ? 1 : 0.085}
              fill={full ? 'url(#glow)' : 'currentColor'}
            />
            <polyline
              points={coords}
              fill="none"
              stroke="currentColor"
              strokeWidth={full ? 2 : 1.6}
              vectorEffect="non-scaling-stroke"
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          </g>
        )
      })}
    </svg>
  )
  if (!full) return chart
  return (
    <>
      {chart}
      <small>
        {fmt(max)} {units[id]}
      </small>
      {tail.length > 0 && (
        <i ref={tip} className="tip" style={{ transform: 'translateY(' + tail.at(-1) + '%)' }} />
      )}
    </>
  )
}
export function Tile({
  id,
  wide = false,
  place,
  onClick,
}: {
  id: Metric
  wide?: boolean
  place: number
  onClick: () => void
}) {
  const { data, hot } = useDock(),
    value = data?.[id],
    Icon = icons[id]
  const clock = units[id] === 'MHz'
  const unit = clock ? 'GHz' : id === 'fps' ? '' : units[id]
  const amount = clock && value != null ? value / 1000 : value
  const digits = clock ? 2 : unit === 'Mbps' ? 1 : 0
  // Counts how often the reading rose, so that each time the tip of its bar glows once.
  const before = useRef(value),
    rises = useRef(0)
  if (value != null && value - (before.current ?? value) >= 3) rises.current++
  before.current = value
  return (
    <button
      className={'tile ' + (wide ? 'wide' : '') + (hot[id] ? ' hot' : '')}
      aria-label={
        labels[id] +
        (value == null ? ' unavailable. View details' : ' ' + fmt(amount, digits) + ' ' + unit)
      }
      style={{ '--n': place } as CSSProperties}
      onClick={onClick}
    >
      <span className="measure">
        <Icon />
        {labels[id]}
      </span>
      <span className="value">
        {digits ? fmt(amount, digits) : <Count value={amount} />}
        <small>{value != null ? unit : ''}</small>
      </span>
      {value != null && (
        <>
          <Spark id={id} />
          {unit === '%' && (
            <span className="segments">
              <i style={{ transform: 'scaleX(' + value / 100 + ')' }}>
                {rises.current > 0 && <u key={rises.current} />}
              </i>
            </span>
          )}
        </>
      )}
    </button>
  )
}
export function Level({
  title,
  value,
  disabled,
  onSet,
}: {
  title: string
  value?: number
  disabled: boolean
  onSet: (n: number) => void
}) {
  const [draft, set] = useState<number | null>(null)
  const editing = useRef<number | null>(null)
  const v = draft ?? value ?? 0
  function send() {
    if (editing.current !== null && !disabled) onSet(editing.current)
    editing.current = null
    set(null)
  }
  useEffect(() => {
    if (disabled) {
      editing.current = null
      set(null)
    }
  }, [disabled])
  return (
    <label className="level">
      <span>{title === 'Volume' ? <Volume2 aria-label="Volume" /> : title}</span>
      <input
        type="range"
        aria-label={title}
        min={0}
        max={100}
        disabled={disabled}
        value={v}
        style={{ backgroundSize: v + '% 5px, 100% 5px' }}
        onChange={(e) => {
          editing.current = +e.target.value
          set(editing.current)
        }}
        onPointerUp={send}
        onPointerCancel={() => {
          editing.current = null
          set(null)
        }}
        onClick={send}
        onKeyUp={send}
        onBlur={send}
      />
      <small>{value == null && draft == null ? '—' : v + '%'}</small>
    </label>
  )
}
export function Volume() {
  const { data, run, can } = useDock()
  return (
    <Level
      title="Volume"
      value={data?.audio.volume}
      disabled={!can('control') || data?.audio.volume == null}
      onSet={(v) => run('volume', v)}
    />
  )
}
export function Quick() {
  const { data, run, can, open } = useDock()
  const muted = data?.audio.muted
  return (
    <div className="quick">
      <button disabled={!can('control') || muted == null} onClick={() => run('mute', !muted)}>
        {muted ? <Volume2 /> : <VolumeX />}
        {muted ? 'Unmute' : 'Mute'}
      </button>
      <button disabled={!can('control')} onClick={() => open('Apps')}>
        <LayoutGrid />
        Apps
      </button>
      <button disabled={!can('control')} onClick={() => run('lock')}>
        <LockKeyhole />
        Lock
      </button>
    </div>
  )
}
export function Media({ compact = false }: { compact?: boolean }) {
  const { data, run, can } = useDock(),
    m = data?.media
  return (
    <div className={'media ' + (compact ? 'mini' : '')}>
      <div className="song">
        {m?.art ? <img src={'data:image/jpeg;base64,' + m.art} alt="" /> : <Music2 />}
        <span>
          {m?.title || 'Nothing playing'}
          <small>{m?.artist || 'Windows media'}</small>
        </span>
        {m?.playing && !compact && (
          <b className="beat" aria-hidden="true">
            <i />
            <i />
            <i />
            <i />
          </b>
        )}
      </div>
      <div className="row transport">
        {(
          [
            ['prev', SkipBack],
            ['play', m?.playing ? Pause : Play],
            ['next', SkipForward],
          ] as const
        ).map(([k, I]) => (
          <button
            key={k}
            className="icon"
            aria-label={
              k === 'play' ? (m?.playing ? 'Pause' : 'Play') : k === 'prev' ? 'Previous' : 'Next'
            }
            disabled={!can('control') || !m}
            onClick={() => run(k)}
          >
            <I />
          </button>
        ))}
      </div>
      {!compact && m && m.duration > 0 && (
        <div className="row times">
          <span>{minutes(m.position)}</span>
          <progress max={m.duration} value={m.position} />
          <span>{minutes(m.duration)}</span>
        </div>
      )}
    </div>
  )
}
export function FocusTimer() {
  const { s, update } = useDock()
  // A session that is over waits for its message to be closed, but the next one can start.
  const running = s.end > Date.now()
  const left = running ? Math.ceil((s.end - Date.now()) / 1000) : s.end ? s.focus * 60 : s.left
  return (
    <div className="timer">
      <strong>{minutes(left)}</strong>
      <div className="row">
        <button
          className="primary"
          onClick={() => update(running ? { end: 0, left } : { end: Date.now() + left * 1000 })}
        >
          {running ? 'Pause' : left === s.focus * 60 ? 'Start' : 'Resume'}
        </button>
        <button onClick={() => update({ end: 0, left: s.focus * 60 })}>Reset</button>
      </div>
    </div>
  )
}
export function Health() {
  const { data, info } = useDock(),
    links = data?.links
  if (!info.device.grants.includes('integrations'))
    return <p>On Windows, select this device → Edit permissions → Connected services.</p>
  return (
    <div className="stack">
      {Object.entries(links?.services || {}).map(([name, d]) => {
        const history = links?.serviceHistory?.[name] || []
        const latest = history[history.length - 1]
        const healthy = history.filter((x) => x === 'up').length
        const failed = history.filter((x) => x === 'down').length
        return (
          <details key={name} className="service">
            <summary className="line">
              <span>{name}</span>
              <b className={latest === 'up' || (!latest && d && d.code < 300) ? 'ok' : 'warn'}>
                {d ? (d.status ? d.status + ' · ' : '') + d.code + ' · ' + d.ms + ' ms' : 'Offline'}
              </b>
            </summary>
            {history.length > 0 && (
              <>
                <div className="checkHistory" aria-hidden="true">
                  {history.map((x, i) => (
                    <i className={x} key={i} />
                  ))}
                </div>
                <small>
                  {healthy} healthy · {history.length - healthy - failed} warnings · {failed} failed
                </small>
                <small>Latest checks · newest on the right</small>
              </>
            )}
          </details>
        )
      })}
      {links?.github ? (
        <>
          <div className="line">
            <b>{links.github.name}</b>
            <small>
              {links.github.stars} stars · {links.github.issues} open
            </small>
          </div>
          {links.github.events.map((e, i) => (
            <small key={i}>{e}</small>
          ))}
        </>
      ) : links?.github === null ? (
        <p>GitHub unavailable.</p>
      ) : null}
      {!Object.keys(links?.services || {}).length && links?.github === undefined && (
        <p>Open Services in the Windows app to add a health check or GitHub repository.</p>
      )}
    </div>
  )
}
const pcStates: Record<string, string> = {
  Renew: 'Renew on Windows',
  Stranger: 'Check on Windows',
}
function PC({ name, pc, here = false }: { name: string; pc: OtherPC; here?: boolean }) {
  const { s, hot } = useDock()
  const on = pc.state === 'Live'
  // The row of this PC names the same part as the alert.
  const temp = pc[hottest(pc, here ? hot : {})] ?? -1
  const warm = here ? hot.cpuTemp || hot.gpuTemp : temp >= s.alert
  const readings: [string, number | undefined, string][] = [
    ['CPU', pc.cpu, '%'],
    ['GPU', pc.gpu, '%'],
    ['RAM', pc.ram, '%'],
    ['Temp', temp < 0 ? undefined : temp, '°C'],
  ]
  return (
    <section className={'pc' + (on ? '' : ' away')} aria-label={name}>
      <div className="line">
        <strong>
          <i className={on ? 'dot' : 'dot off'} />
          <span>{name}</span>
        </strong>
        <small className={on ? '' : 'warn'}>
          {!on
            ? pcStates[pc.state] || pc.state
            : here
              ? 'This PC'
              : Math.floor((pc.uptime || 0) / 3600) +
                'h ' +
                (Math.floor((pc.uptime || 0) / 60) % 60) +
                'm'}
        </small>
      </div>
      {on && (
        <div className="pcReadings">
          {readings.map(([label, value, unit]) => (
            <span key={label} className={unit === '°C' && warm ? 'hot' : ''}>
              <small>{label}</small>
              <b>
                {fmt(value)}
                {value != null && <small>{unit}</small>}
              </b>
            </span>
          ))}
        </div>
      )}
    </section>
  )
}
function PCs() {
  const { data, info, live } = useDock()
  const others = Object.entries(data?.links?.pcs || {})
  const here = { ...data, state: live && data ? 'Live' : 'Offline' } as OtherPC
  return (
    <section className="feature pcs">
      <PC here name={data?.host || 'This PC'} pc={here} />
      {others.map(([name, pc]) => (
        // Without this PC, nobody can say how the others are doing.
        <PC key={name} name={name} pc={live ? pc : { state: 'No data' }} />
      ))}
      {!others.length && (
        <small>
          {info.device.grants.includes('integrations')
            ? 'To see more PCs here, open H.A.L.O. on Windows and choose Other PCs.'
            : 'To see other PCs, select this device on Windows → Edit permissions → Connected services.'}
        </small>
      )}
    </section>
  )
}
export function Dock() {
  const { layout, data, s, go, inspect } = useDock()
  if (s.profile === 'Standby') return null
  return (
    <div className={'dock ' + s.profile}>
      <section className="clockPane">
        {s.profile === 'Focus' ? <FocusTimer /> : <Clock />}
        {s.profile !== 'Focus' && <WeatherLine />}
        <button
          className="net"
          onClick={() => inspect('down')}
          aria-label={
            'Network activity, ' + fmt(data?.down, 1) + ' down, ' + fmt(data?.up, 1) + ' up'
          }
        >
          <span className={(data?.down || 0) >= 1 ? 'busy' : ''}>
            <ArrowDown key={data?.time} />
            {fmt(data?.down, 1)}
          </span>
          <span className={(data?.up || 0) >= 1 ? 'busy' : ''}>
            <ArrowUp key={data?.time} />
            {fmt(data?.up, 1)}
          </span>
          <small>Mbps</small>
        </button>
      </section>
      {s.profile === 'Developer' ? (
        <section className="feature">
          <h3>Services</h3>
          <Health />
        </section>
      ) : s.profile === 'PCs' ? (
        <PCs />
      ) : s.profile === 'Focus' ? (
        <section className="feature">
          <button className="plain" onClick={() => go('Workspace')}>
            {s.tasks.find((t) => !t.done)?.text || 'Add a focus task'}
          </button>
          <Media compact />
        </section>
      ) : (
        <section className="tiles">
          {layout.map((it, i) => (
            <Tile key={it.id} {...it} place={i} onClick={() => inspect(it.id)} />
          ))}
        </section>
      )}
      <Volume />
      <Quick />
    </div>
  )
}
