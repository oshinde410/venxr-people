import axios from 'axios'

const TOKEN_KEY = 'venxr_token'
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/+$/, '')

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

export const api = axios.create({ baseURL: API_BASE_URL, timeout: 20000 })

api.interceptors.request.use((config) => {
  const token = tokenStore.get()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// The auth context registers handlers so an expired session or a forced password
// change anywhere in the app sends the user to the right screen.
const handlers = { onUnauthorized: null, onPasswordChange: null }
export function setAuthHandlers(next) { Object.assign(handlers, next) }

api.interceptors.response.use(
  (res) => res,
  (error) => {
    const status = error.response?.status
    const detail = error.response?.data?.detail
    if (status === 401 && !error.config?.url?.includes('/auth/login')) handlers.onUnauthorized?.()
    if (status === 403 && detail === 'PASSWORD_CHANGE_REQUIRED') handlers.onPasswordChange?.()
    return Promise.reject(error)
  },
)

/** Turn any API error into one readable sentence. */
export function errorMessage(error, fallback = 'Something went wrong. Please try again.') {
  if (!error?.response) {
    if (error?.code === 'ECONNABORTED') return 'The server took too long to answer. Check your connection and try again.'
    return "Couldn't reach the server. Check your internet connection and try again."
  }
  const detail = error.response.data?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  if (Array.isArray(detail) && detail.length) {
    return detail.map((d) => {
      const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : ''
      const msg = (d.msg || '').replace(/^Value error, /, '')
      return field && field !== 'body' ? `${String(field).replace(/_/g, ' ')}: ${msg}` : msg
    }).join('. ')
  }
  return fallback
}

export function errorCode(error) {
  return error?.response?.data?.detail?.code || null
}

/** Download an authenticated file (CSV export, receipt) by fetching it as a blob. */
export async function downloadFile(url, params, fallbackName) {
  const res = await api.get(url, { params, responseType: 'blob' })
  const disposition = res.headers['content-disposition'] || ''
  const match = disposition.match(/filename="?([^"]+)"?/)
  const href = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = href
  a.download = match?.[1] || fallbackName
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(href), 10_000)
}

/** Fetch an authenticated file and return an object URL (for <img> / viewers). */
export async function fetchObjectUrl(url) {
  const res = await api.get(url, { responseType: 'blob' })
  return URL.createObjectURL(res.data)
}
