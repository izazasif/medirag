<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../../api'
import Person from '../parts/Person.vue'
import { ago, downloadCsv, fmtTs, hoursLabel, pid } from '../util'

// Admin list of doctors or patients.
const props = defineProps({ type: { type: String, required: true } })
const router = useRouter()
const users = ref([])
const q = ref('')
const error = ref('')
const loading = ref(true)
const isDoctor = computed(() => props.type === 'doctor')

const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  if (!s) return users.value
  return users.value.filter((u) =>
    [u.name, u.email, u.phone, String(u.id), pid(u.id)].some((v) => v.toLowerCase().includes(s)),
  )
})

async function load() {
  loading.value = true
  try {
    users.value = (await api.adminUsers(props.type)).users
    error.value = ''
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

function exportCsv() {
  downloadCsv(`${props.type}s.csv`, shown.value.map((u) => ({
    id: isDoctor.value ? u.id : pid(u.id), name: u.name, email: u.email, phone: u.phone,
    joined: fmtTs(u.created_at), appointments: u.appointments, upcoming: u.upcoming,
    ...(isDoctor.value ? { specialty: u.specialty || 'General medicine', hours: hoursLabel(u.hours) } : { chats: u.conversations, reports: u.reports }),
    last_seen: fmtTs(u.last_seen),
  })))
}

// Admin password reset: the admin sets a new password and passes it to the person.
const resetFor = ref(null)
const newPassword = ref('')
const resetBusy = ref(false)
const resetError = ref('')
const resetDone = ref('')

function openReset(u) {
  resetFor.value = u
  newPassword.value = ''
  resetError.value = resetDone.value = ''
}

function generatePassword() {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789'
  const bytes = crypto.getRandomValues(new Uint32Array(10))
  newPassword.value = Array.from(bytes, (b) => chars[b % chars.length]).join('')
}

async function saveReset() {
  resetError.value = ''
  resetBusy.value = true
  try {
    await api.adminSetPassword(resetFor.value.id, newPassword.value)
    resetDone.value = newPassword.value
  } catch (e) {
    resetError.value = e.message
  } finally {
    resetBusy.value = false
  }
}

function openRow(u) {
  if (!isDoctor.value) router.push(`/dashboard/records?id=${u.id}`)
}

watch(() => props.type, load, { immediate: true })
</script>

<template>
  <div class="page-title">
    <div>
      <h1>{{ isDoctor ? 'Doctors' : 'Patients' }}</h1>
      <p>
        {{ users.length }} registered.
        {{ isDoctor ? 'Hours are set by each doctor from their dashboard.' : 'Click a patient to open their record and test reports.' }}
      </p>
    </div>
    <span class="spacer"></span>
    <input v-model="q" :placeholder="`Search ${type}s by name, email, phone, ID`" class="search" />
    <button :disabled="!shown.length" @click="exportCsv">Export CSV</button>
  </div>
  <p v-if="error" class="err">{{ error }}</p>

  <section class="panel">
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>ID</th><th>{{ isDoctor ? 'Doctor' : 'Patient' }}</th><th>Phone</th>
            <th v-if="isDoctor">Hours</th>
            <th class="num">Appts</th><th class="num">Upcoming</th>
            <th v-if="!isDoctor" class="num">Chats</th><th v-if="!isDoctor" class="num">Reports</th>
            <th>Joined</th><th>Last active</th><th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in shown" :key="u.id" :class="{ clickable: !isDoctor }" @click="openRow(u)">
            <td class="id">{{ isDoctor ? `D-${String(u.id).padStart(4, '0')}` : pid(u.id) }}</td>
            <td><Person :user="u" :prefix="isDoctor ? 'Dr. ' : ''" :sub="isDoctor ? `${u.specialty || 'General medicine'} · ${u.email}` : u.email" /></td>
            <td class="mono">{{ u.phone }}</td>
            <td v-if="isDoctor" class="mono small">{{ hoursLabel(u.hours) }}</td>
            <td class="num">{{ u.appointments }}</td>
            <td class="num">{{ u.upcoming }}</td>
            <td v-if="!isDoctor" class="num">{{ u.conversations }}</td>
            <td v-if="!isDoctor" class="num">{{ u.reports }}</td>
            <td class="mono small">{{ fmtTs(u.created_at) }}</td>
            <td class="mono small">{{ ago(u.last_seen) }}</td>
            <td><button class="sm" @click.stop="openReset(u)">Reset password</button></td>
          </tr>
        </tbody>
      </table>
      <p v-if="!loading && !shown.length" class="empty">{{ q ? 'No matches.' : `No ${type}s registered yet.` }}</p>
    </div>
  </section>

  <div v-if="resetFor" class="overlay" @click.self="resetFor = null">
    <form class="panel dialog" @submit.prevent="saveReset">
      <h2>Reset password</h2>
      <p class="who">{{ isDoctor ? 'Dr. ' : '' }}{{ resetFor.name }} · <span class="mono">{{ resetFor.email }}</span></p>
      <template v-if="!resetDone">
        <p class="hint">Set a new password and give it to them in person or by phone. They are logged out everywhere.</p>
        <div class="pw">
          <input v-model="newPassword" class="mono" required minlength="6" autocomplete="off" placeholder="New password (min 6)" />
          <button type="button" @click="generatePassword">Generate</button>
        </div>
        <p v-if="resetError" class="err">{{ resetError }}</p>
        <div class="row">
          <button type="button" @click="resetFor = null">Cancel</button>
          <button class="solid" :disabled="resetBusy || newPassword.length < 6">{{ resetBusy ? 'Saving…' : 'Set password' }}</button>
        </div>
      </template>
      <template v-else>
        <p class="done">✓ Password changed. Their new password is:</p>
        <code class="newpw">{{ resetDone }}</code>
        <p class="hint">This is the only time it is shown. Ask them to keep it private.</p>
        <div class="row"><button type="button" class="solid" @click="resetFor = null">Done</button></div>
      </template>
    </form>
  </div>
</template>

<style scoped>
.search { min-width: 280px; }
.small { font-size: 12px; white-space: nowrap; }
.overlay { position: fixed; inset: 0; z-index: 50; display: grid; place-items: center; background: rgba(2, 6, 12, 0.72); backdrop-filter: blur(3px); }
.dialog { width: min(440px, calc(100vw - 32px)); display: flex; flex-direction: column; gap: 12px; padding: 22px; }
.dialog h2 { margin: 0; font-size: 17px; }
.who { margin: 0; color: var(--d-text); font-size: 13.5px; }
.hint { margin: 0; color: var(--d-muted); font-size: 12.5px; line-height: 1.5; }
.pw { display: flex; gap: 8px; }
.pw input { flex: 1; min-width: 0; }
.row { display: flex; justify-content: flex-end; gap: 8px; margin-top: 4px; }
.done { margin: 0; color: var(--st-good); font-weight: 600; font-size: 14px; }
.newpw { display: block; padding: 12px; border: 1px dashed var(--d-line-strong); border-radius: 6px; font-size: 18px; letter-spacing: 0.08em; text-align: center; color: var(--d-cyan); user-select: all; }
</style>
