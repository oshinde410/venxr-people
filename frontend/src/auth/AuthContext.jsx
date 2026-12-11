import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, setAuthHandlers, tokenStore } from '../api/client'
import { isNativeAndroid, OfficeWifi } from '../native/officeWifi'

const AuthContext = createContext(null)

export const ROLE_LABELS = {
  SUPER_ADMIN: 'Super-admin',
  HR_ADMIN: 'HR Admin',
  MANAGER: 'Manager',
  EMPLOYEE: 'Employee',
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(Boolean(tokenStore.get()))

  const clearSession = useCallback(() => {
    tokenStore.clear()
    setUser(null)
  }, [])

  const refreshUser = useCallback(async () => {
    const { data } = await api.get('/auth/me')
    setUser(data)
    return data
  }, [])

  useEffect(() => {
    setAuthHandlers({
      onUnauthorized: clearSession,
      onPasswordChange: () => setUser((u) => (u ? { ...u, must_change_password: true } : u)),
    })
    if (!tokenStore.get()) return
    refreshUser().catch(clearSession).finally(() => setLoading(false))
  }, [clearSession, refreshUser])

  const login = useCallback(async (email, password) => {
    const { data } = await api.post('/auth/login', { email, password })
    tokenStore.set(data.access_token)
    setUser(data.user)
    return data.user
  }, [])

  const acceptToken = useCallback((data) => {
    tokenStore.set(data.access_token)
    setUser(data.user)
  }, [])

  const logout = useCallback(async () => {
    if (isNativeAndroid()) {
      try { await OfficeWifi.stopMonitoring() } catch (error) {
        console.warn('Could not stop native Wi-Fi monitoring during logout.', error)
      }
    }
    try { await api.post('/auth/logout') } catch { /* token may already be invalid */ }
    clearSession()
  }, [clearSession])

  const value = useMemo(() => {
    const role = user?.role
    return {
      user, loading, login, logout, refreshUser, acceptToken, setUser,
      isSuperAdmin: role === 'SUPER_ADMIN',
      isAdmin: role === 'SUPER_ADMIN' || role === 'HR_ADMIN',
      isManager: role === 'MANAGER' || role === 'SUPER_ADMIN' || role === 'HR_ADMIN',
    }
  }, [user, loading, login, logout, refreshUser, acceptToken])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
