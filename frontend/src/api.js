import axios from 'axios'

const api = axios.create({ baseURL: '/api' })

// ---------------------------------------------------------------------------
// Module-level store for the current user id (set by UserContext on switch)
// ---------------------------------------------------------------------------
let _currentUserId = null

export function setCurrentUserId(id) {
  _currentUserId = id
}

// ---------------------------------------------------------------------------
// Request interceptor — attach auth headers
// ---------------------------------------------------------------------------
api.interceptors.request.use(config => {
  // 1. JWT Bearer token (real login)
  const token = localStorage.getItem('jwt_token')
  if (token) {
    config.headers['Authorization'] = `Bearer ${token}`
  }

  // 2. X-User-Id (dev/demo mode — user switcher)
  //    Still attached so the backend fallback works when switching users
  if (_currentUserId != null) {
    config.headers['X-User-Id'] = String(_currentUserId)
  }

  return config
})

// ---------------------------------------------------------------------------
// Response interceptor — auto-logout on 401 from non-auth routes
// ---------------------------------------------------------------------------
api.interceptors.response.use(
  res => res,
  err => {
    if (err.response?.status === 401) {
      const url = err.config?.url ?? ''
      const isAuthRoute = url.includes('/auth/login') ||
                          url.includes('/auth/register') ||
                          url.includes('/auth/me')

      // Only auto-redirect if the 401 is NOT from the auth endpoints themselves
      // (login failures are handled in the component, not here)
      if (!isAuthRoute) {
        localStorage.removeItem('jwt_token')
        if (window.location.pathname !== '/login') {
          window.location.href = '/login'
        }
      }
    }
    return Promise.reject(err)
  }
)

export default api
