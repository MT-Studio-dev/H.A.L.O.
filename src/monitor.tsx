import { useEffect, useState } from 'react'
import { fmt, labels, sensorGroups, sensorHelp, units, type Metric } from './model'
import { Halo } from './halo'
import { Box, Spark, useDock } from './ui'
import './monitor.css'

/** Whole numbers are easier to read from a distance. Only a slow network needs more. */
const figure = (id: Metric, value?: number | null) =>
  fmt(value, units[id] === 'Mbps' && (value || 0) < 10 ? 1 : 0)

export function MonitorPage({ metric, waking }: { metric: { id: Metric }; waking: boolean }) {
  const { data: d, s } = useDock()
  const [key, choose] = useState(metric.id)
  // The temperature alert can ask for its chart while the page is open.
  useEffect(() => choose(metric.id), [metric])
  const [sort, by] = useState<'ram' | 'cpu'>('cpu')
  const [range, setRange] = useState(180)
  if (!d) return <p>Waiting for PC data…</p>
  const group = sensorGroups[0].includes(key) ? 0 : 1
  return (
    <div className="columns monitor">
      <div className="stack">
        <section className="box readings" aria-label="Readings">
          <div className="switches">
            <div className="metricGroups" role="group" aria-label="Kind of reading">
              {['Performance', 'Sensors'].map((name, i) => (
                <button
                  key={name}
                  aria-pressed={group === i}
                  onClick={() => choose(sensorGroups[i][0])}
                >
                  {name}
                </button>
              ))}
            </div>
            <button
              aria-label={'Time range, ' + range / 30 + ' min'}
              onClick={() => setRange(range === 180 ? 30 : 180)}
            >
              {range / 30} min
            </button>
          </div>
          <div className={'stats' + (group ? ' few' : '')}>
            {sensorGroups[group].map((id) => (
              <button
                key={id}
                aria-label={labels[id]}
                aria-describedby={'now-' + id}
                aria-pressed={id === key}
                className="stat"
                onClick={() => choose(id)}
              >
                {labels[id]}
                <b id={'now-' + id}>
                  {figure(id, d[id])}
                  {d[id] != null && <span className="statUnit">{units[id]}</span>}
                </b>
              </button>
            ))}
          </div>
          <Plot id={key} range={range} />
        </section>
        <Box
          title="Top processes"
          order={1}
          extra={
            <select
              aria-label="Sort processes"
              value={sort}
              onChange={(e) => by(e.target.value as 'cpu' | 'ram')}
            >
              <option value="cpu">CPU</option>
              <option value="ram">Memory</option>
            </select>
          }
        >
          {[...d.processes]
            .sort((a, b) => b[sort] - a[sort])
            .slice(0, 6)
            .map((p, i) => (
              <div className="line" key={i}>
                <span>{p.name}</span>
                <small>
                  {p.cpu}% · {p.ram} MB
                </small>
              </div>
            ))}
        </Box>
        <Box title="Storage & network" order={3}>
          {d.drives.map((v) => (
            <div key={v.name}>
              <div className="line">
                {v.name}
                <b>
                  {v.used} / {v.total} GB
                </b>
              </div>
              <progress max="100" value={v.load} />
            </div>
          ))}
          <div className="line">
            Read / write
            <b>
              {d.read} / {d.write} MB/s
            </b>
          </div>
          <div className="line">
            Down / up
            <b>
              {d.down} / {d.up} Mbps
            </b>
          </div>
          <div className="line">
            TCP latency<b>{fmt(d.ping, 1)} ms</b>
          </div>
          <div className="line">
            Uptime
            <b>
              {Math.floor(d.uptime / 3600)}h {Math.floor(d.uptime / 60) % 60}m
            </b>
          </div>
        </Box>
      </div>
      <div className="stack">
        <Halo waking={waking} />
        {d.battery != null && (
          <Box
            title="PC battery"
            order={2}
            extra={<strong className="ok">{fmt(d.battery)}%</strong>}
          >
            <progress aria-label="PC battery level" max="100" value={d.battery} />
            <small>
              {d.plugged
                ? 'Connected to power'
                : d.plugged === false
                  ? 'On battery'
                  : 'Power source unknown'}
              {d.plugged === false && d.batteryMinutes != null
                ? ' · About ' +
                  Math.floor(d.batteryMinutes / 60) +
                  'h ' +
                  (d.batteryMinutes % 60) +
                  'm remaining'
                : ''}
            </small>
          </Box>
        )}
        <Box title="Hardware" order={4}>
          <div className="line">
            Memory available<b>{d.ramFree} GB</b>
          </div>
          <h4>{d.gpuName || 'Graphics'}</h4>
          <div className="line">
            Graphics clock<b>{fmt(d.gpuClock)} MHz</b>
          </div>
          <div className="line">
            VRAM
            <b>
              {fmt(d.vram)} / {fmt(d.vramTotal)} MB
            </b>
          </div>
          <div className="line">
            GPU fan<b>{d.gpuFan == null ? 'Unavailable' : fmt(d.gpuFan) + '%'}</b>
          </div>
          {d.fans?.map((f, i) => (
            <div className="line" key={i}>
              {f.name}
              <b>{f.rpm} rpm</b>
            </div>
          ))}
          <small>Alert at {s.alert} °C. A dash means no sensor data.</small>
        </Box>
      </div>
    </div>
  )
}
/** The chosen reading over the last minutes. */
function Plot({ id, range }: { id: Metric; range: number }) {
  const { data, history } = useDock()
  const d = data!
  const last = history.at(-1)?.time || 0
  const points = history.slice(-range).filter((p) => p.time >= last - range * 2000)
  const nums = points.map((p) => p[id]).filter((n): n is number => n != null && Number.isFinite(n))
  const average = nums.reduce((sum, n) => sum + n, 0) / nums.length
  const seconds = Math.max(0, Math.round((last - (points[0]?.time || last)) / 1000))
  const source =
    id === 'fanRpm'
      ? d.fanRpm != null && ['Fastest reported fan', d.fanSource].filter(Boolean).join(' · ')
      : id === 'cpuTemp'
        ? d.cpuTempSource
        : id === 'fps'
          ? [d.fpsApp, d.fpsSource].filter(Boolean).join(' · ')
          : ''
  return (
    <div className="plot">
      <div className="line">
        <strong>{labels[id]}</strong>
        <small>
          {nums.length > 0 &&
            'low ' +
              figure(id, Math.min(...nums)) +
              ' · avg ' +
              figure(id, average) +
              ' · peak ' +
              figure(id, Math.max(...nums)) +
              ' ' +
              units[id]}
        </small>
      </div>
      {d[id] == null && !nums.length ? (
        <small className="sensorHelp">
          {sensorHelp[id] || 'Waiting for the PC to report this reading.'}
        </small>
      ) : (
        <div className="chart" key={id}>
          <Spark id={id} full limit={range} />
        </div>
      )}
      <div className={'foot' + (source ? ' source' : '')}>
        <small>{seconds < 90 ? seconds + ' s' : Math.round(seconds / 60) + ' min'} ago</small>
        <small>{source}</small>
        <small>now</small>
      </div>
    </div>
  )
}
