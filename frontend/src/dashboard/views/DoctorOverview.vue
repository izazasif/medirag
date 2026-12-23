<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, auth } from '../../api'
import EventFeed from '../parts/EventFeed.vue'
import Person from '../parts/Person.vue'
import { apptState, fmtSlot, hoursLabel, nowKey, pid, todayKey } from '../util'

const appts = ref([])
const hours = ref(null)
const error = ref('')
let timer

async function load() {
  try {
    appts.value = (await api.appointments()).appointments
    error.value = ''
  } catch (e) {
    error.value = e.message
  }
}

const upcoming = computed(() => appts.value.filter((a) => apptState(a) === 'upcoming'))
const today = computed(() => appts.value.filter((a) => a.status === 'booked' && a.start_at.startsWith(todayKey())))
const patients = computed(() => new Set(appts.value.map((a) => a.patient.id)).size)
const count = (s) => appts.value.filter((a) => apptState(a) === s).length
const nextUp = computed(() => upcoming.value[0])
const isPast = (a) => a.start_at < nowKey()

onMounted(async () => {
  load()
  timer = setInterval(load, 15000)
  hours.value = await api.myHours().catch(() => null)
})
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <div class="page-title">
    <div>
      <h1>Good to see you, Dr. {{ auth.user.first_name }}</h1>
      <p>Your appointments and recent activity. Hours: {{ hours ? hoursLabel(hours) : '…' }}</p>
    </div>
    <span class="spacer"></span>
    <RouterLink to="/dashboard/schedule"><button>Set my hours</button></RouterLink>
  </div>
  <p v-if="error" class="err">{{ error }}</p>

  <div class="kpis">
    <div class="panel kpi"><div class="k-label">Today</div><div class="k-value">{{ today.length }}</div><div class="k-sub">appointments</div></div>
    <div class="panel kpi"><div class="k-label">Upcoming</div><div class="k-value">{{ upcoming.length }}</div><div class="k-sub">booked ahead</div></div>
    <div class="panel kpi"><div class="k-label">Patients</div><div class="k-value">{{ patients }}</div><div class="k-sub">have booked you</div></div>
    <div class="panel kpi"><div class="k-label">Completed</div><div class="k-value">{{ count('completed') }}</div><div class="k-sub">{{ count('cancelled') }} cancelled</div></div>
  </div>

  <div class="grid two">
    <section class="panel">
      <div class="panel-head"><h2>Today's timeline</h2></div>
      <p v-if="!today.length" class="empty">No appointments today.</p>
      <div v-for="a in today" :key="a.id" :class="['tl', { past: isPast(a) }]">
        <span class="time mono">{{ a.start_at.slice(11) }}</span>
        <span class="dot"></span>
        <Person :user="a.patient" :sub="`${pid(a.patient.id)} · ${a.patient.phone}`" />
        <RouterLink :to="`/dashboard/records?id=${a.patient.id}`"><button class="sm">Reports</button></RouterLink>
      </div>
      <div v-if="nextUp && !today.length" class="next">
        <span class="muted">Next up:</span>
        <span class="mono">{{ fmtSlot(nextUp.start_at) }}</span> with <b>{{ nextUp.patient.name }}</b>
      </div>
    </section>

    <section class="panel">
      <div class="panel-head"><h2>My activity</h2><span class="spacer"></span><span class="live">LIVE</span></div>
      <EventFeed :limit="25" />
    </section>
  </div>

  <section class="panel">
    <div class="panel-head">
      <h2>Upcoming appointments</h2><span class="spacer"></span>
      <RouterLink to="/dashboard/schedule" class="mono more">Manage →</RouterLink>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>When</th><th>Patient</th><th>Patient ID</th><th>Phone</th><th></th></tr></thead>
        <tbody>
          <tr v-for="a in upcoming.slice(0, 10)" :key="a.id">
            <td class="mono">{{ fmtSlot(a.start_at) }}</td>
            <td><Person :user="a.patient" :sub="a.patient.email" /></td>
            <td class="id">{{ pid(a.patient.id) }}</td>
            <td class="mono">{{ a.patient.phone }}</td>
            <td class="num"><RouterLink :to="`/dashboard/records?id=${a.patient.id}`"><button class="sm">Open record</button></RouterLink></td>
          </tr>
        </tbody>
      </table>
      <p v-if="!upcoming.length" class="empty">No upcoming appointments yet. Patients book you from the chat.</p>
    </div>
  </section>
</template>

<style scoped>
.grid.two { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); margin-bottom: 16px; }
.tl { display: grid; grid-template-columns: 56px 14px minmax(0, 1fr) auto; align-items: center; gap: 12px; padding: 8px 0; }
.tl.past { opacity: 0.5; }
.tl .time { color: var(--d-cyan); font-size: 13px; }
.tl .dot { width: 10px; height: 10px; border-radius: 50%; border: 2px solid var(--d-cyan); box-shadow: 0 0 8px rgba(34, 211, 238, 0.5); }
.next { margin-top: 6px; font-size: 13.5px; }
.more { font-size: 12px; text-decoration: none; }
@media (max-width: 1100px) { .grid.two { grid-template-columns: 1fr; } }
</style>
