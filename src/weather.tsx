import { useEffect, useState, type FormEvent } from 'react'
import {
  Cloud,
  CloudDrizzle,
  CloudFog,
  CloudLightning,
  CloudMoon,
  CloudRain,
  CloudSnow,
  CloudSun,
  Sun,
  Moon,
  Sunrise,
  Sunset,
  Droplets,
  Wind,
  ChevronRight,
  MapPin,
  LocateFixed,
  Search,
  RefreshCw,
  CloudOff,
} from 'lucide-react'
import { request, fmt, message, type Place, type Info, type Save, type Settings } from './model'
import { useDock } from './ui'
import { usePhonePlace } from './location'
import './weather.css'

type Condition = { code: number | null; day?: boolean }
type Hour = Condition & { temp: number | null; rain: number | null; time: string }
type Day = Condition & {
  date: string
  min: number | null
  max: number | null
  rain: number | null
  sunrise: string | null
  sunset: string | null
}
type Forecast = Condition & {
  now: number
  feels: number | null
  humidity: number | null
  wind: number | null
  zone: string
  time: string
  fetched: number
  stale?: boolean
  hours: Hour[]
  daily: Day[]
  air: { aqi: number | null; pm: number | null; time: string } | null
}

export function useForecast(
  info: Info | null,
  s: Settings,
  live: boolean,
  now: Date,
  update: Save,
) {
  const access = !!info?.device.grants.includes('integrations')
  const phone = usePhonePlace(access ? info?.device.id : undefined, live, s, update)
  const fallback = access ? s.place || info?.weatherPlace : null
  const place = phone.place || fallback
  const key = place ? [info?.device.id, place.lat, place.lon].join('/') : ''
  const [result, setResult] = useState<{ key: string; weather: Forecast } | null>(null)
  const [error, setError] = useState(''),
    [loading, setLoading] = useState(false),
    [token, reload] = useState(0)
  const lat = place?.lat,
    lon = place?.lon
  useEffect(() => {
    if (!key || !live) {
      setLoading(false)
      return
    }
    let cancelled = false,
      timer = 0
    async function pull() {
      setLoading(true)
      setError('')
      let wait = 60000
      try {
        const weather = await request<Forecast>('/weather/forecast', { lat, lon })
        if (cancelled) return
        if (!weather.stale)
          wait = Math.max(60000, Math.min(900000, weather.fetched + 901000 - Date.now()))
        setResult({ key, weather })
      } catch (e) {
        if (!cancelled) setError(message(e))
      } finally {
        if (!cancelled) {
          setLoading(false)
          timer = window.setTimeout(pull, wait)
        }
      }
    }
    pull()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [key, live, token, lat, lon])
  const matched = result?.key === key ? result.weather : null
  const current = matched && now.getTime() - matched.fetched < 3600000 ? matched : null
  const stale =
    !!current && (!live || !!error || !!current.stale || now.getTime() - current.fetched > 1200000)
  return {
    access,
    place,
    current,
    stale,
    error,
    loading,
    phone,
    fallback,
    retry: () => reload((n) => n + 1),
  }
}

function condition({ code: c, day = true }: Condition) {
  if (c === 0) return { icon: day ? Sun : Moon, text: day ? 'Clear sky' : 'Clear night' }
  if (c === 1 || c === 2)
    return { icon: day ? CloudSun : CloudMoon, text: c === 1 ? 'Mostly clear' : 'Partly cloudy' }
  if (c === 3) return { icon: Cloud, text: 'Overcast' }
  if (c === 45 || c === 48) return { icon: CloudFog, text: 'Fog' }
  if (c != null && c >= 51 && c <= 57) return { icon: CloudDrizzle, text: 'Drizzle' }
  if (c != null && ((c >= 71 && c <= 77) || c === 85 || c === 86))
    return { icon: CloudSnow, text: 'Snow' }
  if (c != null && c >= 95) return { icon: CloudLightning, text: 'Thunderstorms' }
  if (c != null && c >= 61 && c <= 82)
    return { icon: CloudRain, text: c >= 80 ? 'Showers' : 'Rain' }
  return { icon: Cloud, text: 'Conditions unavailable' }
}

function degrees(value: number | null, fahrenheit: boolean, unit = false) {
  if (value == null) return '—'
  return (
    Math.round(fahrenheit ? (value * 9) / 5 + 32 : value) +
    '°' +
    (unit ? (fahrenheit ? 'F' : 'C') : '')
  )
}
function clock(time: string | null, h24: boolean) {
  if (!time) return '—'
  const [h, m] = time.slice(11, 16).split(':')
  return h24 ? h + ':' + m : (+h % 12 || 12) + ':' + m + (+h >= 12 ? ' pm' : ' am')
}

export function WeatherLine({ standby = false }: { standby?: boolean }) {
  const {
    forecast: { place, current, access, stale, error },
    s,
    open,
  } = useDock()
  if (!access || !s.showWeather || !place) return null
  const { icon: Icon, text } = current
    ? condition(current)
    : { icon: CloudOff, text: error ? 'Unavailable' : 'Updating' }
  const line = (
    <>
      <Icon />
      <strong>{current ? degrees(current.now, s.fahrenheit, true) : '—'}</strong>
      <span className="wxCity">{place.name}</span>
      <span className={stale ? 'wxOld' : 'wxSummary'}>{stale ? 'Saved' : text}</span>
    </>
  )
  if (standby) return <span className="wxLine">{line}</span>
  return (
    <button className="wxLine" aria-label="Weather forecast" onClick={() => open('Weather')}>
      {line}
      <ChevronRight />
    </button>
  )
}

function Picker({ done }: { done: () => void }) {
  const {
    update,
    info,
    live,
    s,
    forecast: { phone },
  } = useDock()
  const [query, edit] = useState(''),
    [results, setResults] = useState<Place[]>([])
  const [busy, setBusy] = useState(false),
    [error, warn] = useState('')
  async function search(e: FormEvent) {
    e.preventDefault()
    if (query.trim().length < 2) return
    setBusy(true)
    warn('')
    setResults([])
    try {
      const cities = await request<Place[]>('/weather/places', { name: query.trim() })
      setResults(cities)
      if (!cities.length) warn('No matches. Try a nearby city.')
    } catch (e) {
      warn(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="stack">
      <form className="stack" onSubmit={search}>
        <label>
          City or neighbourhood
          <input
            autoComplete="off"
            maxLength={80}
            type="search"
            value={query}
            onChange={(e) => edit(e.target.value)}
            placeholder="Search by place name"
          />
        </label>
        <small>
          Open-Meteo receives the city search and selected coordinates. Choosing a city turns off
          automatic location. Place names by{' '}
          <a href="https://www.geonames.org/" target="_blank" rel="noreferrer">
            GeoNames
          </a>
          .
        </small>
        <button className="primary" disabled={!live || busy || query.trim().length < 2}>
          <Search />
          {busy ? 'Searching…' : 'Search cities'}
        </button>
      </form>
      {error && <small role="alert">{error}</small>}
      {results.map((city) => (
        <button
          className="option"
          key={city.lat + ',' + city.lon}
          onClick={() => {
            phone.stop()
            update({ place: city, showWeather: true })
            done()
          }}
        >
          <MapPin />
          <span>
            {city.name}
            <small>{city.region}</small>
          </span>
        </button>
      ))}
      {s.place && (
        <button
          onClick={() => {
            phone.stop()
            update({ place: null })
            done()
          }}
        >
          {info.weatherPlace ? 'Use PC location · ' + info.weatherPlace.name : 'Clear location'}
        </button>
      )}
      <button onClick={done}>Back to forecast</button>
    </div>
  )
}
export function WeatherPanel() {
  const {
    forecast: { place, current: w, access, stale, loading, error, retry, phone, fallback },
    s,
    update,
    live,
  } = useDock()
  const [search, show] = useState(false)
  if (!access)
    return (
      <p>For weather, select this device on Windows → Edit permissions → Connected services.</p>
    )
  if (search) return <Picker done={() => show(false)} />
  const { icon: Icon, text } = w ? condition(w) : { icon: CloudOff, text: 'Unavailable' }
  const temp = (n: number | null) => degrees(n, s.fahrenheit)
  const d = w?.daily[0]
  return (
    <div className="wxPanel stack">
      <div className="row spread">
        <button
          className="wxLocation"
          onClick={() => show(true)}
          aria-label="Change weather location"
        >
          <MapPin />
          <span>
            {place?.name || 'Choose a city'}
            <small>{place?.region}</small>
          </span>
          <ChevronRight />
        </button>
        <button
          className="wxUnit"
          aria-label="Switch temperature unit"
          onClick={() => update({ fahrenheit: !s.fahrenheit })}
        >
          {s.fahrenheit ? '°F' : '°C'}
        </button>
      </div>
      <div className="locationMode">
        <button
          className={phone.enabled ? 'ok' : ''}
          disabled={!live || phone.locating}
          onClick={phone.locate}
        >
          <LocateFixed />
          {phone.locating
            ? 'Finding location…'
            : phone.enabled
              ? 'Update location'
              : 'Use current location'}
        </button>
        {(phone.enabled || phone.locating) && (
          <button onClick={phone.stop}>{phone.locating ? 'Cancel' : 'Stop using location'}</button>
        )}
      </div>
      {phone.issue && (
        <small role="status" className="warn">
          {phone.issue}
          {fallback ? ' Showing ' + fallback.name + '.' : ''}
        </small>
      )}
      {!phone.enabled && (
        <small>
          Optional. While H.A.L.O. is open, your PC and Open-Meteo receive coordinates rounded to
          two decimal places every 15 minutes.
        </small>
      )}
      {phone.enabled && (
        <small>
          {s.showWeather
            ? 'Location updates every 15 minutes while the dock is open.'
            : 'Location paused while dock weather is hidden.'}
        </small>
      )}
      {place && !w && (
        <p role="status">
          {loading
            ? 'Loading forecast…'
            : !live
              ? 'Reconnect to the PC to load weather.'
              : error || 'Weather unavailable'}
        </p>
      )}
      {w && d && (
        <>
          <div className="wxHero">
            <Icon />
            <strong>{temp(w.now)}</strong>
            <div>
              <b>{text}</b>
              <small>Feels like {temp(w.feels)}</small>
              <small>
                High {temp(d.max)} · Low {temp(d.min)}
              </small>
            </div>
          </div>
          <div className="wxSplit">
            <span>
              <Droplets />
              Humidity <b>{fmt(w.humidity)}%</b>
            </span>
            <span>
              <Wind />
              Wind <b>{fmt(w.wind, 1)} km/h</b>
            </span>
          </div>
          {stale && (
            <small role="status" className="warn">
              Saved forecast from {clock(w.time, s.hour24)}. Waiting for an update.
            </small>
          )}
          <div className="wxHours">
            {w.hours.map((hour) => {
              const { icon: H, text } = condition(hour)
              return (
                <div key={hour.time} aria-label={text}>
                  <small>{clock(hour.time, s.hour24).replace(':00', '')}</small>
                  <H />
                  <b>{temp(hour.temp)}</b>
                  <small>{fmt(hour.rain)}%</small>
                </div>
              )
            })}
          </div>
          <small>Rain chances below each hour</small>
          <div className="wxDays">
            {w.daily.map((day, i) => {
              const { icon: D, text: label } = condition(day)
              return (
                <div key={day.date}>
                  <b>
                    {i
                      ? new Date(day.date + 'T12:00:00').toLocaleDateString('en', {
                          weekday: 'short',
                        })
                      : 'Today'}
                  </b>
                  <D aria-label={label} />
                  <small>{fmt(day.rain)}%</small>
                  <span>{temp(day.min)}</span>
                  <b>{temp(day.max)}</b>
                </div>
              )
            })}
          </div>
          <div className="wxSplit">
            <span>
              <Sunrise />
              Rise <b>{clock(d.sunrise, s.hour24)}</b>
            </span>
            <span>
              <Sunset />
              Set <b>{clock(d.sunset, s.hour24)}</b>
            </span>
          </div>
          {w.air ? (
            <div className="wxSplit">
              <span>
                US AQI <b>{fmt(w.air.aqi)}</b>
              </span>
              <span>
                PM2.5 <b>{fmt(w.air.pm, 1)} µg/m³</b>
              </span>
            </div>
          ) : (
            <small>Air quality unavailable</small>
          )}
          <small>
            Weather at {clock(w.time, s.hour24)}
            {w.air ? ' · Air at ' + clock(w.air.time, s.hour24) : ''} · {w.zone}
          </small>
        </>
      )}
      {place && (
        <button onClick={retry} disabled={loading || !live}>
          <RefreshCw />
          {loading ? 'Updating…' : 'Check for updates'}
        </button>
      )}
      <small>
        Weather by{' '}
        <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">
          Open-Meteo
        </a>{' '}
        · Rounded ·{' '}
        <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">
          CC BY 4.0
        </a>{' '}
        · Air quality from CAMS via Open-Meteo. Forecasts refresh every 15 minutes.
      </small>
    </div>
  )
}
export function WeatherCard() {
  const {
    forecast: { current: w, access, place, stale },
    s,
    open,
  } = useDock()
  const { icon: Icon, text } = w ? condition(w) : { icon: CloudOff, text: 'Forecast unavailable' }
  return access ? (
    <button className="option" onClick={() => open('Weather')}>
      <Icon />
      <span>
        {place?.name || 'Choose a city'}
        <small>
          {w
            ? degrees(w.now, s.fahrenheit, true) + ' · ' + text + (stale ? ' · Saved' : '')
            : place
              ? text
              : 'Hourly and five-day forecast'}
        </small>
      </span>
      <ChevronRight />
    </button>
  ) : (
    <p>Enable Connected services when pairing to see your local forecast.</p>
  )
}
