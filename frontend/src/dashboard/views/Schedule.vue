<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { api, auth } from '../../api'
import Person from '../parts/Person.vue'
import { apptState, DAY_NAMES, fmtDay, pid } from '../util'

const specialties = ref([])
const specialty = ref('')
const specMsg = ref('')

async function saveSpecialty() {
  specMsg.value = ''
  try {
    const { user } = await api.setMyProfile({ specialty: specialty.value })
    auth.user.specialty = user.specialty
    specMsg.value = 'Saved. Symptom checks now suggest you for ' + user.specialty + '.'
  } catch (e) {
    err.value = e.message
  }
}

const hours = reactive({ days: [], start_time: '09:00', end_time: '17:00', slot_minutes: 30 })
const saving = ref(false)
const msg = ref('')
const err = ref('')
const appts = ref([])
const tab = ref('upcoming')

const slotsPerDay = computed(() => {
  const [sh, sm] = hours.start_time.split(':').map(Number)
  const [eh, em] = hours.end_time.split(':').map(Number)
  return Math.max(0, Math.floor((eh * 60 + em - sh * 60 - sm) / hours.slot_minutes))
})

const shown = computed(() => {
  const list = appts.value.filter((a) => apptState(a) === tab.value)
  return tab.value === 'upcoming' ? list : [...list].reverse()
})
const byDay = computed(() => {
  const groups = {}
  for (const a of shown.value) (groups[a.start_at.slice(0, 10)] ||= []).push(a)
  return Object.entries(groups)
})

function toggleDay(d) {
  hours.days = hours.days.includes(d) ? hours.days.filter((x) => x !== d) : [...hours.days, d].sort()
}

async function save() {
  msg.value = err.value = ''
  saving.value = true
  try {
    Object.assign(hours, await api.setMyHours({ ...hours }))
    msg.value = 'Saved. Patients now see these times when booking in the chat.'
  } catch (e) {
    err.value = e.message
  } finally {
    saving.value = false
  }
}

async function load() {
  appts.value = (await api.appointments()).appointments
}

async function cancel(a) {
  if (!confirm(`Cancel ${a.patient.name}'s appointment on ${fmtDay(a.start_at.slice(0, 10))} at ${a.start_at.slice(11)}?`)) return
  try {
    Object.assign(a, (await api.cancelAppointment(a.id)).appointment)
  } catch (e) {
    err.value = e.message
  }
}

onMounted(async () => {
  load().catch((e) => (err.value = e.message))
  specialty.value = auth.user.specialty || 'General medicine'
  specialties.value = (await api.specialties().catch(() => ({ specialties: [specialty.value] }))).specialties
  Object.assign(hours, await api.myHours().catch(() => ({})))
})
</script>

<template>
  <div class="page-title">
    <div>
      <h1>My schedule</h1>
      <p>Set when patients can book you, and manage your appointments.</p>
    </div>
  </div>

  <section class="panel hours">
    <div class="panel-head"><h2>Specialty</h2></div>
    <div class="filters">
      <label class="field">My specialty
        <select v-model="specialty">
          <option v-for="s in specialties" :key="s" :value="s">{{ s }}</option>
        </select>
      </label>
      <button class="solid" @click="saveSpecialty">Save specialty</button>
    </div>
    <p class="muted">Symptom assessments suggest you to patients whose symptoms match this specialty.</p>
    <p v-if="specMsg" class="okmsg">{{ specMsg }}</p>
  </section>

  <section class="panel hours">
    <div class="panel-head"><h2>Appointment hours</h2></div>
    <div class="days">
      <button v-for="(n, d) in DAY_NAMES" :key="d" type="button" :class="{ solid: hours.days.includes(d) }" @click="toggleDay(d)">
        {{ n }}
      </button>
    </div>
    <div class="filters">
      <label class="field">From <input v-model="hours.start_time" type="time" step="900" /></label>
      <label class="field">To <input v-model="hours.end_time" type="time" step="900" /></label>
      <label class="field">Slot length
        <select v-model.number="hours.slot_minutes">
          <option v-for="m in [15, 20, 30, 45, 60]" :key="m" :value="m">{{ m }} min</option>
        </select>
      </label>
      <button class="solid" :disabled="saving" @click="save">{{ saving ? 'Saving…' : 'Save hours' }}</button>
    </div>
    <p class="muted mono">= {{ slotsPerDay }} slots per day × {{ hours.days.length }} days = {{ slotsPerDay * hours.days.length }} bookable slots a week</p>
    <p v-if="msg" class="okmsg">{{ msg }}</p>
    <p v-if="err" class="err">{{ err }}</p>
  </section>

  <section class="panel">
    <div class="panel-head">
      <h2>Appointments</h2><span class="spacer"></span>
      <button v-for="t in ['upcoming', 'completed', 'cancelled']" :key="t" :class="['sm', { solid: tab === t }]" @click="tab = t">
        {{ t }}
      </button>
    </div>
    <p v-if="!byDay.length" class="empty">Nothing here.</p>
    <div v-for="[day, list] in byDay" :key="day" class="day">
      <h3 class="mono">{{ fmtDay(day) }} <span>· {{ list.length }}</span></h3>
      <div v-for="a in list" :key="a.id" class="row">
        <span class="time mono">{{ a.start_at.slice(11) }}</span>
        <Person :user="a.patient" :sub="`${a.patient.phone} · ${a.patient.email}`" />
        <span class="id">{{ pid(a.patient.id) }}</span>
        <span :class="['tag', apptState(a)]">{{ apptState(a) }}</span>
        <RouterLink :to="`/dashboard/records?id=${a.patient.id}`"><button class="sm">Reports</button></RouterLink>
        <button v-if="apptState(a) === 'upcoming'" class="sm danger" @click="cancel(a)">Cancel</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.hours { margin-bottom: 16px; }
.days { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
.days button { min-width: 58px; }
.day h3 { font-size: 12px; color: var(--d-cyan); letter-spacing: 0.08em; text-transform: uppercase; margin: 14px 0 6px; }
.day h3 span { color: var(--d-muted); }
.row { display: grid; grid-template-columns: 56px minmax(0, 1fr) 70px 96px auto auto; gap: 12px; align-items: center; padding: 8px 0; border-bottom: 1px dashed var(--d-line); }
.time { color: var(--d-text); font-size: 14px; }
@media (max-width: 800px) { .row { grid-template-columns: 50px minmax(0, 1fr) auto; } .row .id, .row .tag { display: none; } }
</style>
