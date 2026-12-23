// Shared helpers for the doctor and admin dashboards.
import { auth } from '../api'

export const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

const pad = (n) => String(n).padStart(2, '0')
export const nowKey = () => {
  const d = new Date()
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}
export const todayKey = () => nowKey().slice(0, 10)

export const toDate = (ymd) => {
  const [y, m, d] = ymd.split('-').map(Number)
  return new Date(y, m - 1, d)
}
export const fmtDay = (ymd) => toDate(ymd).toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' })
export const fmtSlot = (startAt) => `${fmtDay(startAt.slice(0, 10))} · ${startAt.slice(11)}`
export const fmtTs = (ts) => (ts ? new Date(ts * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '—')
export const fmtClock = (ts) => new Date(ts * 1000).toLocaleTimeString([], { hour12: false })
export const ago = (ts) => {
  if (!ts) return 'never'
  const s = Date.now() / 1000 - ts
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}
export const initials = (name = '') =>
  name.split(' ').filter(Boolean).map((p) => p[0]).join('').slice(0, 2).toUpperCase()
export const pid = (id) => `P-${String(id).padStart(4, '0')}`

export function hoursLabel(h) {
  if (!h) return ''
  const d = [...h.days].sort()
  const run = d.length > 2 && d.every((x, i) => i === 0 || x === d[i - 1] + 1)
  const days = run ? `${DAY_NAMES[d[0]]}–${DAY_NAMES[d.at(-1)]}` : d.map((x) => DAY_NAMES[x]).join(', ')
  return `${days} · ${h.start_time}–${h.end_time}`
}

export const apptState = (a) =>
  a.status === 'cancelled' ? 'cancelled' : a.start_at >= nowKey() ? 'upcoming' : 'completed'

// Status words always travel with an icon, never color alone.
export const LEVELS = {
  info: { icon: '●', label: 'INFO' },
  warn: { icon: '▲', label: 'WARN' },
  alert: { icon: '■', label: 'ALERT' },
}

export function downloadCsv(name, rows) {
  if (!rows.length) return
  const cols = Object.keys(rows[0])
  const esc = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const csv = [cols.join(','), ...rows.map((r) => cols.map((c) => esc(r[c])).join(','))].join('\n')
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
  a.download = name
  a.click()
  URL.revokeObjectURL(a.href)
}

export const isAdmin = () => auth.user?.type === 'admin'
export const homeFor = (user) => (!user ? '/' : user.type === 'patient' ? '/chat' : '/dashboard')
