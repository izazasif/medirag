<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, auth, avatarUrl } from './api'

const route = useRoute()
const router = useRouter()
const initials = computed(() =>
  ((auth.user?.first_name?.[0] || '') + (auth.user?.last_name?.[0] || '')).toUpperCase(),
)

async function logout() {
  await api.logout()
  router.replace('/')
}
</script>

<template>
  <!-- The dashboard (doctors, admins) and the home page bring their own layout. -->
  <RouterView v-if="route.meta.dashboard || route.meta.bare" />

  <!-- Patients and the login page -->
  <div v-else class="patient-app">
    <header class="topbar">
      <RouterLink to="/" class="brand">
        <span class="logo">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z" /></svg>
        </span>
        <span>Dr.<em>Liam</em></span>
      </RouterLink>
      <nav v-if="auth.user">
        <span class="user" :title="auth.user.email">
          <img v-if="avatarUrl(auth.user)" :src="avatarUrl(auth.user)" alt="" />
          <span v-else class="initials">{{ initials }}</span>
          <span class="uname">{{ auth.user.first_name }} <small>Patient ID P-{{ String(auth.user.id).padStart(4, '0') }}</small></span>
        </span>
        <RouterLink to="/" class="home">Home</RouterLink>
        <button class="logout" @click="logout">Log out</button>
      </nav>
    </header>
    <main class="wide"><RouterView /></main>
  </div>
</template>

<style>
/* Patient area: light clinical theme, same palette as the home page. */
.patient-app { min-height: 100vh; background: linear-gradient(160deg, #eef8f7 0%, #f4f8fb 45%, #eef4fa 100%); color: #1f3550; color-scheme: light; }
.patient-app .topbar { height: 68px; background: rgba(255, 255, 255, 0.92); border-bottom: 1px solid #e1e9f1; box-shadow: 0 6px 24px -20px rgba(11, 37, 69, 0.4); }
.patient-app .brand { color: #0b2545; font-weight: 800; font-size: 20px; }
.patient-app .brand em { color: #0d8a8a; }
.patient-app .logo { width: 38px; height: 38px; border-radius: 11px; background: linear-gradient(135deg, #12a5a0, #0b6f8f); }
.patient-app .topbar nav { display: flex; align-items: center; gap: 6px; }
.patient-app .topbar .user { border-left-color: #e1e9f1; }
.patient-app .topbar .uname { color: #0b2545; }
.patient-app .topbar .uname small { color: #6b7f95; text-transform: none; }
.patient-app .topbar .initials { background: linear-gradient(135deg, #12a5a0, #0b6f8f); }
.patient-app .topbar .home { color: #4a5d73; font-size: 14px; font-weight: 600; text-decoration: none; padding: 8px 12px; border-radius: 9px; margin-left: 10px; }
.patient-app .topbar .home:hover { color: #0d8a8a; background: #e3f4f3; }
.patient-app .topbar .logout { background: #fff; color: #0b2545; border: 1.5px solid #c9d6e3; font-weight: 600; border-radius: 10px; padding: 7px 14px; margin-left: 4px; }
.patient-app .topbar .logout:hover { border-color: #0d8a8a; color: #0d8a8a; }
</style>
