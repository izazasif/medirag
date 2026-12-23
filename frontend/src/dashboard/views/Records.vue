<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, auth } from '../../api'
import Person from '../parts/Person.vue'
import { apptState, fmtSlot, fmtTs, pid } from '../util'

// Look up a patient by ID: profile, appointments and test reports; doctors and admins can add reports.
const route = useRoute()
const router = useRouter()
const query = ref(route.query.id || '')
const record = ref(null)
const error = ref('')
const loading = ref(false)
const myPatients = ref([]) // quick picks: patients from the doctor's (or all) appointments
const form = reactive({ title: '', notes: '', file: null })
const fileInput = ref(null)
const uploading = ref(false)
const uploadMsg = ref('')

const parseId = (v) => Number(String(v).trim().replace(/^P-?/i, '')) || null

function search() {
  const id = parseId(query.value)
  if (!id) {
    error.value = 'Enter a patient ID, like 12 or P-0012'
    return
  }
  router.replace({ query: { id } })
}

async function load(id) {
  error.value = uploadMsg.value = ''
  record.value = null
  if (!id) return
  loading.value = true
  try {
    record.value = await api.patient(id)
    query.value = pid(id)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function upload() {
  if (!form.title.trim() || !form.file) return
  uploading.value = true
  uploadMsg.value = ''
  try {
    const { report } = await api.uploadReport(record.value.patient.id, form)
    record.value.reports.unshift(report)
    form.title = form.notes = ''
    form.file = null
    if (fileInput.value) fileInput.value.value = ''
    uploadMsg.value = 'Report saved to the patient record.'
  } catch (e) {
    error.value = e.message
  } finally {
    uploading.value = false
  }
}

async function open(r) {
  try {
    await api.openReport(r.id)
  } catch (e) {
    error.value = e.message
  }
}

async function remove(r) {
  if (!confirm(`Delete the report "${r.title}"? This can't be undone.`)) return
  try {
    await api.deleteReport(r.id)
    record.value.reports = record.value.reports.filter((x) => x.id !== r.id)
  } catch (e) {
    error.value = e.message
  }
}

const canDelete = (r) => auth.user.type === 'admin' || r.uploaded_by.id === auth.user.id
const ext = (name) => name.split('.').pop().toUpperCase()

watch(() => route.query.id, (id) => load(parseId(id || '')), { immediate: true })

onMounted(async () => {
  const { appointments } = await api.appointments().catch(() => ({ appointments: [] }))
  const seen = new Map()
  for (const a of appointments) seen.set(a.patient.id, a.patient)
  myPatients.value = [...seen.values()]
})
</script>

<template>
  <div class="page-title">
    <div>
      <h1>{{ auth.user.type === 'admin' ? 'Test reports' : 'Patient reports' }}</h1>
      <p>Look up a patient by ID to see their record and test reports. Every lookup is recorded in the audit log.</p>
    </div>
  </div>

  <section class="panel search">
    <form class="filters" @submit.prevent="search">
      <label class="field grow">Patient ID
        <input v-model="query" placeholder="e.g. 12 or P-0012" class="mono" />
      </label>
      <button class="solid" :disabled="loading">{{ loading ? 'Searching…' : 'Open record' }}</button>
    </form>
    <div v-if="myPatients.length" class="picks">
      <span class="muted">{{ auth.user.type === 'admin' ? 'Patients with bookings:' : 'My patients:' }}</span>
      <button v-for="p in myPatients" :key="p.id" class="sm" @click="router.replace({ query: { id: p.id } })">
        {{ pid(p.id) }} · {{ p.name }}
      </button>
    </div>
    <p v-if="error" class="err">{{ error }}</p>
  </section>

  <template v-if="record">
    <div class="grid cols">
      <section class="panel profile">
        <div class="panel-head"><h2>Patient</h2></div>
        <Person :user="record.patient" :sub="pid(record.patient.id)" class="big" />
        <dl class="mono">
          <dt>Email</dt><dd>{{ record.patient.email }}</dd>
          <dt>Phone</dt><dd>{{ record.patient.phone }}</dd>
          <dt>Joined</dt><dd>{{ fmtTs(record.patient.created_at) }}</dd>
          <dt>Visits</dt><dd>{{ record.appointments.length }}</dd>
          <template v-if="record.health">
            <dt>Age</dt><dd>{{ record.health.age ?? '—' }}</dd>
            <dt>Allergies</dt><dd>{{ record.health.allergies || '—' }}</dd>
            <dt>Medicines</dt><dd>{{ record.health.medications || '—' }}</dd>
            <dt>Conditions</dt><dd>{{ record.health.conditions || '—' }}</dd>
          </template>
        </dl>
      </section>

      <section class="panel">
        <div class="panel-head"><h2>Add test report</h2></div>
        <form class="upload" @submit.prevent="upload">
          <label class="field">Title <input v-model="form.title" required placeholder="e.g. Complete blood count" /></label>
          <label class="field">Notes <textarea v-model="form.notes" rows="2" placeholder="Findings, optional"></textarea></label>
          <label class="field">File (PDF, image or text, max 10 MB)
            <input ref="fileInput" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,.txt" required @change="form.file = $event.target.files[0] || null" />
          </label>
          <button class="solid" :disabled="uploading || !form.title.trim() || !form.file">{{ uploading ? 'Uploading…' : 'Save report' }}</button>
          <p v-if="uploadMsg" class="okmsg">{{ uploadMsg }}</p>
        </form>
      </section>
    </div>

    <section class="panel block">
      <div class="panel-head"><h2>Test reports · {{ record.reports.length }}</h2></div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Report</th><th>Type</th><th>Added by</th><th>Date</th><th></th></tr></thead>
          <tbody>
            <tr v-for="r in record.reports" :key="r.id">
              <td><strong>{{ r.title }}</strong><div v-if="r.notes" class="muted">{{ r.notes }}</div></td>
              <td><span class="tag info">{{ ext(r.original_name) }}</span></td>
              <td>{{ r.uploaded_by.name ? (r.uploaded_by.type === 'doctor' ? 'Dr. ' : '') + r.uploaded_by.name : '—' }}</td>
              <td class="mono">{{ fmtTs(r.created_at) }}</td>
              <td class="num actions">
                <button class="sm" @click="open(r)">Open</button>
                <button v-if="canDelete(r)" class="sm danger" @click="remove(r)">Delete</button>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="!record.reports.length" class="empty">No test reports for this patient yet.</p>
      </div>
    </section>

    <section class="panel block">
      <div class="panel-head"><h2>Appointment history</h2></div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>When</th><th>Doctor</th><th>Status</th></tr></thead>
          <tbody>
            <tr v-for="a in [...record.appointments].reverse()" :key="a.id">
              <td class="mono">{{ fmtSlot(a.start_at) }}</td>
              <td>Dr. {{ a.doctor.name }}</td>
              <td><span :class="['tag', apptState(a)]">{{ apptState(a) }}</span></td>
            </tr>
          </tbody>
        </table>
        <p v-if="!record.appointments.length" class="empty">No appointments.</p>
      </div>
    </section>
  </template>
</template>

<style scoped>
.search { margin-bottom: 16px; }
.search .filters { margin-bottom: 0; }
.grow { flex: 1; max-width: 360px; }
.picks { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 12px; }
.grid.cols { grid-template-columns: minmax(260px, 1fr) minmax(0, 1.4fr); margin-bottom: 16px; }
.profile :deep(.person .av) { width: 52px; height: 52px; font-size: 16px; }
.profile :deep(.person strong) { font-size: 17px; }
dl { display: grid; grid-template-columns: 80px 1fr; gap: 8px 12px; margin: 16px 0 0; font-size: 13px; }
dt { color: var(--d-muted); text-transform: uppercase; font-size: 11px; letter-spacing: 0.08em; padding-top: 2px; }
dd { margin: 0; overflow-wrap: anywhere; }
.upload { display: flex; flex-direction: column; gap: 12px; }
.upload button { align-self: flex-start; }
.block { margin-bottom: 16px; }
.actions { white-space: nowrap; }
.actions button + button { margin-left: 6px; }
@media (max-width: 900px) { .grid.cols { grid-template-columns: 1fr; } }
</style>
