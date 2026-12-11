import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import * as api from './api.js'

const AuthContext = createContext(null)
export const CHAT_URL = import.meta.env.VITE_CHAT_URL || 'http://localhost:8504'

function decodeToken(token) {
  try {
    const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')))
    if (payload.exp * 1000 < Date.now()) return null
    return { email: payload.sub, role: payload.role, name: payload.name || payload.sub.split('@')[0] }
  } catch {
    return null
  }
}

function initialUser() {
  const token = localStorage.getItem('token')
  const user = token ? decodeToken(token) : null
  if (token && !user) localStorage.removeItem('token')
  return user
}

// Opens the chat signed in as the current user (the chat swaps the token for a private ticket straight away).
export function chatUrl() {
  const token = localStorage.getItem('token')
  return token ? `${CHAT_URL}/?token=${encodeURIComponent(token)}` : CHAT_URL
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(initialUser)
  // A stored token is only trusted once the API accepts it; tokens from before an API restart are rejected.
  const [verified, setVerified] = useState(() => !localStorage.getItem('token'))

  useEffect(() => {
    if (verified) return
    api.me()
      .then((me) => setUser((u) => (u ? { ...u, name: me.name } : u)))
      .catch(() => {
        localStorage.removeItem('token')
        setUser(null)
      })
      .finally(() => setVerified(true))
  }, [verified])

  const signIn = useCallback(async (email, password) => {
    const { access_token } = await api.login(email, password)
    localStorage.setItem('token', access_token)
    setUser(decodeToken(access_token))
  }, [])

  const signOut = useCallback(() => {
    localStorage.removeItem('token')
    setUser(null)
  }, [])

  const value = useMemo(() => ({ user, verified, signIn, signOut }), [user, verified, signIn, signOut])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}
