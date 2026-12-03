const BASE = '/api'

async function request(path, options = {}) {
  const res = await fetch(BASE + path, options)
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`)
  return data
}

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
  ask: (question, k = 2) =>
    request('/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, k }),
    }),
  doctor: () => request('/doctor'),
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
