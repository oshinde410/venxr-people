import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const DEFAULT_CENTER = [20.5937, 78.9629]

function coordinate(value, min, max) {
  if (value === '' || value === null || value === undefined) return null
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed >= min && parsed <= max ? parsed : null
}

export default function MapPreview({ offices = [], latitude, longitude, radius_m, height = 260 }) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const layersRef = useRef(null)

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
    const bounds = L.latLngBounds([])
    const locations = offices
      .map((office) => ({
        ...office,
        lat: coordinate(office.latitude, -90, 90),
        lng: coordinate(office.longitude, -180, 180),
      }))
      .filter((office) => office.lat !== null && office.lng !== null)

    if (latitude !== undefined || longitude !== undefined) {
      locations.push({
        name: 'Office preview',
        lat: coordinate(latitude, -90, 90),
        lng: coordinate(longitude, -180, 180),
        radius_m,
      })
    }

    locations.forEach((office) => {
      if (office.lat === null || office.lng === null) return
      const center = [office.lat, office.lng]
      const radius = Number(office.radius_m)
      if (Number.isFinite(radius) && radius > 0) {
        const geofence = L.circle(center, {
          radius,
          color: '#070744',
          weight: 2,
          fillColor: '#83C2F8',
          fillOpacity: 0.24,
        }).addTo(layers)
        bounds.extend(geofence.getBounds())
      } else {
        bounds.extend(center)
      }
      L.circleMarker(center, {
        radius: 7,
        color: '#FFFFFF',
        weight: 2,
        fillColor: '#070744',
        fillOpacity: 1,
      }).bindTooltip(office.name || 'Office').addTo(layers)
    })

    if (bounds.isValid()) map.fitBounds(bounds, { padding: [28, 28], maxZoom: 16 })
    else map.setView(DEFAULT_CENTER, 5)
    const resizeTimer = window.setTimeout(() => map.invalidateSize(), 0)
    return () => window.clearTimeout(resizeTimer)
  }, [offices, latitude, longitude, radius_m])

  return <div ref={containerRef} className="map-preview" style={{ height }} aria-label="Map showing office locations and geofence radius" />
}
