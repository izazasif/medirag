<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api } from '../../api'
import { downloadCsv, fmtTs, LEVELS } from '../util'

const events = ref([])
const level = ref('all')
const kind = ref('')
const q = ref('')
const live = ref(true)
const error = ref('')
let timer

const kinds = computed(() => [...new Set(events.value.map((e) => e.kind))].sort())
const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return events.value
    .filter((e) => level.value === 'all' || e.level === level.value)
    .filter((e) => !kind.value || e.kind === kind.value)
    .filter((e) => !s || [e.detail, e.ip || '', e.user?.name || ''].some((v) => v.toLowerCase().includes(s)))
})
const counts = computed(() => {
  const c = { info: 0, warn: 0, alert: 0 }
  for (const e of events.value) c[e.level]++
  return c
})

async function load() {
  try {
    events.value = (await api.events(500)).events
    error.value = ''
  } catch (e) {
    error.value = e.message
  }
}

function toggleLive() {
  live.value = !live.value
  clearInterval(timer)
  if (live.value) timer = setInterval(load, 5000)
}

function exportCsv() {
  downloadCsv('security-log.csv', shown.value.map((e) => ({
    time: fmtTs(e.ts), level: e.level, event: e.kind, user: e.user?.name || '', role: e.user?.type || '', ip: e.ip || '', detail: e.detail,
  })))
}

onMounted(() => {
  load()
  timer = setInterval(load, 5000)
})
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <div class="page-title">
    <div>
      <h1>Security log</h1>
      <p>Logins, failed logins, lockouts, bookings, record access and file changes. The latest 500 events.</p>
    </div>
    <span class="spacer"></span>
    <button :class="{ solid: live }" @click="toggleLive">{{ live ? '● Live' : 'Paused' }}</button>
    <button :disabled="!shown.length" @click="exportCsv">Export CSV</button>
  </div>
  <p v-if="error" class="err">{{ error }}</p>

  <div class="kpis">
    <button v-for="(m, l) in LEVELS" :key="l" :class="['panel', 'kpi', 'lvl', l, { on: level === l }]" @click="level = level === l ? 'all' : l">
      <div class="k-label">{{ m.icon }} {{ m.label }}</div>
      <div class="k-value">{{ counts[l] }}</div>
      <div class="k-sub">{{ level === l ? 'filtering · click to clear' : 'click to filter' }}</div>
    </button>
  </div>

  <section class="panel">
    <div class="filters">
      <label class="field">Event
        <select v-model="kind">
          <option value="">All events</option>
          <option v-for="k in kinds" :key="k" :value="k">{{ k }}</option>
        </select>
      </label>
      <label class="field grow">Search <input v-model="q" placeholder="Detail, user or IP address" /></label>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Time</th><th>Level</th><th>Event</th><th>User</th><th>IP</th><th>Detail</th></tr></thead>
        <tbody>
          <tr v-for="e in shown" :key="e.id">
            <td class="mono nowrap">{{ fmtTs(e.ts) }}</td>
            <td><span :class="['tag', e.level]">{{ LEVELS[e.level].icon }} {{ LEVELS[e.level].label }}</span></td>
            <td class="mono">{{ e.kind }}</td>
            <td>{{ e.user ? `${e.user.name} (${e.user.type})` : '—' }}</td>
            <td class="mono">{{ e.ip || '—' }}</td>
            <td>{{ e.detail }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="!shown.length" class="empty">No events match.</p>
    </div>
  </section>
</template>

<style scoped>
.grow { flex: 1; min-width: 220px; }
.nowrap { white-space: nowrap; font-size: 12px; }
.lvl { text-align: left; font: inherit; letter-spacing: normal; color: inherit; cursor: pointer; }
.lvl.info .k-label { color: var(--d-cyan); }
.lvl.warn .k-label { color: var(--st-warn); }
.lvl.alert .k-label { color: #f87171; }
.lvl.on { box-shadow: inset 0 0 0 1px var(--d-cyan), 0 0 18px rgba(34, 211, 238, 0.15); }
</style>
