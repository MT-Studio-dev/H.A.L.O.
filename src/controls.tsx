import { useEffect, useState } from 'react'
import {
  AppWindow,
  Camera,
  Clipboard,
  Download,
  FileUp,
  Mic,
  MicOff,
  Moon,
  Power,
  RefreshCw,
  Trash2,
  Zap,
} from 'lucide-react'
import { API, fmt, labels, message, profiles, request, type Metric, type Macro } from './model'
import { Box, Media, Volume, Quick, Spark, useDock } from './ui'

export function MonitorPage({ metric }: { metric: Metric }) {
  const { data: d, history, s } = useDock()
  const [key, choose] = useState<Metric>(metric)
  const [sort, by] = useState<'ram' | 'cpu'>('cpu')
  const [range, setRange] = useState(180)
  if (!d) return <p>Waiting for PC data…</p>
  const values = history.slice(-range),
    last = values.at(-1)?.time || 0
  const nums = values.map((p) => p[key]).filter((n): n is number => n != null)
  const unit = ['down', 'up'].includes(key)
    ? ' Mbps'
    : key.endsWith('Temp')
      ? ' °C'
      : key === 'fps'
        ? ' fps'
        : '%'
  return (
    <div className="columns">
      <Box
        title="Performance"
        extra={
          <select aria-label="History length" value={range} onChange={(e) => setRange(+e.target.value)}>
            <option value={30}>1 minute</option>
            <option value={180}>6 minutes</option>
          </select>
        }
      >
        <div className="grid3">
          {Object.entries(labels).map(([id, label]) => (
            <button
              key={id}
              aria-pressed={id === key}
              className="stat"
              onClick={() => choose(id as Metric)}
            >
              {label}
              <b>
                {fmt(d[id as Metric], 1)}
                {d[id as Metric] != null &&
                  (id.includes('Temp') ? '°' : ['down', 'up', 'fps'].includes(id) ? '' : '%')}
              </b>
            </button>
          ))}
        </div>
        <div className="line">
          <strong>{labels[key]}</strong>
          <small>
            {nums.length
              ? fmt(Math.min(...nums), 1) + ' – ' + fmt(Math.max(...nums), 1) + unit
              : 'Sensor unavailable'}
          </small>
        </div>
        <div className="chart">
          <Spark id={key} full limit={range} />
        </div>
        <div className="line">
          <small>{Math.round((last - values[0]?.time) / 1000) || 0}s ago</small>
          <small>Latest sample</small>
        </div>
      </Box>
      <Box title="Hardware">
        <div className="line">
          CPU · {d.cores.length} threads <b>{fmt(d.cpuClock)} MHz</b>
        </div>
        <div className="threads">
          {d.cores.map((v, i) => (
            <span key={i} title={'Thread ' + (i + 1)}>
              {fmt(v)}%<progress value={v} max="100" />
            </span>
          ))}
        </div>
        <div className="line">
          RAM in use
          <b>
            {fmt(d.ramTotal - d.ramFree, 1)} / {d.ramTotal} GB
          </b>
        </div>
        <div className="line">
          Available<b>{d.ramFree} GB</b>
        </div>
        <div className="line">
          CPU temperature<b>{fmt(d.cpuTemp)} °C</b>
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
          GPU temperature<b>{fmt(d.gpuTemp)} °C</b>
        </div>
        <div className="line">
          GPU fan<b>{fmt(d.gpuFan)}%</b>
        </div>
        {d.fans?.map((f, i) => (
          <div className="line" key={i}>
            {f.name}
            <b>{f.rpm} rpm</b>
          </div>
        ))}
        <small>Alert at {s.alert} °C. A dash means no sensor data.</small>
      </Box>
      <Box title="Storage & network">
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
      <Box
        title="Top processes"
        extra={
          <select
            aria-label="Sort processes"
            value={sort}
            onChange={(e) => by(e.target.value as 'cpu' | 'ram')}
          >
            <option value="cpu">CPU</option>
            <option value="ram">RAM</option>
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
    </div>
  )
}
export function Apps() {
  const { s, run, info, can, open, update } = useDock()
  const pins = s.shortcuts || info.apps
  return (
    <div className="stack">
      <div className="grid2">
        {pins
          .filter((n) => info.apps.includes(n))
          .map((app) => (
            <button
              key={app}
              disabled={!can('control')}
              onClick={async () => {
                if (await run('launch', app)) open(null)
              }}
            >
              <AppWindow />
              {app}
            </button>
          ))}
      </div>
      <details>
        <summary>Customize shortcuts</summary>
        {info.apps.map((n) => (
          <label className="check" key={n}>
            <input
              type="checkbox"
              checked={pins.includes(n)}
              onChange={() =>
                update({ shortcuts: pins.includes(n) ? pins.filter((p) => p !== n) : [...pins, n] })
              }
            />
            {n}
          </label>
        ))}
        <p>Add other approved .exe paths in config.json on your PC.</p>
      </details>
    </div>
  )
}
export function Macros() {
  const { info, s, update, notice } = useDock()
  const [name, setName] = useState(''),
    [steps, setSteps] = useState<number[]>([]),
    [profile, choose] = useState(s.profile)
  const options = [
    ...info.apps.map((a) => ({ label: 'Open ' + a, key: 'launch', value: a })),
    ...Object.entries(info.outputs).map(([id, n]) => ({
      label: 'Output · ' + n,
      key: 'output',
      value: id,
    })),
    ...[20, 40, 60, 80].map((n) => ({ label: 'Volume ' + n + '%', key: 'volume', value: n })),
    { label: 'Mute', key: 'mute', value: true },
    { label: 'Unmute', key: 'mute', value: false },
  ]
  function save() {
    if (!name.trim() || !steps.length) return
    const macro = {
      name: name.trim(),
      steps: steps.map((i) => ({ key: options[i].key, value: options[i].value })),
      profile,
    }
    update({ macros: [...s.macros, macro] })
    setSteps([])
    setName('')
    notice('Macro saved')
  }
  return (
    <div className="stack">
      {s.macros.map((m, i) => (
        <div className="line" key={i}>
          {m.name} · {m.steps.length} actions
          <button
            aria-label={'Delete ' + m.name}
            className="icon"
            onClick={() => update({ macros: s.macros.filter((_, j) => j !== i) })}
          >
            <Trash2 />
          </button>
        </div>
      ))}
      <label>
        Macro name
        <input
          maxLength={28}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Gaming mode"
        />
      </label>
      {steps.map((n, i) => (
        <div className="line" key={i}>
          {i + 1}. {options[n].label}
          <button
            className="icon"
            aria-label="Remove step"
            onClick={() => setSteps(steps.filter((_, j) => j !== i))}
          >
            <Trash2 />
          </button>
        </div>
      ))}
      <label>
        Add action
        <select
          value=""
          disabled={steps.length >= 8}
          onChange={(e) => setSteps([...steps, +e.target.value])}
        >
          <option value="" disabled>
            Choose an action
          </option>
          {options.map((o, i) => (
            <option key={i} value={i}>
              {o.label}
            </option>
          ))}
        </select>
      </label>
      <label>
        Finish on
        <select value={profile} onChange={(e) => choose(e.target.value as typeof profile)}>
          {profiles.map((p) => (
            <option key={p}>{p}</option>
          ))}
        </select>
      </label>
      <button disabled={!steps.length || !name.trim()} className="primary" onClick={save}>
        Save macro
      </button>
    </div>
  )
}
export function Control() {
  const { s, data, run, info, can, open, select, ask, notice } = useDock()
  const power = async (key: string) => {
    try {
      const { nonce } = await request<{ nonce: string }>('/prepare/' + key, {})
      ask(
        key === 'shutdown' ? 'Shut down' : key[0].toUpperCase() + key.slice(1),
        () => run(key, null, nonce),
        'Save your work first. This will disconnect ' + data?.host + '. Confirm within 20 seconds.',
      )
    } catch (e) {
      notice(message(e))
    }
  }
  async function macro(m: Macro) {
    for (const step of m.steps) if (!(await run(step.key, step.value))) return
    select(m.profile)
    notice(m.name + ' complete')
  }
  return (
    <div className="columns">
      <Box title="Audio & display">
        <Volume />
        <Quick />
        <button
          disabled={!can('control') || data?.audio.mic == null}
          onClick={() => run('mic', !data?.audio.mic)}
        >
          {data?.audio.mic ? <Mic /> : <MicOff />}
          {data?.audio.mic ? 'Unmute' : 'Mute'} mic
        </button>
        <label>
          Audio output
          <select
            value={data?.audio.output || ''}
            disabled={!can('control') || !Object.keys(info.outputs).length}
            onChange={(e) => run('output', e.target.value)}
          >
            <option value="" disabled>
              Select device
            </option>
            {Object.entries(info.outputs).map(([v, n]) => (
              <option key={v} value={v}>
                {n}
              </option>
            ))}
          </select>
        </label>
        <small>Monitor brightness · supported displays</small>
        <div className="row equal">
          {[25, 50, 75, 100].map((n) => (
            <button key={n} disabled={!can('control')} onClick={() => run('brightness', n)}>
              {n}%
            </button>
          ))}
        </div>
        {!info.device.grants.includes('control') && (
          <small>Pair with PC controls to enable these buttons.</small>
        )}
      </Box>
      <Box title="Now playing">
        <Media />
      </Box>
      <Box
        title="Macros"
        extra={
          <button disabled={!can('control')} onClick={() => open('Macros')}>
            Edit
          </button>
        }
      >
        {s.macros.map((m, i) => (
          <button key={i} disabled={!can('control')} onClick={() => macro(m)}>
            <Zap />
            {m.name}
          </button>
        ))}
        {!s.macros.length && <p>Group app launches, volume and output changes under a single button.</p>}
      </Box>
      <Box title="Sharing">
        <button disabled={!can('share')} onClick={() => open('Sharing')}>
          <Clipboard />
          Files, clipboard & screenshots
        </button>
        {!info.device.grants.includes('share') && (
          <p>Enable sharing on the PC when creating a new pairing code.</p>
        )}
      </Box>
      <Box title="Power">
        <div className="row equal">
          {(
            [
              ['sleep', 'Sleep', Moon],
              ['restart', 'Restart', RefreshCw],
              ['shutdown', 'Shut down', Power],
            ] as const
          ).map(([k, l, I]) => (
            <button className="vertical" key={k} onClick={() => power(k)} disabled={!can('power')}>
              <I />
              {l}
            </button>
          ))}
        </div>
        <small>
          {info.device.grants.includes('power')
            ? 'Confirmation required for each action.'
            : 'Power access is off for this device.'}
        </small>
        {info.wake.map((n) => (
          <button key={n} disabled={!can('integrations')} onClick={() => run('wake', n)}>
            Wake {n}
          </button>
        ))}
      </Box>
      {info.obs && (
        <Box title="OBS Studio">
          {(['record', 'stream'] as const).map((k) => {
            const current = data?.links?.obs?.[k === 'record' ? 'recording' : 'streaming']
            const text = (current ? 'Stop ' : 'Start ') + (k === 'record' ? 'recording' : 'streaming')
            return (
              <button
                key={k}
                disabled={!can('integrations') || current == null}
                onClick={() =>
                  ask(
                    text,
                    () => run('obs', k + (current ? 'Stop' : 'Start')),
                    'Confirm on ' + data?.host + ' in OBS Studio.',
                  )
                }
              >
                {text}
              </button>
            )
          })}
          {!data?.links?.obs && <small>Waiting for OBS WebSocket.</small>}
        </Box>
      )}
    </div>
  )
}
export function Sharing() {
  const { can, notice, ask } = useDock()
  const [clip, setClip] = useState(''),
    [files, setFiles] = useState<string[]>([]),
    [shot, setShot] = useState(''),
    [busy, setBusy] = useState(false)
  const disabled = !can('share') || busy
  useEffect(
    () => () => {
      if (shot) URL.revokeObjectURL(shot)
    },
    [shot],
  )
  async function send(fn: () => Promise<void>) {
    setBusy(true)
    try {
      await fn()
    } catch (e) {
      notice(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="stack">
      <label>
        Shared text
        <textarea
          value={clip}
          maxLength={20000}
          onChange={(e) => setClip(e.target.value)}
          placeholder="Paste text here"
        />
      </label>
      <div className="grid2">
        <button
          disabled={disabled}
          onClick={() =>
            ask(
              'Read PC clipboard',
              () =>
                send(async () => {
                  const d = await request<{ text: string }>('/clipboard', {})
                  setClip(d.text)
                }),
              'PC clipboard text will appear on this phone.',
            )
          }
        >
          Read from PC
        </button>
        <button
          disabled={disabled || !clip}
          onClick={() =>
            ask('Replace PC clipboard', () =>
              send(async () => {
                await request('/clipboard', { value: clip })
                notice('Sent to PC')
              }),
            )
          }
        >
          Send to PC
        </button>
      </div>
      {clip && (
        <button
          onClick={() =>
            send(async () => {
              await navigator.clipboard.writeText(clip)
              notice('Copied')
            })
          }
        >
          Copy to this device
        </button>
      )}
      <button
        disabled={disabled}
        onClick={() =>
          ask(
            'Capture PC screen',
            () => send(async () => setShot(URL.createObjectURL(await request<Blob>('/capture', {})))),
            'This will capture all connected displays.',
          )
        }
      >
        <Camera />
        Take screenshot
      </button>
      {shot && (
        <>
          <img alt="PC screenshot" src={shot} />
          <a className="link" download="HALO-screen.jpg" href={shot}>
            Save screenshot
          </a>
        </>
      )}
      <label>
        <FileUp /> Send to PC Inbox · up to 32 MB
        <input
          type="file"
          disabled={disabled}
          onChange={(e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (!file) return
            if (file.size > 32 * 1024 * 1024) return notice('Choose a file up to 32 MB')
            send(async () => {
              await request('/upload', undefined, file)
              notice('File delivered to Inbox')
            })
          }}
        />
      </label>
      <button
        disabled={disabled}
        onClick={() =>
          send(async () => {
            const f = await request<string[]>('/files')
            setFiles(f)
            if (!f.length) notice('PC Outbox is empty')
          })
        }
      >
        <Download />
        List PC Outbox
      </button>
      {!disabled &&
        files.map((f) => (
          <a className="link" key={f} download href={API + '/download?name=' + encodeURIComponent(f)}>
            {f}
          </a>
        ))}
    </div>
  )
}
