<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { api } from '../../api'
import Person from '../parts/Person.vue'
import { ago, fmtClock, fmtTs, pid } from '../util'

// Patients asking for a person: callback requests and live chats. Doctors and admins share one queue.
const STATUS = {
  open: { tag: 'alert', icon: '■', label: 'Waiting' },
  active: { tag: 'info', icon: '▲', label: 'In progress' },
  closed: { tag: 'good', icon: '✓', label: 'Closed' },
}
const URGENCY_LABEL = { 'self-care': 'Self-care', routine: 'Routine', soon: 'See soon', urgent: 'See soon', emergency: 'EMERGENCY' }

const list = ref([])
const filter = ref('live') // live | closed | all
const selectedId = ref(null)
const detail = ref(null) // { handoff, messages, health }
const reply = ref('')
const busy = ref(false)
const error = ref('')
const threadEl = ref(null)
let timer

const shown = computed(() =>
  list.value.filter((h) => (filter.value === 'all' ? true : filter.value === 'closed' ? h.status === 'closed' : h.status !== 'closed')),
)
const counts = computed(() => ({
  open: list.value.filter((h) => h.status === 'open').length,
  active: list.value.filter((h) => h.status === 'active').length,
}))
const h = computed(() => detail.value?.handoff)

async function loadList() {
  try {
    list.value = (await api.handoffs()).handoffs
    error.value = ''
  } catch (e) {
    error.value = e.message
  }
}

async function loadDetail(scroll = false) {
  if (!selectedId.value) return
  const before = detail.value?.messages.length
  detail.value = await api.handoff(selectedId.value)
  if (scroll || detail.value.messages.length !== before) {
    await nextTick()
    threadEl.value?.scrollTo({ top: threadEl.value.scrollHeight })
  }
}

async function select(id) {
  selectedId.value = id
  reply.value = ''
  detail.value = null
  await loadDetail(true)
}

async function act(fn) {
  busy.value = true
  error.value = ''
  try {
    await fn()
    await Promise.all([loadDetail(true), loadList()])
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

const claim = () => act(() => api.claimHandoff(h.value.id))
const close = () => confirm(`Close request #${h.value.id}?`) && act(() => api.closeHandoff(h.value.id))
function send() {
  const text = reply.value.trim()
  if (!text) return
  act(async () => {
    await api.handoffMessage(h.value.id, text)
    reply.value = ''
  })
}

// What the patient already told Dr. Liam, made readable for staff.
function describe(m) {
  if (m.assessment) {
    const a = m.assessment
    const top = a.conditions.map((c) => `${c.name} ${c.confidence}%`).join(', ') || 'no clear match'
    return `Triage: ${URGENCY_LABEL[a.urgency] || a.urgency}${a.score ? ` · severity ${a.score}/10` : ''} · ${a.specialty} · possible: ${top}`
  }
  if (m.emergency) return `RED FLAGS: ${m.emergency.red_flags.join(', ')}`
  return null
}

onMounted(() => {
  loadList()
  timer = setInterval(() => {
    loadList()
    loadDetail()
  }, 5000)
})
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <div class="page-title">
    <div>
      <h1>Patient requests</h1>
      <p>Patients who asked for a person: live chats and callbacks. Updates every few seconds.</p>
    </div>
    <span class="spacer"></span>
    <div class="filters">
      <button :class="{ solid: filter === 'live' }" @click="filter = 'live'">Live · {{ counts.open + counts.active }}</button>
      <button :class="{ solid: filter === 'closed' }" @click="filter = 'closed'">Closed</button>
      <button :class="{ solid: filter === 'all' }" @click="filter = 'all'">All</button>
    </div>
  </div>
  <p v-if="error" class="err">{{ error }}</p>

  <div class="req-grid">
    <section class="panel queue">
      <div class="panel-head"><h2>Queue</h2><span class="spacer"></span><span class="mono small">{{ counts.open }} waiting</span></div>
      <button
        v-for="x in shown"
        :key="x.id"
        :class="['item', { on: x.id === selectedId }]"
        @click="select(x.id)"
      >
        <span class="item-top">
          <span :class="['tag', STATUS[x.status].tag]">{{ STATUS[x.status].icon }} {{ STATUS[x.status].label }}</span>
          <span class="mono small">#{{ x.id }} · {{ x.kind === 'callback' ? 'CALLBACK' : 'CHAT' }}</span>
          <span class="spacer"></span>
          <span class="mono small">{{ ago(x.updated_at) }}</span>
        </span>
        <strong>{{ x.patient.name }} <small class="mono">{{ pid(x.patient.id) }}</small></strong>
        <span class="reason">{{ x.reason }}</span>
        <small v-if="x.staff" class="mono small">→ {{ x.staff.type === 'doctor' ? 'Dr. ' : '' }}{{ x.staff.name }}</small>
      </button>
      <p v-if="!shown.length" class="empty">{{ filter === 'live' ? 'No one is waiting. 🎉' : 'Nothing here.' }}</p>
    </section>

    <section class="panel conv">
      <template v-if="h">
        <div class="conv-head">
          <Person :user="h.patient" :sub="`${pid(h.patient.id)} · ${h.patient.email}`" />
          <span class="spacer"></span>
          <span :class="['tag', STATUS[h.status].tag]">{{ STATUS[h.status].icon }} {{ STATUS[h.status].label }}</span>
          <button v-if="h.status === 'open'" class="solid sm" :disabled="busy" @click="claim">Take this request</button>
          <button v-if="h.status !== 'closed'" class="sm" :disabled="busy" @click="close">Close</button>
        </div>

        <div class="facts">
          <div><span>Type</span><b>{{ h.kind === 'callback' ? 'Callback' : 'Live chat' }}</b></div>
          <div v-if="h.kind === 'callback'"><span>Call</span><b><a :href="`tel:${h.phone}`" class="mono">{{ h.phone }}</a> · {{ h.preferred_time }}</b></div>
          <div><span>Asked</span><b>{{ fmtTs(h.created_at) }}</b></div>
          <div><span>Handled by</span><b>{{ h.staff ? `${h.staff.type === 'doctor' ? 'Dr. ' : ''}${h.staff.name}` : '—' }}</b></div>
          <div class="wide"><span>Reason</span><b>{{ h.reason }}</b></div>
          <template v-if="detail.health">
            <div><span>Age</span><b>{{ detail.health.age ?? '—' }}</b></div>
            <div><span>Allergies</span><b>{{ detail.health.allergies || '—' }}</b></div>
            <div><span>Medicines</span><b>{{ detail.health.medications || '—' }}</b></div>
            <div><span>Conditions</span><b>{{ detail.health.conditions || '—' }}</b></div>
          </template>
        </div>

        <div ref="threadEl" class="thread">
          <div v-for="(m, i) in detail.messages" :key="i" :class="['msg', m.role]">
            <p v-if="m.role === 'notice'" class="note">{{ m.text }} · {{ fmtClock(m.created_at) }}</p>
            <template v-else>
              <span class="who mono">
                {{ m.role === 'user' ? h.patient.name : m.role === 'staff' ? m.staff?.name || 'Staff' : 'Dr. Liam (AI)' }} · {{ fmtClock(m.created_at) }}
              </span>
              <span class="text">{{ m.text }}</span>
              <span v-if="describe(m)" :class="['sum', { red: m.emergency || m.assessment?.emergency }]">{{ describe(m) }}</span>
            </template>
          </div>
        </div>

        <form v-if="h.status !== 'closed'" class="reply" @submit.prevent="send">
          <textarea
            v-model="reply"
            rows="2"
            :placeholder="h.status === 'open' ? 'Reply to take this request…' : `Write to ${h.patient.name}…`"
            @keydown.enter.exact.prevent="send"
          ></textarea>
          <button class="solid" :disabled="busy || !reply.trim()">Send</button>
        </form>
        <p v-else class="empty">This request is closed.</p>
      </template>
      <p v-else class="empty">Pick a request from the queue to see the conversation.</p>
    </section>
  </div>
</template>

<style scoped>
.filters { display: flex; gap: 6px; }
.small { font-size: 11.5px; color: var(--d-muted); }
.spacer { flex: 1; }
.req-grid { display: grid; grid-template-columns: minmax(280px, 360px) minmax(0, 1fr); gap: 16px; align-items: start; }
.queue { display: flex; flex-direction: column; gap: 8px; max-height: calc(100vh - 210px); overflow: auto; }
.dash .queue .item {
  display: flex; flex-direction: column; gap: 5px; text-align: left; padding: 11px 12px; border-radius: 6px; cursor: pointer;
  background: rgba(255, 255, 255, 0.02); border: 1px solid var(--d-line); color: var(--d-text); font: inherit; text-transform: none; letter-spacing: 0;
}
.dash .queue .item:hover { border-color: var(--d-line-strong); box-shadow: none; }
.dash .queue .item.on { border-color: var(--d-cyan); background: var(--d-cyan-soft); }
.item-top { display: flex; align-items: center; gap: 8px; }
.item strong { font-size: 14px; }
.item strong small { color: var(--d-muted); font-weight: 400; font-size: 11px; }
.reason { font-size: 13px; color: var(--d-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.conv { display: flex; flex-direction: column; gap: 14px; min-height: 520px; }
.conv-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.facts { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; padding: 12px; border: 1px solid var(--d-line); border-radius: 6px; background: rgba(0, 0, 0, 0.2); }
.facts div { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.facts .wide { grid-column: 1 / -1; }
.facts span { font: 600 10.5px var(--mono); text-transform: uppercase; letter-spacing: 0.1em; color: var(--d-muted); }
.facts b { font-weight: 500; font-size: 13.5px; overflow-wrap: anywhere; }
.facts a { color: var(--d-cyan); }
.thread { flex: 1; max-height: 420px; overflow: auto; display: flex; flex-direction: column; gap: 10px; padding-right: 4px; }
.msg { display: flex; flex-direction: column; gap: 3px; max-width: 80%; }
.msg.user { align-self: flex-start; }
.msg.staff { align-self: flex-end; align-items: flex-end; }
.msg.bot { align-self: flex-start; opacity: 0.75; }
.msg.notice { align-self: center; max-width: 100%; }
.who { font-size: 11px; color: var(--d-muted); }
.text { padding: 9px 12px; border-radius: 8px; font-size: 13.5px; line-height: 1.5; white-space: pre-wrap; background: var(--d-panel-2); border: 1px solid var(--d-line); }
.msg.staff .text { background: rgba(34, 211, 238, 0.12); border-color: var(--d-line-strong); }
.msg.bot .text { border-style: dashed; }
.sum { font: 12px var(--mono); color: var(--d-cyan); padding: 6px 10px; border-left: 2px solid var(--d-cyan); background: var(--d-cyan-soft); }
.sum.red { color: #f87171; border-color: #f87171; background: rgba(220, 60, 61, 0.1); }
.note { margin: 0; font: 11.5px var(--mono); color: var(--d-muted); }
.reply { display: flex; gap: 10px; align-items: flex-end; }
.reply textarea { flex: 1; resize: vertical; }
.empty { color: var(--d-muted); font-size: 13px; text-align: center; padding: 30px 0; margin: 0; }
@media (max-width: 1100px) {
  .req-grid { grid-template-columns: 1fr; }
  .facts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
