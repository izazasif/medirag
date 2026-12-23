import { reactive } from 'vue'

const BASE = '/api'
const TOKEN_KEY = 'medirag_token'

// Logged-in user, shared by every component. user is null until /auth/me confirms the token.
export const auth = reactive({ token: localStorage.getItem(TOKEN_KEY), user: null })

function setSession(token, user) {
  auth.token = token
  auth.user = user
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export const avatarUrl = (user) => (user?.image ? BASE + user.image : null)

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`
  const res = await fetch(BASE + path, { ...options, headers })
  const data = await res.json().catch(() => ({}))
  if (res.status === 401 && auth.token) {
    setSession(null, null) // expired or invalid login: the router guard sends the user to /login
    window.location.assign('/login')
  }
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`)
  return data
}

const json = (body) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const api = {
  // Streams the answer: calls onEvent({type:'sources'|'token'|'done', ...}) as data arrives.
  askStream: async (question, onEvent, k = 3) => {
    const res = await fetch(BASE + '/ask/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, k }),
    })
    if (!res.ok || !res.body) {
      const data = await res.json().catch(() => ({}))
      throw new Error(data.detail || `Request failed (${res.status})`)
    }
    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() // keep the last, possibly incomplete, line for the next chunk
      for (const line of lines) if (line.trim()) onEvent(JSON.parse(line))
    }
  },
  login: async (email, password) => {
    const res = await request('/auth/login', json({ email, password }))
    setSession(res.token, res.user)
    return res.user
  },
  // fields: { first_name, last_name, email, phone, password, type, image (File) }
  register: async (fields) => {
    const form = new FormData()
    for (const [key, value] of Object.entries(fields)) if (value) form.append(key, value)
    const res = await request('/auth/register', { method: 'POST', body: form })
    setSession(res.token, res.user)
    return res.user
  },
  forgotPassword: (email) => request('/auth/forgot-password', json({ email })),
  // Admin recovery: a correct code sets the new password and logs straight in.
  resetPassword: async (email, code, password) => {
    const res = await request('/auth/reset-password', json({ email, code, password }))
    setSession(res.token, res.user)
    return res.user
  },
  adminSetPassword: (userId, password) => request(`/admin/users/${userId}/password`, json({ password })),
  logout: async () => {
    await request('/auth/logout', { method: 'POST' }).catch(() => {})
    setSession(null, null)
  },
  me: async () => {
    const res = await request('/auth/me')
    auth.user = res.user
    return res.user
  },
  doctors: () => request('/doctors'),
  // [{date: 'YYYY-MM-DD', slots: ['09:00', ...]}] for the next `days` days
  doctorSlots: (doctorId, days = 14) => request(`/doctors/${doctorId}/slots?days=${days}`),
  book: (doctorId, startAt, conversationId = null) =>
    request('/appointments', json({ doctor_id: doctorId, start_at: startAt, conversation_id: conversationId })),
  appointments: () => request('/appointments'),
  cancelAppointment: (id) => request(`/appointments/${id}/cancel`, { method: 'POST' }),
  canRegisterAdmin: () => request('/auth/can-register-admin'),
  adminOverview: () => request('/admin/overview'),
  adminUsers: (type) => request(`/admin/users?type=${type}`),
  events: (limit = 100) => request(`/events?limit=${limit}`),
  patient: (id) => request(`/patients/${id}`),
  uploadReport: (patientId, { title, notes, file }) => {
    const form = new FormData()
    form.append('title', title)
    form.append('notes', notes || '')
    form.append('file', file)
    return request(`/patients/${patientId}/reports`, { method: 'POST', body: form })
  },
  deleteReport: (id) => request(`/reports/${id}`, { method: 'DELETE' }),
  // Report files need the login header, so fetch them and open the result in a new tab.
  openReport: async (id) => {
    const tab = window.open('', '_blank')
    const res = await fetch(`${BASE}/reports/${id}/file`, { headers: { Authorization: `Bearer ${auth.token}` } })
    if (!res.ok) {
      tab?.close()
      throw new Error((await res.json().catch(() => ({}))).detail || `Request failed (${res.status})`)
    }
    const url = URL.createObjectURL(await res.blob())
    if (tab) tab.location = url
    else window.location.assign(url)
  },
  rebuildSuggestions: () => request('/suggestions/rebuild', { method: 'POST' }),
  // Symptom assessment: likely conditions, urgency and proposed doctors. Saved to the conversation.
  // intake: { symptoms, other, duration, score (1-10), age, allergies, medications, conditions }
  assess: (intake, conversationId = null) => request('/assess', json({ ...intake, conversation_id: conversationId })),
  // Red-flag check on one intake answer; an emergency is saved to the conversation.
  intakeCheck: (text, conversationId = null) => request('/intake/check', json({ text, conversation_id: conversationId })),
  myHealth: () => request('/me/health'),
  // Talking to a person: kind 'callback' | 'chat'
  requestHandoff: (fields, conversationId = null) => request('/handoffs', json({ ...fields, conversation_id: conversationId })),
  handoffs: () => request('/handoffs'),
  handoff: (id) => request(`/handoffs/${id}`),
  claimHandoff: (id) => request(`/handoffs/${id}/claim`, { method: 'POST' }),
  handoffMessage: (id, text) => request(`/handoffs/${id}/messages`, json({ text })),
  closeHandoff: (id) => request(`/handoffs/${id}/close`, { method: 'POST' }),
  specialties: () => request('/specialties'),
  setMyProfile: (profile) => request('/me/profile', { ...json(profile), method: 'PUT' }),
  myHours: () => request('/me/hours'),
  setMyHours: (hours) => request('/me/hours', { ...json(hours), method: 'PUT' }),
  conversations: () => request('/conversations'),
  conversation: (id) => request(`/conversations/${id}`),
  deleteConversation: (id) => request(`/conversations/${id}`, { method: 'DELETE' }),
  // Saves the exchange: pass conversationId to continue a chat, null to start one.
  ask: (question, conversationId = null, k = 5) =>
    request('/ask', json({ question, k, conversation_id: conversationId })),
  doctor: () => request('/doctor'),
  // [{label, question}] built from the documents; with q, the ones closest to q.
  suggestions: (q) => request('/suggestions' + (q ? `?q=${encodeURIComponent(q)}` : '')),
  upload: (file) => {
    const form = new FormData()
    form.append('file', file)
    return request('/upload', { method: 'POST', body: form })
  },
  stats: () => request('/stats'),
  sources: () => request('/sources'),
  deleteSource: (name) =>
    request(`/sources/${encodeURIComponent(name)}`, { method: 'DELETE' }),
}
