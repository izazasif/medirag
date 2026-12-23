<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '../../api'
import Person from '../parts/Person.vue'
import { apptState, downloadCsv, fmtSlot, pid } from '../util'

const appts = ref([])
const error = ref('')
const status = ref('all')
const doctor = ref('')
const from = ref('')
const to = ref('')
const q = ref('')

const doctors = computed(() => {
  const m = new Map()
  for (const a of appts.value) m.set(a.doctor.id, a.doctor.name)
  return [...m.entries()].sort((a, b) => a[1].localeCompare(b[1]))
})

const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return appts.value
    .filter((a) => status.value === 'all' || apptState(a) === status.value)
    .filter((a) => !doctor.value || a.doctor.id === Number(doctor.value))
    .filter((a) => !from.value || a.start_at.slice(0, 10) >= from.value)
    .filter((a) => !to.value || a.start_at.slice(0, 10) <= to.value)
    .filter((a) => !s || [a.patient.name, a.patient.email, a.patient.phone, pid(a.patient.id), String(a.id)].some((v) => v.toLowerCase().includes(s)))
    .sort((a, b) => b.start_at.localeCompare(a.start_at))
})

const totals = computed(() => {
  const t = { upcoming: 0, completed: 0, cancelled: 0 }
  for (const a of shown.value) t[apptState(a)]++
  return t
})

async function load() {
  try {
    appts.value = (await api.appointments()).appointments
  } catch (e) {
    error.value = e.message
  }
}

async function cancel(a) {
  if (!confirm(`Cancel booking #${a.id} (${a.patient.name} with Dr. ${a.doctor.name})?`)) return
  try {
    Object.assign(a, (await api.cancelAppointment(a.id)).appointment)
  } catch (e) {
    error.value = e.message
  }
}

function exportCsv() {
  downloadCsv('appointments.csv', shown.value.map((a) => ({
    booking: a.id, date: a.start_at.slice(0, 10), time: a.start_at.slice(11), status: apptState(a),
    doctor: a.doctor.name, patient_id: pid(a.patient.id), patient: a.patient.name, phone: a.patient.phone, email: a.patient.email,
  })))
}

function reset() {
  status.value = 'all'
  doctor.value = from.value = to.value = q.value = ''
}

onMounted(load)
</script>

<template>
  <div class="page-title">
    <div>
      <h1>Appointment report</h1>
      <p>Every booking across all doctors. Filter, then export what you see.</p>
    </div>
    <span class="spacer"></span>
    <button :disabled="!shown.length" @click="exportCsv">Export CSV</button>
  </div>
  <p v-if="error" class="err">{{ error }}</p>

  <div class="kpis">
    <div class="panel kpi"><div class="k-label">Showing</div><div class="k-value">{{ shown.length }}</div><div class="k-sub">of {{ appts.length }} bookings</div></div>
    <div class="panel kpi"><div class="k-label">Upcoming</div><div class="k-value">{{ totals.upcoming }}</div></div>
    <div class="panel kpi"><div class="k-label">Completed</div><div class="k-value">{{ totals.completed }}</div></div>
    <div class="panel kpi"><div class="k-label">Cancelled</div><div class="k-value">{{ totals.cancelled }}</div>
      <div class="k-sub">{{ shown.length ? Math.round((totals.cancelled / shown.length) * 100) : 0 }}% cancel rate</div></div>
  </div>

  <section class="panel">
    <div class="filters">
      <label class="field">Status
        <select v-model="status">
          <option value="all">All</option><option value="upcoming">Upcoming</option>
          <option value="completed">Completed</option><option value="cancelled">Cancelled</option>
        </select>
      </label>
      <label class="field">Doctor
        <select v-model="doctor">
          <option value="">All doctors</option>
          <option v-for="[id, name] in doctors" :key="id" :value="id">Dr. {{ name }}</option>
        </select>
      </label>
      <label class="field">From <input v-model="from" type="date" /></label>
      <label class="field">To <input v-model="to" type="date" /></label>
      <label class="field grow">Patient <input v-model="q" placeholder="Name, phone, email or P-ID" /></label>
      <button class="sm" @click="reset">Reset</button>
    </div>

    <div class="table-wrap">
      <table>
        <thead><tr><th>#</th><th>When</th><th>Doctor</th><th>Patient</th><th>Patient ID</th><th>Status</th><th></th></tr></thead>
        <tbody>
          <tr v-for="a in shown" :key="a.id">
            <td class="mono">{{ a.id }}</td>
            <td class="mono">{{ fmtSlot(a.start_at) }}</td>
            <td><Person :user="a.doctor" prefix="Dr. " /></td>
            <td><Person :user="a.patient" :sub="a.patient.phone" /></td>
            <td class="id"><RouterLink :to="`/dashboard/records?id=${a.patient.id}`">{{ pid(a.patient.id) }}</RouterLink></td>
            <td><span :class="['tag', apptState(a)]">{{ apptState(a) }}</span></td>
            <td class="num"><button v-if="apptState(a) === 'upcoming'" class="sm danger" @click="cancel(a)">Cancel</button></td>
          </tr>
        </tbody>
      </table>
      <p v-if="!shown.length" class="empty">No appointments match.</p>
    </div>
  </section>
</template>

<style scoped>
.grow { flex: 1; min-width: 200px; }
</style>
