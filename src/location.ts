import { useEffect, useRef, useState } from 'react'
import type { Place, Save, Settings } from './model'

const interval = 15 * 60_000

// Retain only a rounded position in memory. A new pairing needs its own opt-in.
export function usePhonePlace(
  device: string | undefined,
  live: boolean,
  s: Settings,
  update: Save,
) {
  const [location, setLocation] = useState<Place | null>(null)
  const [issue, warn] = useState('')
  const [locating, busy] = useState(false)
  const pending = useRef(false)
  const ticket = useRef(0)
  const lastCheck = useRef(0)
  const enabled = !!device && s.weatherLocationFor === device
  const save = useRef(update)
  save.current = update

  function reset() {
    ticket.current++
    pending.current = false
    lastCheck.current = 0
    busy(false)
    warn('')
    setLocation(null)
  }
  function stop() {
    reset()
    save.current({ weatherLocationFor: '' })
  }

  function locate() {
    if (!device || !live || document.hidden || pending.current) return
    const id = ++ticket.current
    pending.current = true
    lastCheck.current = Date.now()
    busy(true)
    warn('')
    function finish() {
      if (ticket.current !== id) return false
      pending.current = false
      busy(false)
      return true
    }
    function fail(text: string, denied = false) {
      if (!finish()) return
      setLocation(null)
      warn(text)
      if (denied) save.current({ weatherLocationFor: '' })
    }
    if (!window.isSecureContext || !navigator.geolocation) {
      fail('Location needs a trusted HTTPS connection and a supported browser.', true)
      return
    }
    try {
      navigator.geolocation.getCurrentPosition(
        ({ coords }) => {
          if (!Number.isFinite(coords.latitude) || !Number.isFinite(coords.longitude)) {
            fail('Location is unavailable. Please try again.')
            return
          }
          if (!finish() || document.hidden) return
          setLocation({
            name: 'Near me',
            region: 'Current location',
            lat: Number(coords.latitude.toFixed(2)),
            lon: Number(coords.longitude.toFixed(2)),
          })
          save.current({ weatherLocationFor: device!, showWeather: true })
        },
        (e) =>
          fail(
            e.code === 1
              ? 'Location permission is off. Allow location for this site in your browser settings to try again.'
              : 'Couldn’t locate this phone. Check Location Services and try again.',
            e.code === 1,
          ),
        { enableHighAccuracy: false, maximumAge: 0, timeout: 12_000 },
      )
    } catch {
      fail('Location is unavailable. Check your browser settings.', true)
    }
  }

  useEffect(() => {
    reset()
    return () => {
      ticket.current++
      pending.current = false
    }
  }, [device])

  useEffect(() => {
    if (!live || !s.showWeather) {
      ticket.current++
      pending.current = false
      busy(false)
      lastCheck.current = 0
      setLocation(null)
    }
  }, [live, s.showWeather])

  useEffect(() => {
    if (!enabled || !live || !s.showWeather) return
    let timer = 0
    function sync() {
      clearTimeout(timer)
      if (document.hidden) return
      if (Date.now() - lastCheck.current >= interval) locate()
      timer = window.setTimeout(sync, Math.max(1000, lastCheck.current + interval - Date.now()))
    }
    sync()
    document.addEventListener('visibilitychange', sync)
    return () => {
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', sync)
    }
  }, [enabled, live, s.showWeather, device])
  return {
    place: enabled && s.showWeather ? location : null,
    issue,
    locating,
    enabled,
    locate,
    stop,
  }
}
