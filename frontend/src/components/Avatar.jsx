import { useEffect, useState } from 'react'
import { fetchObjectUrl } from '../api/client'
import { initials } from '../utils/format'

// Photos need the auth header, so they are fetched as blobs and cached for the session.
const cache = new Map()

export default function Avatar({ person, size }) {
  const [src, setSrc] = useState(() => (person?.has_photo ? cache.get(person.id) : null))
  useEffect(() => {
    if (!person?.has_photo || cache.has(person.id)) {
      setSrc(person?.has_photo ? cache.get(person.id) : null)
      return
    }
    let alive = true
    fetchObjectUrl(`/employees/${person.id}/photo`)
      .then((url) => { cache.set(person.id, url); if (alive) setSrc(url) })
      .catch(() => {})
    return () => { alive = false }
  }, [person?.id, person?.has_photo])
  return (
    <span className={`avatar ${size ? `avatar-${size}` : ''}`} aria-hidden>
      {src ? <img src={src} alt="" /> : initials(person?.full_name)}
    </span>
  )
}

export function clearAvatarCache(id) { cache.delete(id) }
