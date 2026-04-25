import { createContext, useContext, useEffect, useState } from 'react'
import api from '../api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [token, setToken]   = useState(() => localStorage.getItem('jwt_token'))
  const [user, setUser]     = useState(null)
  const [isLoading, setIsLoading] = useState(true)
  // devMode: when true, the user-switcher dropdown is visible in the topbar
  const [devMode, setDevMode] = useState(() => localStorage.getItem('dev_mode') === 'true')

  // On mount: validate saved token against /api/auth/me
  useEffect(() => {
    if (!token) {
      setIsLoading(false)
      return
    }
    api.get('/auth/me')
      .then(res => setUser(res.data))
      .catch(() => {
        localStorage.removeItem('jwt_token')
        setToken(null)
      })
      .finally(() => setIsLoading(false))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const login = async (email, password) => {
    const res = await api.post('/auth/login', { email, password })
    const { token: t, user: u } = res.data
    localStorage.setItem('jwt_token', t)
    setToken(t)
    setUser(u)
    return u
  }

  const register = async (name, email, password) => {
    const res = await api.post('/auth/register', { name, email, password })
    const { token: t, user: u } = res.data
    localStorage.setItem('jwt_token', t)
    setToken(t)
    setUser(u)
    return u
  }

  const logout = () => {
    localStorage.removeItem('jwt_token')
    setToken(null)
    setUser(null)
    window.location.href = '/login'
  }

  const toggleDevMode = () => {
    const next = !devMode
    setDevMode(next)
    localStorage.setItem('dev_mode', String(next))
  }

  return (
    <AuthContext.Provider value={{
      user,
      token,
      isAuthenticated: !!user,
      isLoading,
      devMode,
      toggleDevMode,
      login,
      register,
      logout,
    }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
