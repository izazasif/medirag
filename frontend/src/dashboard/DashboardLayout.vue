<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, auth, avatarUrl } from '../api'
import { initials } from './util'
import './dash.css'

const route = useRoute()
const router = useRouter()
const isAdmin = computed(() => auth.user?.type === 'admin')
const menuOpen = ref(false)
const clock = ref('')
let timer
let reqTimer
const waiting = ref(0) // patient requests nobody has taken yet

async function loadWaiting() {
  const { handoffs } = await api.handoffs().catch(() => ({ handoffs: [] }))
  waiting.value = handoffs.filter((h) => h.status === 'open').length
}
watch(() => route.fullPath, loadWaiting)

const ICONS = {
  overview: 'M3 3h8v8H3zm10 0h8v5h-8zM3 13h8v8H3zm10-3h8v11h-8z',
  schedule: 'M7 2v2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-2V2h-2v2H9V2zm-2 8h14v10H5z',
  records: 'M6 2h9l5 5v15H6zm8 1.5V8h4.5M9 12h8v2H9zm0 4h8v2H9z',
  chat: 'M4 4h16v12H8l-4 4z',
  doctors: 'M12 2a5 5 0 1 1 0 10 5 5 0 0 1 0-10zm-8 20c0-4.4 3.6-8 8-8s8 3.6 8 8zM11 15h2v2h2v2h-2v2h-2v-2H9v-2h2z',
  patients: 'M9 3a4 4 0 1 1 0 8 4 4 0 0 1 0-8zm8 2a3 3 0 1 1 0 6 3 3 0 0 1 0-6zM1 20c0-3.9 3.6-7 8-7s8 3.1 8 7zm17 0c0-2-.7-3.8-1.9-5.2 3.4.3 5.9 2.5 5.9 5.2z',
  appointments: 'M4 4h16v16H4zm2 4v10h12V8zm2 2h3v3H8z',
  knowledge: 'M4 3h12l4 4v14H4zm3 6h10v2H7zm0 4h10v2H7zm0 4h6v2H7z',
  security: 'M12 2 4 5v6c0 5 3.4 9.6 8 11 4.6-1.4 8-6 8-11V5zm-1 13-4-4 1.4-1.4 2.6 2.6 5.6-5.6L18 8z',
  requests: 'M12 3a9 9 0 0 0-9 9v5a3 3 0 0 0 3 3h2v-7H5v-1a7 7 0 0 1 14 0v1h-3v7h3v1h-6v2h6a2 2 0 0 0 2-2v-9a9 9 0 0 0-9-9z',
}

const nav = computed(() =>
  isAdmin.value
    ? [
        { to: '/dashboard', label: 'Overview', icon: 'overview' },
        { to: '/dashboard/requests', label: 'Patient requests', icon: 'requests', badge: true },
        { to: '/dashboard/appointments', label: 'Appointments', icon: 'appointments' },
        { to: '/dashboard/doctors', label: 'Doctors', icon: 'doctors' },
        { to: '/dashboard/patients', label: 'Patients', icon: 'patients' },
        { to: '/dashboard/records', label: 'Test reports', icon: 'records' },
        { to: '/dashboard/knowledge', label: 'Chatbot training', icon: 'knowledge' },
        { to: '/dashboard/security', label: 'Security log', icon: 'security' },
        { to: '/dashboard/chat', label: 'Assistant chat', icon: 'chat' },
      ]
    : [
        { to: '/dashboard', label: 'Overview', icon: 'overview' },
        { to: '/dashboard/requests', label: 'Patient requests', icon: 'requests', badge: true },
        { to: '/dashboard/schedule', label: 'My schedule', icon: 'schedule' },
        { to: '/dashboard/records', label: 'Patient reports', icon: 'records' },
        { to: '/dashboard/chat', label: 'Assistant chat', icon: 'chat' },
      ],
)
const current = computed(() => nav.value.find((n) => n.to === route.path)?.label || 'Dashboard')

function tick() {
  const d = new Date()
  clock.value = `${d.toLocaleDateString([], { weekday: 'short', day: '2-digit', month: 'short' })} ${d.toLocaleTimeString([], { hour12: false })}`
}

async function logout() {
  await api.logout()
  router.replace('/')
}

onMounted(() => {
  tick()
  timer = setInterval(tick, 1000)
  loadWaiting()
  reqTimer = setInterval(loadWaiting, 15000)
})
onUnmounted(() => {
  clearInterval(timer)
  clearInterval(reqTimer)
})
</script>

<template>
  <div class="dash">
    <aside :class="['side', { open: menuOpen }]" @click="menuOpen = false">
      <RouterLink to="/" class="brand" title="Dr. Liam home">
        <span class="mark">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z" /></svg>
        </span>
        <span>LIAM<b>//</b>SOC<small>{{ isAdmin ? 'Admin console' : 'Doctor console' }}</small></span>
      </RouterLink>

      <nav>
        <RouterLink v-for="n in nav" :key="n.to" :to="n.to" :class="{ on: route.path === n.to }">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS[n.icon]" /></svg>
          {{ n.label }}
          <span v-if="n.badge && waiting" class="nav-badge" :title="`${waiting} waiting`">{{ waiting }}</span>
        </RouterLink>
      </nav>

      <div class="secure">
        <span class="live">SECURE SESSION</span>
        <p>Role-based access · every record view is audited</p>
      </div>
    </aside>

    <div class="body">
      <header class="top">
        <button class="burger" aria-label="Menu" @click="menuOpen = !menuOpen">☰</button>
        <div class="crumb mono"><span>{{ isAdmin ? 'admin' : 'doctor' }}</span> / {{ current.toLowerCase() }}</div>
        <span class="clock mono">{{ clock }}</span>
        <div class="me person">
          <img v-if="avatarUrl(auth.user)" :src="avatarUrl(auth.user)" alt="" class="av" />
          <span v-else class="av">{{ initials(`${auth.user.first_name} ${auth.user.last_name || ''}`) }}</span>
          <span class="meta">
            <strong>{{ isAdmin ? '' : 'Dr. ' }}{{ auth.user.first_name }} {{ auth.user.last_name }}</strong>
            <small class="mono">{{ auth.user.type.toUpperCase() }} · UID {{ auth.user.id }}</small>
          </span>
        </div>
        <button class="sm" @click="logout">Log out</button>
      </header>
      <main class="content">
        <RouterView />
      </main>
    </div>
  </div>
</template>

<style scoped>
.side {
  position: sticky; top: 0; height: 100vh; display: flex; flex-direction: column; gap: 18px; padding: 18px 14px;
  background: rgba(5, 9, 16, 0.92); border-right: 1px solid var(--d-line); backdrop-filter: blur(10px); z-index: 20;
}
.brand { display: flex; align-items: center; gap: 10px; text-decoration: none; color: var(--d-text); font: 700 17px var(--mono); padding: 4px 6px; }
.brand b { color: var(--d-cyan); }
.brand small { display: block; font: 500 10.5px var(--mono); color: var(--d-muted); letter-spacing: 0.12em; text-transform: uppercase; }
.mark {
  width: 36px; height: 36px; border-radius: 6px; display: grid; place-items: center; flex: none;
  border: 1px solid var(--d-line-strong); background: var(--d-cyan-soft); box-shadow: 0 0 18px rgba(34, 211, 238, 0.2);
}
.mark svg { width: 18px; fill: var(--d-cyan); }
nav { display: flex; flex-direction: column; gap: 2px; }
nav a {
  display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 4px; text-decoration: none;
  color: var(--d-muted); font-size: 14px; border-left: 2px solid transparent; transition: all 0.15s;
}
nav a svg { width: 18px; fill: currentColor; flex: none; }
nav a:hover { color: var(--d-text); background: rgba(34, 211, 238, 0.05); }
.nav-badge {
  margin-left: auto; min-width: 20px; height: 20px; padding: 0 6px; border-radius: 10px; display: grid; place-items: center;
  background: #dc3c3d; color: #fff; font: 700 11px var(--mono); box-shadow: 0 0 12px rgba(220, 60, 61, 0.6);
}
nav a.on { color: var(--d-cyan); background: var(--d-cyan-soft); border-left-color: var(--d-cyan); }
.secure { margin-top: auto; padding: 12px; border: 1px solid var(--d-line); border-radius: 4px; background: rgba(10, 172, 35, 0.05); }
.secure p { margin: 6px 0 0; font-size: 11.5px; color: var(--d-muted); line-height: 1.4; }

.body { min-width: 0; display: flex; flex-direction: column; }
.top {
  position: sticky; top: 0; z-index: 10; height: 64px; display: flex; align-items: center; gap: 16px; padding: 0 24px;
  background: rgba(5, 9, 16, 0.85); border-bottom: 1px solid var(--d-line); backdrop-filter: blur(10px);
}
.crumb { color: var(--d-muted); font-size: 13px; flex: 1; }
.crumb span { color: var(--d-cyan); }
.clock { color: var(--d-text); font-size: 13px; padding: 5px 10px; border: 1px solid var(--d-line); border-radius: 4px; }
.burger { display: none; }
.content { padding: 24px; min-width: 0; }

@media (max-width: 960px) {
  .side { position: fixed; left: 0; top: 0; width: 250px; transform: translateX(-100%); transition: transform 0.2s; }
  .side.open { transform: none; }
  .burger { display: block; }
  .clock, .me .meta { display: none; }
  .content { padding: 16px; }
}
</style>
