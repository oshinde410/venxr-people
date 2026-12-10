import { useCallback, useRef, useState } from 'react'

/**
 * One-shot, high-accuracy location for a check-in/check-out.
 *
 * We listen for a few seconds and keep the most accurate fix (phones often return a coarse
 * Wi-Fi fix first, then a better GPS fix). Location is requested only when the user taps
 * the button and the watcher is always stopped afterwards — there is no background tracking.
 */
const GOOD_ENOUGH_M = 25
const MAX_WAIT_MS = 12_000

export function explainGeoError(code) {
  switch (code) {
    case 'INSECURE':
      return 'Location only works over a secure (https) connection. Open the app from its https link.'
    case 'UNSUPPORTED':
      return 'This browser cannot share location. Try Chrome on Android or Safari on iPhone.'
    case 'DENIED':
      return 'Location permission is blocked. Allow location for this site in your browser settings '
        + '(Android Chrome: tap the lock icon > Permissions > Location. iPhone: Settings > Privacy > '
        + 'Location Services > Safari Websites > While Using), then try again.'
    case 'UNAVAILABLE':
      return 'Your phone could not determine its location. Turn on Location/GPS, step near a window and try again.'
    case 'TIMEOUT':
      return 'Getting your location took too long. Make sure GPS is on and try again.'
    default:
      return 'Could not get your location. Please try again.'
  }
}

export function useGeolocation() {
  const [state, setState] = useState({ status: 'idle', accuracy: null, error: null })
  const watchRef = useRef(null)

  const stop = () => {
    if (watchRef.current !== null) {
      navigator.geolocation.clearWatch(watchRef.current)
      watchRef.current = null
    }
  }

  const locate = useCallback(() => new Promise((resolve, reject) => {
    if (!window.isSecureContext) {
      setState({ status: 'error', accuracy: null, error: 'INSECURE' })
      return reject(Object.assign(new Error('INSECURE'), { code: 'INSECURE' }))
    }
    if (!('geolocation' in navigator)) {
      setState({ status: 'error', accuracy: null, error: 'UNSUPPORTED' })
      return reject(Object.assign(new Error('UNSUPPORTED'), { code: 'UNSUPPORTED' }))
    }

    setState({ status: 'locating', accuracy: null, error: null })
    let best = null
    let settled = false

    const finish = (ok, payload) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      stop()
      if (ok) {
        setState({ status: 'done', accuracy: payload.accuracy_m, error: null })
        resolve(payload)
      } else {
        setState({ status: 'error', accuracy: null, error: payload })
        reject(Object.assign(new Error(payload), { code: payload }))
      }
    }

    const timer = setTimeout(() => {
      if (best) finish(true, best)
      else finish(false, 'TIMEOUT')
    }, MAX_WAIT_MS)

    watchRef.current = navigator.geolocation.watchPosition(
      (pos) => {
        const fix = {
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy_m: Math.round(pos.coords.accuracy * 10) / 10,
        }
        if (!best || fix.accuracy_m < best.accuracy_m) best = fix
        setState((s) => ({ ...s, accuracy: best.accuracy_m }))
        if (best.accuracy_m <= GOOD_ENOUGH_M) finish(true, best)
      },
      (err) => {
        const code = err.code === 1 ? 'DENIED' : err.code === 3 ? 'TIMEOUT' : 'UNAVAILABLE'
        if (code !== 'DENIED' && best) finish(true, best)
        else finish(false, code)
      },
      { enableHighAccuracy: true, maximumAge: 0, timeout: MAX_WAIT_MS },
    )
  }), [])

  const reset = useCallback(() => { stop(); setState({ status: 'idle', accuracy: null, error: null }) }, [])

  return { ...state, locate, reset }
}
