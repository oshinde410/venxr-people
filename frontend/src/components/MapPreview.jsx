import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const DEFAULT_CENTER = [20.5937, 78.9629]
const EMPTY_LIST = []

function coordinate(value, min, max) {
  if (value === '' || value === null || value === undefined) return null
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed >= min && parsed <= max ? parsed : null
}

export default function MapPreview({ offices = EMPTY_LIST, locations = EMPTY_LIST, latitude, longitude, radius_m, height = 260 }) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const layersRef = useRef(null)

  useEffect(() => {
    const map = L.map(containerRef.current, { scrollWheelZoom: false, zoomControl: false }).setView(DEFAULT_CENTER, 5)
    L.control.zoom({ position: 'bottomright' }).addTo(map)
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
    const officeLocations = offices
      .map((office) => ({
        ...office,
        lat: coordinate(office.latitude, -90, 90),
        lng: coordinate(office.longitude, -180, 180),
      }))
      .filter((office) => office.lat !== null && office.lng !== null)

    if (latitude !== undefined || longitude !== undefined) {
      officeLocations.push({
        name: 'Office preview',
        lat: coordinate(latitude, -90, 90),
        lng: coordinate(longitude, -180, 180),
        radius_m,
      })
    }

    officeLocations.forEach((office) => {
      if (office.lat === null || office.lng === null) return
      const center = [office.lat, office.lng]
      const radius = Number(office.radius_m)
      if (Number.isFinite(radius) && radius > 0) {
        const geofence = L.circle(center, {
          radius,
          color: '#070744',
          weight: 2,
          dashArray: '4 5',
          fillColor: '#83C2F8',
          fillOpacity: 0.24,
        }).addTo(layers)
        bounds.extend(geofence.getBounds())
      } else {
        bounds.extend(center)
      }
      L.marker(center, {
        icon: L.divIcon({
          className: 'map-office-pin',
          html: '<span></span>',
          iconSize: [18, 24],
          iconAnchor: [9, 22],
        }),
      }).bindTooltip(office.name || 'Office').addTo(layers)
    })

    locations.forEach((location) => {
      const lat = coordinate(location.latitude, -90, 90)
      const lng = coordinate(location.longitude, -180, 180)
      if (lat === null || lng === null) return
      const isCheckIn = location.action === 'CHECK_IN'
      L.circleMarker([lat, lng], {
        radius: 8,
        color: '#FFFFFF',
        weight: 2,
        fillColor: isCheckIn ? '#09866B' : '#D54B59',
        fillOpacity: 1,
      }).bindTooltip(isCheckIn ? 'Your check-in location' : 'Your check-out location').addTo(layers)
      bounds.extend([lat, lng])
    })

    if (bounds.isValid()) map.fitBounds(bounds, { padding: [28, 28], maxZoom: 16 })
    else map.setView(DEFAULT_CENTER, 5)
    const resizeTimer = window.setTimeout(() => map.invalidateSize(), 0)
    return () => window.clearTimeout(resizeTimer)
  }, [offices, locations, latitude, longitude, radius_m])

  const isOfficePreview = latitude !== undefined || longitude !== undefined
  const office = offices.find((item) => coordinate(item.latitude, -90, 90) !== null && coordinate(item.longitude, -180, 180) !== null)
  const officeLabel = isOfficePreview
    ? 'Office preview'
    : offices.length === 1
      ? office?.name || 'Office'
      : offices.length > 1
        ? `${offices.length} office locations`
        : 'Office location'
  const radius = isOfficePreview ? radius_m : offices.length === 1 ? office?.radius_m : null
  const radiusLabel = Number.isFinite(Number(radius)) && Number(radius) > 0
    ? `${Math.round(Number(radius))} m radius`
    : offices.length > 1
      ? 'Geofence radii'
      : 'Geofence radius'

  return (
    <div className="map-preview-frame">
      <div ref={containerRef} className="map-preview" style={{ height }} role="img" aria-label="Map showing office geofences and your attendance locations" />
      <span className="map-preview-badge map-office-badge">{officeLabel}</span>
      <span className="map-preview-badge map-radius-badge">{radiusLabel}</span>
    </div>
  )
}
