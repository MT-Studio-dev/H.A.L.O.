import { useLayoutEffect, useRef } from 'react'
import { fmt } from './model'

export const calm = matchMedia('(prefers-reduced-motion: reduce)')
/** Whether a change has to show at once, see `moving` in main.tsx. */
export const still = () => !!document.querySelector('[data-motion="off"]')

/** A whole number that counts to its new value. It writes its own text, so React renders nothing. */
export function Count({ value }: { value?: number | null }) {
  const place = useRef<HTMLSpanElement>(null)
  const shown = useRef<number | null>(null)
  useLayoutEffect(() => {
    const from = shown.current,
      to = value ?? null
    const show = (v: number | null) => {
      shown.current = v
      const text = fmt(v)
      if (place.current!.textContent !== text) place.current!.textContent = text
    }
    if (from === null || to === null || from === to || still()) {
      show(to)
      return
    }
    // Seven steps look the same as one for each frame, and they are much less work.
    const began = performance.now()
    const timer = setInterval(() => {
      const part = Math.min(1, (performance.now() - began) / 450)
      show(part < 1 ? from + (to - from) * (1 - (1 - part) ** 3) : to)
      if (part === 1) clearInterval(timer)
    }, 65)
    return () => clearInterval(timer)
  }, [value])
  return <span ref={place} />
}

/** The digits of a clock. Only one that changes is a new element, and that one turns over. */
export function Digits({ text }: { text: string }) {
  return (
    <span>
      {Array.from(text, (digit, i) => (
        <i className="turn" key={i + digit}>
          {digit}
        </i>
      ))}
    </span>
  )
}

/** The trend line glides on to a new reading, and the dot at its end keeps to it. `last` is the time
    of the reading before, `tail` has the heights of both in percent. */
export function useGlide(
  on: boolean,
  start: number,
  end: number,
  last: number | undefined,
  tail: number[],
) {
  const line = useRef<SVGSVGElement>(null)
  const tip = useRef<HTMLElement>(null)
  const before = useRef<{ start: number; end: number } | null>(null)
  useLayoutEffect(() => {
    const old = before.current
    before.current = { start, end }
    const pause = old ? end - old.end : 0
    // Only from one reading to the next. Not after a gap or another range, and not when several
    // come together after an interruption, because the dot would leave the line.
    if (!on || !old || old.end !== last || pause <= 0 || pause > 6000) return
    if (start < old.start || still()) return
    const span = old.end - old.start
    if (span <= 0 || start - old.start > 6000) return
    const from =
      'translateX(' + ((start - old.start) / span) * 100 + '%) scaleX(' + (end - start) / span + ')'
    const glides = [line.current?.animate([{ transform: from }, { transform: 'none' }], pause)]
    if (tail.length === 2)
      glides.push(
        tip.current?.animate(
          tail.map((y) => ({ transform: 'translateY(' + y + '%)' })),
          pause,
        ),
      )
    return () => {
      for (const glide of glides) {
        if (!glide) continue
        glide.cancel()
        // Otherwise Safari keeps every single one in memory.
        glide.effect = null
      }
    }
  }, [on, start, end])
  return [line, tip] as const
}
