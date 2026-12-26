import { useEffect, useLayoutEffect, useRef } from 'react'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { fmt, hottest, labels, type Data, type Metric } from './model'
import { still } from './motion'
import { useDock } from './ui'

// Radius and width of the rings. The box is 210 x 210 with its centre at 0, 0.
const rings = [
  [73, 11],
  [58.5, 8],
  [47, 5],
]
const circle = Math.PI * 2
const limit = (part: number) => Math.max(0, Math.min(1, part))
const soft = (part: number) => part * part * (3 - 2 * part)
const quick = (part: number) => 1 - (1 - part) ** 3

/** The ends are round, so the line of a full ring is shorter. At 0 % a bead marks the start. */
function dash(i: number, load: number) {
  const [radius, width] = rings[i]
  return ((circle * radius - width) * limit(load / 100)).toFixed(1) + ' 999'
}
const marks = (threads: number) => threads * Math.max(1, Math.round(56 / threads))
/** 48 to 64 marks for any number of threads. Between two threads their length glides. */
function threadPath(load: number[]) {
  const count = marks(load.length)
  let path = ''
  for (let i = 0; i < count; i++) {
    const at = (i * load.length) / count,
      thread = Math.floor(at),
      part = soft(at - thread)
    const value = load[thread] * (1 - part) + load[(thread + 1) % load.length] * part
    const x = Math.sin((i / count) * circle),
      y = -Math.cos((i / count) * circle)
    for (const [command, r] of [
      ['M', 83.5],
      ['L', 85 + value * 0.12],
    ] as const)
      path += command + (x * r).toFixed(1) + ' ' + (y * r).toFixed(1)
  }
  return path
}

/** What the ring stands for. The percentages are in the readings, so this says the rest. Always
    with the same number of digits, so that the units stay where they are. */
function fact(id: Metric, d: Data): [string, string, string?] {
  if (id === 'cpu')
    return d.cpuClock == null
      ? [fmt(d.cores.length), 'threads']
      : [(d.cpuClock / 1000).toFixed(1), 'GHz']
  if (id === 'gpu')
    return d.gpuPower == null && d.gpuClock != null
      ? [(d.gpuClock / 1000).toFixed(1), 'GHz']
      : [fmt(d.gpuPower), 'W']
  if (id === 'ram')
    return [
      (d.ramTotal - d.ramFree).toFixed(d.ramTotal < 100 ? 1 : 0),
      'GB',
      ' of ' + fmt(d.ramTotal),
    ]
  const drive = d.drives[0]
  return drive ? [fmt(drive.used), 'GB', ' of ' + fmt(drive.total)] : [fmt(d.disk), '%']
}

/** The logo as an instrument: rings for the load, marks for the threads, and a satellite that
    the CPU drives. */
export function Halo({ waking }: { waking: boolean }) {
  const { data, history, s, hot } = useDock()
  const d = data!
  // A graphics chip can fall silent between two readings. Its ring stays.
  const known = (id: Metric) => d[id] != null || history.some((p) => p[id] != null)
  const shown = (['cpu', 'gpu', 'ram', 'disk'] as const).filter(known).slice(0, 3)
  const heat = known('cpuTemp') || known('gpuTemp')
  const part = hottest(d, hot),
    temp = d[part]
  const middle = heat
    ? [temp == null ? '—' : fmt(temp) + '°', part === 'cpuTemp' && known(part) ? 'CPU' : 'GPU']
    : [fmt(d.cpu), '% CPU']

  // A reading sends the satellite on until the next one: 20 seconds for a turn when the CPU
  // idles, 4 at full load. A busy PC may be a little late. Without it, the satellite stops.
  const satellite = useRef<HTMLElement>(null)
  const angle = useRef(0)
  useEffect(() => {
    if (still()) return
    angle.current += (18 + 0.72 * (d.cpu || 0)) * s.refresh
    satellite.current!.style.transform = 'rotate(' + angle.current + 'deg)'
  }, [d.time])

  const box = useRef<SVGSVGElement>(null)
  const now = useRef<{ load: number[]; threads: number[] } | null>(null)
  useLayoutEffect(() => {
    const entering = !now.current
    const from = now.current || { load: [0, 0, 0], threads: d.cores.map(() => 0) }
    const load = shown.map((id) => d[id] || 0)
    const arcs = box.current!.querySelectorAll('.load')
    const began = performance.now(),
      end = waking ? 1390 : entering ? 1080 : 800
    let frame = 0,
      drawn = -99
    const step = () => {
      const time = still() ? Infinity : performance.now() - began
      // Half the frames are enough for the small way from one reading to the next.
      if (!waking && !entering && time < end && time - drawn < 30) {
        frame = requestAnimationFrame(step)
        return
      }
      drawn = time
      const at = (a: number, b: number, wait: number) => {
        const t = time - wait
        // The PC came back: like the needles of a car, everything runs up to full and settles.
        if (waking)
          return t < 420
            ? a + (100 - a) * quick(limit(t / 420))
            : 100 + (b - 100) * soft(limit((t - 500) / 750))
        return a + (b - a) * (entering ? quick(limit(t / 900)) : soft(limit(time / 800)))
      }
      now.current = {
        load: load.map((v, i) => at(from.load[i] || 0, v, i * (waking ? 70 : 90))),
        // A reading runs clockwise around the marks.
        threads: d.cores.map((v, i) => {
          const old = from.threads[i] || 0
          if (waking) return at(old, v, 0)
          return old + (v - old) * soft(limit((time - (i / d.cores.length) * 350) / 450))
        }),
      }
      arcs.forEach((arc, i) => arc.setAttribute('stroke-dasharray', dash(i, now.current!.load[i])))
      box.current!.querySelector('.threads')!.setAttribute('d', threadPath(now.current.threads))
      if (time < end) frame = requestAnimationFrame(step)
    }
    step()
    return () => cancelAnimationFrame(frame)
  }, [d.time, waking, shown.join()])

  return (
    <section className={'box live' + (hot[part] ? ' hot' : '')} aria-label="Live">
      <div className="rings">
        <svg
          ref={box}
          viewBox="-105 -105 210 210"
          role="img"
          aria-label={
            shown.map((id) => labels[id] + ' ' + fmt(d[id]) + ' %').join(', ') +
            (temp == null ? '' : ', hottest ' + middle[1] + ' ' + fmt(temp) + ' °C')
          }
        >
          <circle className="path" r="101" />
          <path
            className="threads"
            style={{ strokeWidth: Math.min(2.4, ((circle * 83.5) / marks(d.cores.length)) * 0.36) }}
          />
          {shown.map((id, i) => (
            <g key={id} className={'ring' + i}>
              <circle r={rings[i][0]} />
              <circle
                className="load"
                r={rings[i][0]}
                style={{ strokeWidth: rings[i][1] }}
                transform={
                  'rotate(' + (-90 + ((rings[i][1] / 2 / rings[i][0]) * 360) / circle) + ')'
                }
              />
            </g>
          ))}
          <circle className="core" r="38" />
          <text
            x={heat ? 3.5 : 0}
            y="7"
            // 100 degrees have to fit into the disc as well.
            style={{ fontSize: middle[0].length > 3 ? 31 : undefined }}
          >
            {middle[0]}
          </text>
          <text className="who" y="24">
            {middle[1]}
          </text>
        </svg>
        <i ref={satellite} style={{ transitionDuration: s.refresh + 1 + 's' }} />
      </div>
      <div className="legend">
        {shown.map((id, i) => {
          const [value, unit, of] = fact(id, d)
          return (
            <div key={id} className={'ring' + i}>
              <i style={{ height: rings[i][1] }} />
              <span>{labels[id]}</span>
              <b>
                {value}
                <small>
                  {unit}
                  <span>{of}</span>
                </small>
              </b>
            </div>
          )
        })}
        {(['down', 'up'] as const).map((id) => {
          return (
            <div key={id} className={id} aria-hidden="true">
              {id === 'down' ? <ArrowDown /> : <ArrowUp />}
              <span className="flow">{(d[id] || 0) >= 1 && <i key={d.time} />}</span>
            </div>
          )
        })}
      </div>
    </section>
  )
}
