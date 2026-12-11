import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import * as api from './api.js'

const AuthContext = createContext(null)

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

export function AuthProvider({ children }) {
  const [user, setUser] = useState(initialUser)

  const signIn = useCallback(async (email, password) => {
    const { access_token } = await api.login(email, password)
    localStorage.setItem('token', access_token)
    setUser(decodeToken(access_token))
  }, [])

  const signOut = useCallback(() => {
    localStorage.removeItem('token')
    setUser(null)
  }, [])

  const value = useMemo(() => ({ user, signIn, signOut }), [user, signIn, signOut])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}
