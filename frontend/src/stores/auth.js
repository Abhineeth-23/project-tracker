import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiFetch, errorText, sendJSON } from '../api'

const readUser = () => {
  try {
    const saved = JSON.parse(localStorage.getItem('trackerUser'))
    return saved?.token ? saved : null // sessions from before logins had tokens must log in again
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', () => {
  const user = ref(readUser())
  const authError = ref('')
  const selectedCompany = ref(localStorage.getItem('adminSelectedCompany') || '')

  function setSelectedCompany(company) {
    selectedCompany.value = company
    localStorage.setItem('adminSelectedCompany', company)
  }

  function saveUser(data) {
    user.value = data
    localStorage.setItem('trackerUser', JSON.stringify(data))
  }

  // Students can be in several projects. user.company and user.team always describe the one being viewed.
  function saveStudent(data, company = user.value?.company) {
    const approved = (data.projects || []).filter(p => p.status === 'approved')
    const active = approved.find(p => p.company === company) || approved[0]
    saveUser({
      ...data,
      token: data.token || user.value?.token,
      company: active?.company || '',
      team: active?.team || '',
      theme: active ? { color: active.color, accent: active.accent } : null
    })
  }

  const switchProject = (company) => saveStudent(user.value, company)

  async function refreshStudent() {
    const res = await apiFetch('/api/users/me')
    if (res.ok) saveStudent(await res.json())
    return res.ok
  }

  async function authenticate(path, body, fallback, save) {
    try {
      const res = await sendJSON('POST', path, body)
      if (!res.ok) {
        authError.value = await errorText(res, fallback)
        return false
      }
      save(await res.json())
      authError.value = ''
      return true
    } catch (err) {
      authError.value = 'Network error.'
      return false
    }
  }

  const login = (rollNumber, password) =>
    authenticate('/api/users/login', { rollNumber, password }, 'Invalid roll number or password.', saveStudent)

  const register = (userData) =>
    authenticate('/api/users/register', userData, 'Roll number already exists or invalid data.', saveStudent)

  const adminLogin = (username, password) =>
    authenticate('/api/users/admin-login', { username, password }, 'Invalid username or password.', saveUser)

  function logout() {
    user.value = null
    selectedCompany.value = ''
    localStorage.removeItem('trackerUser')
    localStorage.removeItem('adminSelectedCompany')
  }

  return {
    user, authError, selectedCompany, setSelectedCompany, saveStudent, switchProject, refreshStudent,
    login, register, adminLogin, logout
  }
})
