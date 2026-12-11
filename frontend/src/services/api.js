import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1',
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    // Login failures and the startup session check are handled by their callers.
    const isAuthCall = /\/auth\/(login|me)/.test(error.config?.url || '')
    if (error.response?.status === 401 && !isAuthCall) {
      localStorage.removeItem('token')
      window.location.assign('/login')
    }
    return Promise.reject(error)
  },
)

// FastAPI returns `detail` as a string or a list of validation errors.
export function errorMessage(error) {
  const detail = error.response?.data?.detail
  if (Array.isArray(detail)) {
    return detail.map((d) => `${(d.loc || []).slice(1).join('.')}: ${d.msg}`).join('; ')
  }
  return detail || error.message || 'Something went wrong'
}

export const login = (email, password) => api.post('/auth/login', { email, password }).then((r) => r.data)
export const me = () => api.get('/auth/me').then((r) => r.data)
export const register = (payload) => api.post('/auth/register', payload).then((r) => r.data)
export const listApplications = (params) => api.get('/applications', { params }).then((r) => r.data)
export const getApplication = (id) => api.get(`/applications/${id}`).then((r) => r.data)
export const createApplication = (payload) => api.post('/applications', payload).then((r) => r.data)
export const updateStatus = (id, payload) => api.patch(`/applications/${id}/status`, payload).then((r) => r.data)
export const addDocument = (id, payload) => api.post(`/applications/${id}/documents`, payload).then((r) => r.data)
export const createApplicant = (payload) => api.post('/applicants', payload).then((r) => r.data)
export const getApplicant = (id) => api.get(`/applicants/${id}`).then((r) => r.data)
export const getDashboard = () => api.get('/dashboard/summary').then((r) => r.data)

export default api
