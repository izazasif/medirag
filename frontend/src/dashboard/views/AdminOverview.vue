<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api } from '../../api'
import ApptChart from '../parts/ApptChart.vue'
import EventFeed from '../parts/EventFeed.vue'
import Person from '../parts/Person.vue'
import { fmtSlot, nowKey } from '../util'

const ov = ref(null)
const appts = ref([])
const error = ref('')
let timer

async function load() {
  try {
    const [o, a] = await Promise.all([api.adminOverview(), api.appointments()])
    ov.value = o
    appts.value = a.appointments
    error.value = ''
  } catch (e) {
    error.value = e.message
  }
}

const next = computed(() => appts.value.filter((a) => a.status === 'booked' && a.start_at >= nowKey()).slice(0, 8))

// Overall posture from the last 24h of audit events.
const posture = computed(() => {
  const e = ov.value?.events_24h || {}
  if (e.alert) return { cls: 'alert', icon: '■', word: 'ELEVATED', note: `${e.alert} alert(s) in the last 24h, such as blocked logins` }
  if (e.warn > 3) return { cls: 'warn', icon: '▲', word: 'GUARDED', note: `${e.warn} warnings in the last 24h` }
  return { cls: 'good', icon: '●', word: 'NOMINAL', note: 'No unusual activity in the last 24h' }
})

onMounted(() => {
  load()
  timer = setInterval(load, 15000)
})
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <div class="page-title">
    <div>
      <h1>Command overview</h1>
      <p>Everything happening across Dr. Liam, refreshed every 15 seconds.</p>
    </div>
  </div>
  <p v-if="error" class="err">{{ error }}</p>

  <template v-if="ov">
    <div class="kpis eight">
      <div class="panel kpi"><div class="k-label">Patients</div><div class="k-value">{{ ov.users.patient }}</div><div class="k-sub">registered</div></div>
      <div class="panel kpi"><div class="k-label">Doctors</div><div class="k-value">{{ ov.users.doctor }}</div><div class="k-sub">taking bookings</div></div>
      <div class="panel kpi"><div class="k-label">Today</div><div class="k-value">{{ ov.appointments.today }}</div><div class="k-sub">appointments</div></div>
      <div class="panel kpi"><div class="k-label">Upcoming</div><div class="k-value">{{ ov.appointments.upcoming }}</div><div class="k-sub">{{ ov.appointments.completed }} completed · {{ ov.appointments.cancelled }} cancelled</div></div>
      <div class="panel kpi"><div class="k-label">Chatbot</div><div class="k-value">{{ ov.documents }}</div><div class="k-sub">training files · {{ ov.chunks }} chunks</div></div>
      <div class="panel kpi"><div class="k-label">Chats</div><div class="k-value">{{ ov.conversations }}</div><div class="k-sub">{{ ov.messages }} messages</div></div>
      <div class="panel kpi"><div class="k-label">Sessions</div><div class="k-value">{{ ov.active_sessions }}</div><div class="k-sub">users logged in</div></div>
      <div class="panel kpi"><div class="k-label">Test reports</div><div class="k-value">{{ ov.reports }}</div><div class="k-sub">on file</div></div>
    </div>

    <div class="grid two">
      <section class="panel">
        <div class="panel-head"><h2>Appointments · 14 days back / 14 ahead</h2></div>
        <ApptChart :days="ov.per_day" />
      </section>

      <section class="panel posture">
        <div class="panel-head"><h2>Security posture</h2></div>
        <div :class="['state', posture.cls]">
          <span class="big mono">{{ posture.icon }} {{ posture.word }}</span>
          <span class="muted">{{ posture.note }}</span>
        </div>
        <div class="levels">
          <div><span class="tag info">● Info</span><b class="mono">{{ ov.events_24h.info }}</b></div>
          <div><span class="tag warn">▲ Warn</span><b class="mono">{{ ov.events_24h.warn }}</b></div>
          <div><span class="tag alert">■ Alert</span><b class="mono">{{ ov.events_24h.alert }}</b></div>
        </div>
        <RouterLink to="/dashboard/security" class="mono more">Open security log →</RouterLink>
      </section>
    </div>

    <div class="grid two">
      <section class="panel">
        <div class="panel-head"><h2>Live activity</h2><span class="spacer"></span><span class="live">LIVE</span></div>
        <EventFeed :limit="30" />
      </section>
      <section class="panel">
        <div class="panel-head">
          <h2>Next appointments</h2><span class="spacer"></span>
          <RouterLink to="/dashboard/appointments" class="mono more">All →</RouterLink>
        </div>
        <p v-if="!next.length" class="empty">No upcoming appointments.</p>
        <div v-for="a in next" :key="a.id" class="appt">
          <span class="when mono">{{ fmtSlot(a.start_at) }}</span>
          <Person :user="a.patient" :sub="`with Dr. ${a.doctor.name}`" />
        </div>
      </section>
    </div>
  </template>
</template>

<style scoped>
.grid.two { grid-template-columns: minmax(0, 2fr) minmax(280px, 1fr); margin-bottom: 16px; }
.state { display: flex; flex-direction: column; gap: 6px; padding: 14px; border-radius: 4px; border: 1px solid; margin-bottom: 14px; }
.state .big { font-size: 22px; font-weight: 700; letter-spacing: 0.08em; }
.state.good { border-color: rgba(10, 172, 35, 0.5); background: rgba(10, 172, 35, 0.08); color: #4ade80; }
.state.warn { border-color: rgba(251, 179, 21, 0.5); background: rgba(251, 179, 21, 0.07); color: var(--st-warn); }
.state.alert { border-color: rgba(220, 60, 61, 0.6); background: rgba(220, 60, 61, 0.1); color: #f87171; }
.levels { display: flex; flex-direction: column; gap: 8px; }
.levels div { display: flex; align-items: center; justify-content: space-between; padding: 6px 0; border-bottom: 1px dashed var(--d-line); }
.levels b { font-size: 16px; }
.more { font-size: 12px; text-decoration: none; display: inline-block; margin-top: 12px; }
.panel-head .more { margin-top: 0; }
.appt { display: flex; align-items: center; gap: 14px; padding: 8px 0; border-bottom: 1px dashed var(--d-line); }
.when { font-size: 12px; color: var(--d-cyan); min-width: 128px; }
.kpis.eight { grid-template-columns: repeat(4, minmax(0, 1fr)); }
@media (max-width: 1100px) { .grid.two { grid-template-columns: 1fr; } }
@media (max-width: 700px) { .kpis.eight { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
