import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const DEFAULT_CENTER = [20.5937, 78.9629]

export function rectangleCorners(start, end) {
  const north = Math.max(start.lat, end.lat)
  const south = Math.min(start.lat, end.lat)
  const west = Math.min(start.lng, end.lng)
  const east = Math.max(start.lng, end.lng)
  return [[north, west], [north, east], [south, east], [south, west]]
}

function toLatLngs(boundary) {
  if (!Array.isArray(boundary) || boundary.length !== 4) return null
  const points = boundary.map(([lat, lng]) => [Number(lat), Number(lng)])
  return points.every(([lat, lng]) => Number.isFinite(lat) && Number.isFinite(lng)) ? points : null
}

export default function OfficeBoundaryMap({
  boundary,
  drawing,
  onBoundaryChange,
  onDrawingChange,
  initialCenter,
  height = 300,
}) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const layersRef = useRef(null)
  const cornersRef = useRef([])
  const drawModeRef = useRef(drawing)
  const onBoundaryChangeRef = useRef(onBoundaryChange)
  const onDrawingChangeRef = useRef(onDrawingChange)
  const initialFitRef = useRef(false)
  const [locationError, setLocationError] = useState('')

  drawModeRef.current = drawing
  onBoundaryChangeRef.current = onBoundaryChange
  onDrawingChangeRef.current = onDrawingChange

  useEffect(() => {
    const map = L.map(containerRef.current, { scrollWheelZoom: false }).setView(DEFAULT_CENTER, 5)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap contributors</a>',
    }).addTo(map)
    const layers = L.featureGroup().addTo(map)
    mapRef.current = map
    layersRef.current = layers
    const resizeTimer = window.setTimeout(() => map.invalidateSize(), 100)

    return () => {
      window.clearTimeout(resizeTimer)
      map.remove()
      mapRef.current = null
      layersRef.current = null
    }
  }, [])

  useEffect(() => {
    const map = mapRef.current
    const layers = layersRef.current
    if (!map || !layers) return

    layers.clearLayers()
    const points = toLatLngs(boundary)
    cornersRef.current = points || []
    if (points) {
      const polygon = L.polygon(points, {
        color: '#070744',
        weight: 2,
        fillColor: '#83C2F8',
        fillOpacity: 0.24,
      }).addTo(layers)
      points.forEach((point, index) => {
        const marker = L.marker(point, {
          draggable: true,
          icon: L.divIcon({
            className: 'office-boundary-marker',
            html: `<span>${index + 1}</span>`,
            iconSize: [28, 28],
            iconAnchor: [14, 14],
          }),
        }).addTo(layers)
        marker.on('dragend', () => {
          const updated = cornersRef.current.map((corner) => [...corner])
          const { lat, lng } = marker.getLatLng()
          updated[index] = [lat, lng]
          cornersRef.current = updated
          onBoundaryChangeRef.current(updated)
        })
      })
      if (!initialFitRef.current) {
        map.fitBounds(polygon.getBounds(), { padding: [32, 32], maxZoom: 18 })
        initialFitRef.current = true
      }
    } else if (initialCenter?.every(Number.isFinite) && !initialFitRef.current) {
      map.setView(initialCenter, 17)
      initialFitRef.current = true
    }

    const resizeTimer = window.setTimeout(() => map.invalidateSize(), 0)
    return () => window.clearTimeout(resizeTimer)
  }, [boundary, initialCenter])

  useEffect(() => {
    const map = mapRef.current
    const container = containerRef.current
    if (!map || !container) return

    if (drawing) {
      map.dragging.disable()
      map.touchZoom.disable()
      map.doubleClickZoom.disable()
      map.boxZoom.disable()
      map.keyboard.disable()
      container.style.touchAction = 'none'
      container.style.cursor = 'crosshair'
    } else {
      map.dragging.enable()
      map.touchZoom.enable()
      map.doubleClickZoom.enable()
      map.boxZoom.enable()
      map.keyboard.enable()
      container.style.touchAction = ''
      container.style.cursor = ''
    }

    let start = null
    let preview = null
    const pointFromEvent = (event) => {
      const rect = container.getBoundingClientRect()
      return map.containerPointToLatLng(L.point(event.clientX - rect.left, event.clientY - rect.top))
    }
    const stop = (event) => {
      event.preventDefault()
      event.stopPropagation()
    }
    const onPointerDown = (event) => {
      if (!drawModeRef.current || (event.pointerType === 'mouse' && event.button !== 0)) return
      stop(event)
      start = pointFromEvent(event)
      preview = L.rectangle([start, start], {
        color: '#070744',
        weight: 2,
        dashArray: '5 5',
        fillColor: '#83C2F8',
        fillOpacity: 0.2,
      }).addTo(layersRef.current)
      container.setPointerCapture?.(event.pointerId)
    }
    const onPointerMove = (event) => {
      if (!start || !preview) return
      stop(event)
      preview.setBounds(L.latLngBounds(start, pointFromEvent(event)))
    }
    const onPointerUp = (event) => {
      if (!start || !preview) return
      stop(event)
      const end = pointFromEvent(event)
      const corners = rectangleCorners(start, end)
      preview.remove()
      start = null
      preview = null
      onBoundaryChangeRef.current(corners)
      onDrawingChangeRef.current(false)
    }
    const onPointerCancel = (event) => {
      if (!start || !preview) return
      stop(event)
      preview.remove()
      start = null
      preview = null
    }

    container.addEventListener('pointerdown', onPointerDown)
    container.addEventListener('pointermove', onPointerMove)
    container.addEventListener('pointerup', onPointerUp)
    container.addEventListener('pointercancel', onPointerCancel)
    return () => {
      container.removeEventListener('pointerdown', onPointerDown)
      container.removeEventListener('pointermove', onPointerMove)
      container.removeEventListener('pointerup', onPointerUp)
      container.removeEventListener('pointercancel', onPointerCancel)
      map.dragging.enable()
      map.touchZoom.enable()
      map.doubleClickZoom.enable()
      map.boxZoom.enable()
      map.keyboard.enable()
      container.style.touchAction = ''
      container.style.cursor = ''
    }
  }, [drawing])

  const centerOnCurrentLocation = () => {
    if (!navigator.geolocation) {
      setLocationError('This browser does not support location.')
      return
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocationError('')
        mapRef.current?.setView([coords.latitude, coords.longitude], 18)
        initialFitRef.current = true
      },
      () => setLocationError('Could not get your location. Allow location access or pan the map.'),
      { enableHighAccuracy: true, maximumAge: 0, timeout: 15_000 },
    )
  }

  return (
    <div className="office-boundary-map">
      <div
        ref={containerRef}
        className="map-preview"
        style={{ height }}
        role="application"
        aria-label={drawing ? 'Drag on the map to draw the office boundary' : 'Office boundary map; corner markers can be dragged'}
      />
      <button type="button" className="office-boundary-locate" onClick={centerOnCurrentLocation}>
        Center on my location
      </button>
      {locationError && <span className="office-boundary-error" role="status">{locationError}</span>}
    </div>
  )
}
