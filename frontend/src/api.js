const BASE = import.meta.env.VITE_API_BASE_URL || ''

const storedToken = () => {
  try {
    return JSON.parse(localStorage.getItem('trackerUser'))?.token || null
  } catch {
    return null
  }
}

// fetch() against the backend with the login token attached.
// Fires 'session-expired' (handled in App.vue) when the backend no longer accepts the token.
export async function apiFetch(path, options = {}) {
  const token = storedToken()
  const headers = { ...options.headers }
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(`${BASE}${path}`, { ...options, headers })
  if (res.status === 401 && token) window.dispatchEvent(new Event('session-expired'))
  return res
}

export const sendJSON = (method, path, body) =>
  apiFetch(path, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export async function errorText(res, fallback) {
  const { detail } = await res.json().catch(() => ({}))
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length) {
    const { loc = [], msg } = detail[0]
    return `${loc[loc.length - 1]}: ${msg}`
  }
  return fallback
}

export async function fetchMoMFileUrl(id, company) {
  const res = await apiFetch(`/api/mom/${id}/link?company=${encodeURIComponent(company)}`)
  if (!res.ok) throw new Error('File not found')
  return BASE + (await res.json()).url
}

export async function openMoMFile(id, company) {
  const tab = window.open('', '_blank') // opened before awaiting, or the popup blocker stops it
  try {
    const url = await fetchMoMFileUrl(id, company)
    if (tab) {
      tab.opener = null
      tab.location = url
    }
  } catch {
    tab?.close()
    alert('Could not open this file.')
  }
}
