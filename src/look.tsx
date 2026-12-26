import { useEffect, useState } from 'react'
import { Undo2 } from 'lucide-react'
import {
  defaults,
  measures,
  message,
  profiles,
  request,
  themes,
  type Macro,
  type Save,
  type Settings,
} from './model'
import { useDock } from './ui'

const anyOf = (list: readonly unknown[]) => (v: unknown) => list.includes(v)
const flag = (v: unknown) => typeof v === 'boolean'
const text = (v: unknown, max: number) => typeof v === 'string' && v.length <= max
const time = (v: unknown) => typeof v === 'string' && /^([01]\d|2[0-3]):[0-5]\d$/.test(v)
const theme = anyOf(Object.keys(themes))
const widgets = (v: any) =>
  Array.isArray(v) &&
  v.length > 0 &&
  v.every((w) => anyOf(measures)(w?.id) && flag(w.wide)) &&
  new Set(v.map((w) => w.id)).size === v.length &&
  v.reduce((n, w) => n + (w.wide ? 2 : 1), 0) <= 4
const macro = (v: any) =>
  text(v?.name, 28) &&
  anyOf(profiles)(v.profile) &&
  Array.isArray(v.steps) &&
  v.steps.length <= 8 &&
  // Only what the macro editor offers. A copied macro must not do anything else.
  v.steps.every(
    (step: any) =>
      anyOf(['launch', 'output', 'volume', 'mute'])(step?.key) &&
      ['string', 'number', 'boolean'].includes(typeof step.value),
  )

// How a display looks, with a check for each part. Tasks, places, the wallpaper and links
// to other PCs are personal, so they never leave the phone. The profile is just what
// happens to be open.
const parts = {
  theme,
  night: theme,
  automatic: flag,
  from: time,
  to: time,
  accent: (v: unknown) => typeof v === 'string' && /^(#[0-9a-f]{6})?$/i.test(v),
  layouts: (v: any) => !!v && typeof v === 'object' && Object.values(v).every(widgets),
  hour24: flag,
  awake: flag,
  idle: anyOf([0, 1, 5, 10, 30]),
  shift: flag,
  motion: flag,
  refresh: anyOf([2, 4, 6, 10]),
  alert: (v: any) => Number.isInteger(v) && v >= 50 && v <= 105,
  showWeather: flag,
  fahrenheit: flag,
  macros: (v: any) => Array.isArray(v) && v.length <= 40 && v.every(macro),
  shortcuts: (v: any) => v === null || (Array.isArray(v) && v.every((app) => text(app, 256))),
} satisfies Partial<Record<keyof Settings, (v: any) => boolean>>
type Part = keyof typeof parts
type Look = Partial<Pick<Settings, Part>>
type Saved = { own: boolean; name: string; saved: number; look: unknown }

const names = Object.keys(parts) as Part[]
const lookOf = (s: Settings): Look => Object.fromEntries(names.map((k) => [k, s[k]]))
const plain = JSON.stringify(lookOf(defaults))
/** Take over only what this version knows. One damaged part does not spoil the rest. */
function readLook(raw: unknown): Look {
  const look = (raw || {}) as Record<Part, unknown>
  return Object.fromEntries(names.filter((k) => parts[k](look[k])).map((k) => [k, look[k]]))
}
/** These follow the phone and the version, so a display that differs only here is not customized. */
const { hour24, awake } = defaults
const customized = (saved: Saved) =>
  JSON.stringify(lookOf({ ...defaults, ...readLook(saved.look), hour24, awake })) !== plain

/** Keep this display's look on the PC. Bring it back when the phone has lost it. */
export function useSavedLook(
  s: Settings,
  update: Save,
  live: boolean,
  standing: boolean,
  offer: () => void,
) {
  const look = JSON.stringify(lookOf(s))
  // Nobody has changed this phone yet. It may be new, or have lost its storage.
  const fresh = !s.kept && look === plain
  // The question must not cover the standby clock.
  const later = fresh && standing
  useEffect(() => {
    if (!live || later) return
    if (s.kept) {
      const save = () => request('/layout', JSON.parse(look)).catch(() => {})
      const timer = setTimeout(save, 2000)
      return () => clearTimeout(timer)
    }
    // Until the PC has answered, nothing may replace what it keeps for this phone.
    const asking = new AbortController()
    request<Saved[]>('/layouts', undefined, undefined, asking.signal).then(
      (list) => {
        const own = list.find((saved) => saved.own)
        if (!own && fresh && list.some(customized)) offer()
        update({ ...readLook(own?.look), kept: true })
      },
      () => {},
    )
    return () => asking.abort()
  }, [look, live, s.kept, later])
}

// The way back stays open until the page is closed, because the result shows on the dock.
let before: { from: string; look: Look; taken: string; copied: Macro[] } | undefined
/** Compared by content, because a change on another page replaces all of these objects. */
const without = (macros: Macro[], known: Macro[]) =>
  macros.filter((m) => !JSON.stringify(known).includes(JSON.stringify(m)))

export function Looks() {
  const { s, update, live, open, go } = useDock()
  const [list, show] = useState<Saved[]>()
  const [error, warn] = useState('')
  const [copied, copy] = useState(false)
  useEffect(() => {
    if (!live || list) return
    warn('')
    request<Saved[]>('/layouts').then(
      (all) => show(all.filter((saved) => !saved.own && customized(saved))),
      (e) => warn(message(e)),
    )
  }, [live])
  const undo = before && (
    <button
      onClick={() => {
        // Macros that were made since then stay. They exist nowhere else.
        const made = without(s.macros, before!.copied)
        update({ ...before!.look, macros: [...before!.look.macros!, ...made] })
        before = undefined
        copy(false)
      }}
    >
      <Undo2 />
      Back to my earlier layout
    </button>
  )
  if (copied)
    return (
      <div className="stack">
        <p>This display now looks like {before?.from}. Later changes stay separate.</p>
        <button className="primary" autoFocus onClick={() => go('Dock')}>
          Show the dock
        </button>
        {undo}
        <small>
          You can also go back later, under Settings → Dashboard → Copy from another display.
        </small>
      </div>
    )
  return (
    <div className="stack">
      <p>Take over the theme, widgets, macros and display settings of another display.</p>
      {undo}
      {list?.map((saved, i) => {
        const look = { ...defaults, ...readLook(saved.look) }
        return (
          <button
            className="option"
            key={i}
            onClick={() => {
              const now = lookOf(s),
                next = readLook(saved.look)
              // Trying one after another still leads back to the own one. After a change it is
              // this one, together with the macros that it lost.
              const trying = before?.taken === JSON.stringify(now)
              const own = before?.look.macros || []
              const macros = [...own, ...without(s.macros, own)]
              before = {
                from: saved.name,
                look: trying ? before!.look : { ...now, macros },
                taken: JSON.stringify({ ...now, ...next }),
                copied: next.macros || s.macros,
              }
              copy(true)
              update(next)
            }}
          >
            <i
              className="swatch"
              style={{ background: themes[look.theme][0], color: themes[look.theme][1] }}
            />
            <span>
              {saved.name}
              <small>
                {look.theme} ·{' '}
                {new Date(saved.saved).toLocaleDateString('en-GB', {
                  day: 'numeric',
                  month: 'short',
                })}
              </small>
            </span>
          </button>
        )
      })}
      {list && !list.length && <small>No other display has changed its layout yet.</small>}
      {!list && <small role="status">{error || 'Asking the PC…'}</small>}
      {!!list?.length && (
        <>
          <button onClick={() => open(null)}>Keep the current layout</button>
          <small>Tasks, wallpaper and weather location stay on the phone they belong to.</small>
        </>
      )}
    </div>
  )
}
