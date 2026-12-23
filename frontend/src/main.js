import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import ChatPage from './pages/ChatPage.vue'
import LoginPage from './pages/LoginPage.vue'
import LandingPage from './pages/LandingPage.vue'
import DashboardLayout from './dashboard/DashboardLayout.vue'
import Overview from './dashboard/views/Overview.vue'
import Schedule from './dashboard/views/Schedule.vue'
import Records from './dashboard/views/Records.vue'
import Users from './dashboard/views/Users.vue'
import AppointmentsReport from './dashboard/views/AppointmentsReport.vue'
import Knowledge from './dashboard/views/Knowledge.vue'
import Security from './dashboard/views/Security.vue'
import Requests from './dashboard/views/Requests.vue'
import { api, auth } from './api'
import { homeFor } from './dashboard/util'
import './style.css'

const ADMIN = ['admin']
const DOCTOR = ['doctor']
const STAFF = ['doctor', 'admin']

const router = createRouter({
  history: createWebHistory(),
  routes: [
    // Public home page: anyone, logged in or not.
    { path: '/', component: LandingPage, meta: { public: true, bare: true } },
    { path: '/login', component: LoginPage, meta: { public: true, guestOnly: true, bare: true } },
    // Patients get the chat.
    { path: '/chat', component: ChatPage, meta: { roles: ['patient'] } },
    // Doctors and admins get the dashboard; each child names who may open it.
    {
      path: '/dashboard',
      component: DashboardLayout,
      meta: { roles: STAFF, dashboard: true },
      children: [
        { path: '', component: Overview },
        { path: 'schedule', component: Schedule, meta: { roles: DOCTOR } },
        { path: 'records', component: Records },
        { path: 'chat', component: ChatPage, props: { embedded: true } },
        { path: 'requests', component: Requests },
        { path: 'appointments', component: AppointmentsReport, meta: { roles: ADMIN } },
        { path: 'doctors', component: Users, props: { type: 'doctor' }, meta: { roles: ADMIN } },
        { path: 'patients', component: Users, props: { type: 'patient' }, meta: { roles: ADMIN } },
        { path: 'knowledge', component: Knowledge, meta: { roles: ADMIN } },
        { path: 'security', component: Security, meta: { roles: ADMIN } },
      ],
    },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
})

// Not logged in: go to /login. Logged in: only pages your role allows, else your own home.
// (The API checks roles too; this just keeps people on the screens meant for them.)
router.beforeEach(async (to) => {
  if (auth.token && !auth.user) await api.me().catch(() => {})
  if (to.meta.public) return to.meta.guestOnly && auth.user ? homeFor(auth.user) : true
  if (!auth.user) return { path: '/login', query: { next: to.fullPath } }
  const allowed = to.matched.every((r) => !r.meta.roles || r.meta.roles.includes(auth.user.type))
  if (!allowed) return homeFor(auth.user)
})

createApp(App).use(router).mount('#app')
