<script setup>
import { computed, nextTick, ref, onMounted, onUnmounted } from 'vue'
import { api, auth, avatarUrl } from '../api'
import DoctorAvatar from '../components/DoctorAvatar.vue'

// embedded: shown inside the doctor/admin dashboard (dark colors, no assistant panel)
const props = defineProps({ embedded: { type: Boolean, default: false } })

// messages: { role: 'user' | 'bot', text, time, error?, kind?, ...widget data }
// role 'staff' (a team member) and 'notice' (status line) come from a handoff.
// kind: 'doctors' | 'slots' | 'intake' | 'handoff-form'; saved messages may carry sources, appointment, assessment,
// emergency, handoff or handoff_offer
const messages = ref([])
const input = ref('')
const assistantName = ref('Dr. Liam')
const loading = ref(false)
const talking = ref(false)
const listEl = ref(null)
const conversations = ref([]) // [{ id, title, updated_at }], newest first
const activeId = ref(null) // conversation shown in the chat; null = a new one
const historyOpen = ref(false) // drawer on small screens
const historyError = ref('')
const inputEl = ref(null)
let talkTimer

// Topic chips: { label, question }. Replaced by ones built from the documents once they load.
const suggestions = ref([
  { label: 'Key points', question: 'Summarize the key points in the documents' },
  { label: 'Services', question: 'What services are offered?' },
  { label: 'Contact', question: 'Who should I contact for help?' },
  { label: 'Opening hours', question: 'What are the opening hours?' },
])

const composerHint = computed(() => {
  const st = currentStep.value
  if (st) return st.placeholder || (st.scale ? 'Or type a number from 1 to 10' : 'Tap an option above')
  if (staffMode.value) return 'Write to our clinic team…'
  return `Ask ${assistantName.value} anything…`
})
const mood = computed(() => (loading.value ? 'thinking' : talking.value ? 'talking' : 'idle'))
const firstName = computed(() => auth.user?.first_name || '')

const clock = (d) => d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
const now = () => clock(new Date())

// ---------- history ----------

// Groups the history list into Today / Yesterday / Previous 7 days / Older.
const groupedConversations = computed(() => {
  const start = new Date().setHours(0, 0, 0, 0) / 1000
  const groups = [
    { label: 'Today', items: [] },
    { label: 'Yesterday', items: [] },
    { label: 'Previous 7 days', items: [] },
    { label: 'Older', items: [] },
  ]
  for (const c of conversations.value) {
    const i = c.updated_at >= start ? 0 : c.updated_at >= start - 86400 ? 1 : c.updated_at >= start - 7 * 86400 ? 2 : 3
    groups[i].items.push(c)
  }
  return groups.filter((g) => g.items.length)
})

async function loadConversations() {
  try {
    conversations.value = (await api.conversations()).conversations
    historyError.value = ''
  } catch (e) {
    historyError.value = e.message
  }
}

async function openConversation(id) {
  historyOpen.value = false
  if (id === activeId.value || loading.value) return
  try {
    const conv = await api.conversation(id)
    activeId.value = id
    intake.value = null
    messages.value = conv.messages.map((m) => ({ ...m, time: clock(new Date(m.created_at * 1000)) }))
    scrollDown()
    if (activeHandoff.value) startPolling()
  } catch (e) {
    historyError.value = e.message
  }
}

function newChat() {
  historyOpen.value = false
  if (loading.value) return
  activeId.value = null
  intake.value = null
  messages.value = []
  inputEl.value?.focus()
}

async function removeConversation(id) {
  if (!confirm('Delete this conversation?')) return
  try {
    await api.deleteConversation(id)
    conversations.value = conversations.value.filter((c) => c.id !== id)
    if (id === activeId.value) newChat()
  } catch (e) {
    historyError.value = e.message
  }
}

// ---------- appointments ----------

const isPatient = computed(() => auth.user?.type === 'patient')
const myAppointments = ref([]) // patient's upcoming bookings, shown in the sidebar

async function loadAppointments() {
  if (!isPatient.value) return
  const nowKey = new Date().toLocaleString('sv').slice(0, 16) // "YYYY-MM-DD HH:MM", local time
  const { appointments } = await api.appointments().catch(() => ({ appointments: [] }))
  myAppointments.value = appointments.filter((a) => a.status === 'booked' && a.start_at >= nowKey)
}

async function cancelAppointment(a) {
  if (!confirm(`Cancel your appointment with Dr. ${a.doctor.name} on ${fmtLong(a.start_at)}?`)) return
  try {
    await api.cancelAppointment(a.id)
    myAppointments.value = myAppointments.value.filter((x) => x.id !== a.id)
    botSay({ text: `Your appointment with Dr. ${a.doctor.name} on ${fmtLong(a.start_at)} is cancelled.` })
  } catch (e) {
    historyError.value = e.message
  }
}

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function hoursLabel(h) {
  if (!h) return ''
  const d = [...h.days].sort()
  const contiguous = d.length > 2 && d.every((x, i) => i === 0 || x === d[i - 1] + 1)
  const days = contiguous ? `${DAY_NAMES[d[0]]}–${DAY_NAMES[d.at(-1)]}` : d.map((x) => DAY_NAMES[x]).join(', ')
  return `${days} · ${h.start_time}–${h.end_time}`
}

const toDate = (ymd) => {
  const [y, m, d] = ymd.split('-').map(Number)
  return new Date(y, m - 1, d)
}
const fmtDay = (ymd) => toDate(ymd).toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' })
const fmtLong = (startAt) => {
  const [ymd, hm] = startAt.split(' ')
  return `${toDate(ymd).toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' })} at ${hm}`
}
const fmtShort = (startAt) => `${fmtDay(startAt.slice(0, 10))}, ${startAt.slice(11)}`
const initialsOf = (name = '') => name.split(' ').filter(Boolean).map((p) => p[0]).join('').slice(0, 2).toUpperCase()

function botSay(msg) {
  messages.value.push({ role: 'bot', time: now(), ...msg })
  scrollDown()
}

function patientsOnly() {
  if (isPatient.value) return false
  botSay({ text: 'Only patient accounts can book appointments.' })
  return true
}

async function startBooking(askedByUser = true) {
  if (loading.value) return
  if (askedByUser) messages.value.push({ role: 'user', text: "I'd like to book a doctor appointment", time: now() })
  if (patientsOnly()) return
  loading.value = true
  scrollDown()
  try {
    const { doctors } = await api.doctors()
    if (!doctors.length) botSay({ text: 'No doctors are registered yet, so there is nobody to book with. Please try again later.' })
    else botSay({ kind: 'doctors', text: 'Sure! Which doctor would you like to see?', doctors, done: false })
  } catch (e) {
    botSay({ text: `Sorry, I couldn't load the doctors: ${e.message}`, error: true })
  } finally {
    loading.value = false
    scrollDown()
  }
}

// Shows a doctor's free dates and times as a picker.
async function showSlots(doctor) {
  messages.value.push({ role: 'user', text: `Dr. ${doctor.name}`, time: now() })
  loading.value = true
  scrollDown()
  try {
    const { days } = await api.doctorSlots(doctor.id)
    if (!days.length) {
      botSay({ text: `Dr. ${doctor.name} has no free times in the next two weeks.` })
      loading.value = false
      return startBooking(false)
    }
    botSay({ kind: 'slots', text: `Dr. ${doctor.name} is available on these days. Pick a date, then a time.`, doctor, days, dayIdx: 0, done: false })
  } catch (e) {
    botSay({ text: `Sorry, I couldn't load Dr. ${doctor.name}'s times: ${e.message}`, error: true })
  } finally {
    loading.value = false
    scrollDown()
  }
}

async function chooseDoctor(m, doctor) {
  if (m.done || loading.value) return
  m.done = true
  m.chosen = doctor.id
  await showSlots(doctor)
}

// Books one slot; returns true on success.
async function bookAt(doctor, startAt) {
  messages.value.push({ role: 'user', text: `Book Dr. ${doctor.name}, ${fmtLong(startAt)}`, time: now() })
  loading.value = true
  scrollDown()
  try {
    const res = await api.book(doctor.id, startAt, activeId.value)
    if (activeId.value === null) activeId.value = res.conversation_id
    loadConversations()
    loadAppointments()
    botSay({ text: res.message, appointment: res.appointment })
    return true
  } catch (e) {
    botSay({ text: e.message, error: true })
    return false
  } finally {
    loading.value = false
    scrollDown()
  }
}

async function chooseSlot(m, date, time) {
  if (m.done || loading.value) return
  const startAt = `${date} ${time}`
  m.done = true
  m.chosen = startAt
  if (!(await bookAt(m.doctor, startAt))) {
    m.done = false // let them pick another time from the same list
    m.chosen = null
    const { days } = await api.doctorSlots(m.doctor.id).catch(() => ({ days: m.days }))
    m.days = days
    m.dayIdx = Math.min(m.dayIdx, Math.max(0, days.length - 1))
  }
}

// ---------- guided symptom intake: one question at a time ----------

const SYMPTOM_CHIPS = [
  'Fever', 'Cough', 'Headache', 'Sore throat', 'Runny nose', 'Stomach pain', 'Nausea', 'Diarrhea',
  'Dizziness', 'Rash', 'Fatigue', 'Back pain', 'Joint pain', 'Chest pain', 'Shortness of breath',
]
const CONDITION_CHIPS = ['Diabetes', 'High blood pressure', 'Asthma', 'Heart disease', 'Kidney disease', 'Pregnancy']
const DURATIONS = [
  { v: 'today', l: 'Today' }, { v: '1-3 days', l: '1–3 days' }, { v: '4-7 days', l: '4–7 days' },
  { v: '1-4 weeks', l: '1–4 weeks' }, { v: 'over a month', l: 'Over a month' },
]
// Triage levels. 'urgent' only appears in assessments saved before the four-level scale.
const URGENCY = {
  'self-care': { label: 'Self-care at home', icon: '●', note: 'You can likely look after this at home. Watch for changes.' },
  routine: { label: 'Book a routine visit', icon: '●', note: 'Book a regular appointment in the coming days.' },
  soon: { label: 'See a doctor soon', icon: '▲', note: 'See a doctor today or within the next day or two.' },
  urgent: { label: 'See a doctor soon', icon: '▲', note: 'See a doctor today or within the next day or two.' },
  emergency: { label: 'Emergency', icon: '■', note: 'Call your emergency number now.' },
}
// check: run the red-flag check on the answer before going on. memory: offer last time's answer.
const STEPS = [
  { key: 'symptoms', q: "What's bothering you most? Tap a symptom or describe it in your own words.", chips: SYMPTOM_CHIPS, text: true, check: true, placeholder: 'Describe your main symptom…' },
  { key: 'duration', q: 'How long has this been going on?', options: DURATIONS },
  { key: 'score', q: 'How bad is it right now? 1 is barely noticeable, 10 is the worst you can imagine.', scale: true },
  { key: 'other', q: 'Do you have any other symptoms, even small ones?', chips: SYMPTOM_CHIPS, text: true, none: 'No other symptoms', check: true, placeholder: 'Any other symptoms…' },
  { key: 'age', q: 'How old are you?', number: true, memory: true, skip: 'Prefer not to say', placeholder: 'Type your age, e.g. 34' },
  { key: 'allergies', q: 'Are you allergic to any medicines or foods?', text: true, none: 'No known allergies', memory: true, placeholder: 'e.g. penicillin, peanuts…' },
  { key: 'medications', q: 'Are you taking any medicines at the moment?', text: true, none: 'No medicines', memory: true, placeholder: 'e.g. metformin 500 mg…' },
  { key: 'conditions', q: 'Do you have any long-term health conditions?', chips: CONDITION_CHIPS, text: true, none: 'None', memory: true, placeholder: 'Any other condition…' },
]
const NONE = 'none'
const intake = ref(null) // { step, answers, health } while the intake runs
const currentStep = computed(() => (intake.value ? STEPS[intake.value.step] : null))
const openIntakeMsg = () => [...messages.value].reverse().find((x) => x.kind === 'intake' && !x.done)

async function startAssessment() {
  if (loading.value) return
  openIntakeMsg() && (openIntakeMsg().done = true)
  messages.value.push({ role: 'user', text: "I'd like a symptom assessment", time: now() })
  const health = isPatient.value ? (await api.myHealth().catch(() => ({}))).health : null
  intake.value = { step: 0, answers: {}, health }
  botSay({ text: "Let's go through it together. I'll ask a few short questions, one at a time. If anything feels like an emergency, call 1122, 911 or 112 straight away." })
  askStep()
}

function askStep() {
  const i = intake.value.step
  const st = STEPS[i]
  const last = st.memory ? intake.value.health?.[st.key] : null
  const remembered = last === null || last === undefined || last === '' ? null : String(last)
  botSay({ kind: 'intake', step: st.key, text: st.q, n: i + 1, total: STEPS.length, picked: [], remembered, done: false })
  nextTick(() => inputEl.value?.focus())
}

function cancelIntake(m) {
  m.done = true
  intake.value = null
  botSay({ text: 'No problem, I stopped the symptom check. You can start it again any time.' })
}

function togglePick(m, chip) {
  m.picked = m.picked.includes(chip) ? m.picked.filter((x) => x !== chip) : [...m.picked, chip]
}

// Records one answer, runs the red-flag check where needed, then asks the next question.
async function answerStep(m, value, label) {
  if (!intake.value || m.done || loading.value) return
  const st = currentStep.value
  m.done = true
  messages.value.push({ role: 'user', text: label ?? String(value), time: now() })
  intake.value.answers[st.key] = value
  scrollDown()
  if (st.check && value && value !== NONE) {
    loading.value = true
    try {
      const res = await api.intakeCheck(String(value), activeId.value)
      if (res.emergency) {
        if (activeId.value === null) activeId.value = res.conversation_id
        loadConversations()
        intake.value = null
        loading.value = false
        botSay({ text: res.message, emergency: { red_flags: res.red_flags } })
        return
      }
    } catch {
      // carry on: the full assessment checks for red flags again
    } finally {
      loading.value = false
    }
  }
  intake.value.step++
  if (intake.value.step < STEPS.length) askStep()
  else submitIntake()
}

function continueChips(m) {
  const typed = input.value.trim()
  const value = [...m.picked, typed].filter(Boolean).join(', ')
  if (!value) return
  input.value = ''
  answerStep(m, value)
}

// Typed answers go to the open question while the intake runs.
function answerTyped(text) {
  const m = openIntakeMsg()
  const st = currentStep.value
  if (!m || !st) return false
  if (st.number || st.scale) {
    const n = Number.parseInt(text, 10)
    const [lo, hi] = st.number ? [0, 120] : [1, 10]
    if (Number.isNaN(n) || n < lo || n > hi) {
      botSay({ text: st.number ? 'Please type your age as a number, for example 34.' : 'Please pick a number from 1 to 10.' })
      return true
    }
    answerStep(m, n, st.number ? `${n} years old` : `${n} out of 10`)
  } else if (st.options) {
    const opt = st.options.find((o) => o.l.toLowerCase() === text.toLowerCase())
    if (opt) answerStep(m, opt.v, opt.l)
    else botSay({ text: 'Please tap one of the options above.' })
  } else {
    answerStep(m, [...m.picked, text].filter(Boolean).join(', '))
  }
  return true
}

async function submitIntake() {
  const a = intake.value.answers
  intake.value = null
  loading.value = true
  scrollDown()
  const clean = (v) => (v && v !== NONE ? v : '')
  try {
    const res = await api.assess({
      symptoms: a.symptoms, other: clean(a.other), duration: a.duration, score: a.score, age: a.age ?? null,
      allergies: a.allergies || '', medications: a.medications || '', conditions: a.conditions || '',
    }, activeId.value)
    if (activeId.value === null) activeId.value = res.conversation_id
    loadConversations()
    botSay({ text: res.message, assessment: res.assessment })
  } catch (e) {
    botSay({ text: `Sorry, I couldn't finish the assessment: ${e.message}`, error: true })
  } finally {
    loading.value = false
    scrollDown()
  }
}

async function bookFromAssessment(doctor) {
  if (loading.value || patientsOnly()) return
  await bookAt(doctor, doctor.next_slot)
}

async function otherTimes(doctor) {
  if (loading.value || patientsOnly()) return
  await showSlots(doctor)
}

// ---------- talking to a person: callback or chat with staff ----------

const PREFERRED_TIMES = ['As soon as possible', 'Morning', 'Afternoon', 'Evening']
const myHandoffs = ref([])
// The open request in this conversation, if any. While a chat request is open, messages go to the team.
const activeHandoff = computed(() =>
  myHandoffs.value.find((h) => h.conversation_id === activeId.value && h.status !== 'closed') || null,
)
const staffMode = computed(() => !!activeHandoff.value && (activeHandoff.value.kind === 'chat' || !!activeHandoff.value.staff))
let pollTimer
let lastSnapshot = ''

async function loadHandoffs() {
  if (!isPatient.value) return
  myHandoffs.value = (await api.handoffs().catch(() => ({ handoffs: [] }))).handoffs
}

function startHandoff(kind = 'chat', reason = '') {
  if (loading.value || patientsOnly()) return
  openIntakeMsg() && cancelIntake(openIntakeMsg())
  messages.value.push({ role: 'user', text: kind === 'callback' ? "I'd like a callback" : "I'd like to talk to a person", time: now() })
  botSay({
    kind: 'handoff-form',
    text: 'Of course. A member of our clinic team can chat with you here, or call you back.',
    form: { kind, reason, phone: auth.user?.phone || '', preferred_time: PREFERRED_TIMES[0] },
    done: false,
  })
}

async function submitHandoff(m) {
  if (m.done || loading.value || m.form.reason.trim().length < 3) return
  m.done = true
  loading.value = true
  try {
    const f = m.form
    const res = await api.requestHandoff(
      { kind: f.kind, reason: f.reason, phone: f.kind === 'callback' ? f.phone : null, preferred_time: f.kind === 'callback' ? f.preferred_time : null },
      activeId.value,
    )
    if (activeId.value === null) activeId.value = res.conversation_id
    loadConversations()
    myHandoffs.value = [res.handoff, ...myHandoffs.value]
    botSay({ text: res.message, handoff: res.handoff })
    startPolling()
  } catch (e) {
    m.done = false
    botSay({ text: e.message, error: true })
  } finally {
    loading.value = false
  }
}

// While a request is open, mirror the conversation from the server so staff replies show up.
async function refreshFromServer() {
  if (!activeHandoff.value || activeId.value === null) return
  const [conv] = await Promise.all([api.conversation(activeId.value).catch(() => null), loadHandoffs()])
  if (!conv) return
  const last = conv.messages.at(-1)
  const snapshot = `${conv.messages.length}:${last?.created_at}`
  if (snapshot === lastSnapshot) return
  const grew = lastSnapshot !== ''
  lastSnapshot = snapshot
  if (grew || conv.messages.length > messages.value.length) {
    messages.value = conv.messages.map((x) => ({ ...x, time: clock(new Date(x.created_at * 1000)) }))
    scrollDown()
  }
}

function startPolling() {
  clearInterval(pollTimer)
  lastSnapshot = ''
  pollTimer = setInterval(() => (activeHandoff.value ? refreshFromServer() : clearInterval(pollTimer)), 4000)
}

async function sendToStaff(text) {
  messages.value.push({ role: 'user', text, time: now() })
  scrollDown()
  try {
    await api.handoffMessage(activeHandoff.value.id, text)
    await refreshFromServer()
  } catch (e) {
    botSay({ text: e.message, error: true })
    loadHandoffs()
  }
}

async function endHandoff() {
  if (!activeHandoff.value || !confirm('End the conversation with our team?')) return
  await api.closeHandoff(activeHandoff.value.id).catch(() => {})
  await refreshFromServer()
  await loadHandoffs()
}

onUnmounted(() => clearInterval(pollTimer))

// ---------- questions to the assistant ----------

const relevance = (s) => s.relevance ?? Math.max(0, Math.round((1 - s.distance) * 100))

async function scrollDown() {
  await nextTick()
  listEl.value?.scrollTo({ top: listEl.value.scrollHeight, behavior: 'smooth' })
}

function autoGrow() {
  const el = inputEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, 140) + 'px'
}

function onKey(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    send()
  }
}

async function send(text) {
  const question = (text ?? input.value).trim()
  if (!question || loading.value) return
  input.value = ''
  nextTick(autoGrow)
  if (text === undefined && intake.value && answerTyped(question)) return
  if (text === undefined && staffMode.value) return sendToStaff(question)
  messages.value.push({ role: 'user', text: question, time: now() })
  loading.value = true
  scrollDown()
  try {
    const res = await api.ask(question, activeId.value)
    if (activeId.value === null) activeId.value = res.conversation_id
    loadConversations() // new chat appears in, or the current one moves to the top of, the history
    messages.value.push({
      role: 'bot',
      text: res.answer,
      sources: res.sources,
      suggestions: res.suggestions,
      confidence: res.confidence,
      emergency: res.emergency,
      handoff_offer: res.handoff_offer,
      asked: question,
      time: now(),
    })
    talking.value = true
    clearTimeout(talkTimer)
    talkTimer = setTimeout(() => (talking.value = false), Math.min(4000, 800 + res.answer.length * 15))
  } catch (e) {
    messages.value.push({ role: 'bot', text: `Sorry, something went wrong: ${e.message}`, error: true, time: now() })
  } finally {
    loading.value = false
    scrollDown()
    inputEl.value?.focus()
  }
}

onMounted(async () => {
  loadConversations()
  loadAppointments()
  loadHandoffs()
  api
    .suggestions()
    .then((r) => r.suggestions?.length && (suggestions.value = r.suggestions))
    .catch(() => {}) // keep the default chips
  const res = await api.doctor().catch(() => null)
  if (res?.name) assistantName.value = res.name
})
</script>

<template>
  <div :class="['shell', { embedded: props.embedded }]">
    <!-- ---------- left: history ---------- -->
    <div v-if="historyOpen" class="scrim" @click="historyOpen = false"></div>
    <aside :class="['history', { open: historyOpen }]">
      <button class="new-chat" @click="newChat">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11 5h2v6h6v2h-6v6h-2v-6H5v-2h6z" /></svg>
        New conversation
      </button>

      <div v-if="isPatient && myAppointments.length" class="my-appts">
        <h3><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 2v2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-2V2h-2v2H9V2zm-2 8h14v10H5z" /></svg> Upcoming visits</h3>
        <div v-for="a in myAppointments" :key="a.id" class="my-appt">
          <span class="ma-date"><b>{{ toDate(a.start_at.slice(0, 10)).getDate() }}</b>{{ toDate(a.start_at.slice(0, 10)).toLocaleDateString([], { month: 'short' }) }}</span>
          <span class="ma-info">
            <strong>Dr. {{ a.doctor.name }}</strong>
            <small>{{ fmtDay(a.start_at.slice(0, 10)) }} · {{ a.start_at.slice(11) }}</small>
          </span>
          <button class="icon-btn" title="Cancel appointment" @click="cancelAppointment(a)">✕</button>
        </div>
      </div>

      <div class="history-list">
        <p v-if="historyError" class="error">{{ historyError }}</p>
        <p v-else-if="!conversations.length" class="empty">Your conversations will appear here.</p>
        <div v-for="g in groupedConversations" :key="g.label" class="group">
          <h3>{{ g.label }}</h3>
          <div
            v-for="c in g.items"
            :key="c.id"
            :class="['conv', { active: c.id === activeId }]"
            :title="c.title"
            @click="openConversation(c.id)"
          >
            <svg class="conv-ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16v12H7l-3 3z" /></svg>
            <span class="conv-title">{{ c.title }}</span>
            <button class="icon-btn conv-del" title="Delete conversation" @click.stop="removeConversation(c.id)">✕</button>
          </div>
        </div>
      </div>
    </aside>

    <!-- ---------- middle: chat ---------- -->
    <section class="chat">
      <header class="chat-head">
        <button class="icon-btn menu" title="Conversation history" @click="historyOpen = true">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18v2H3zm0 5h18v2H3zm0 5h18v2H3z" /></svg>
        </button>
        <div class="mini-avatar"><DoctorAvatar :mood="mood" /></div>
        <div class="who">
          <strong>{{ assistantName }}</strong>
          <span class="sub"><span class="online"></span>{{ loading ? 'typing…' : 'Online · replies in seconds' }}</span>
        </div>
        <div class="head-actions">
          <button class="pill" :disabled="loading" title="Check your symptoms" @click="startAssessment">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.6-9.2C.9 8.4 3 4.5 6.7 4.5c2.1 0 3.6 1.2 4.3 2.4h2c.7-1.2 2.2-2.4 4.3-2.4 3.7 0 5.8 3.9 4.3 7.3C19.5 16.4 12 21 12 21z" /></svg>
            <span>Symptom check</span>
          </button>
          <button v-if="isPatient" class="pill" :disabled="loading" title="Book a doctor appointment" @click="startBooking()">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 2v2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-2V2h-2v2H9V2zm-2 8h14v10H5z" /></svg>
            <span>Book</span>
          </button>
          <button v-if="isPatient" class="pill" :disabled="loading" title="Talk to a person from our team" @click="startHandoff()">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 0 0-9 9v5a3 3 0 0 0 3 3h2v-7H5v-1a7 7 0 0 1 14 0v1h-3v7h3v1h-6v2h6a2 2 0 0 0 2-2v-9a9 9 0 0 0-9-9z" /></svg>
            <span>Person</span>
          </button>
          <button v-if="messages.length" class="pill ghost" title="Start a new conversation" @click="newChat">New</button>
        </div>
      </header>

      <div ref="listEl" class="messages">
        <!-- welcome -->
        <div v-if="!messages.length" class="welcome">
          <div class="welcome-avatar"><DoctorAvatar :mood="mood" /></div>
          <h2>{{ firstName ? `Hello ${firstName}, how are you feeling today?` : 'Hello, how can I help you today?' }}</h2>
          <p>Check your symptoms, book a doctor, or ask anything about our clinic.</p>

          <div class="actions">
            <button class="action primary" @click="startAssessment">
              <span class="a-ic"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.6-9.2C.9 8.4 3 4.5 6.7 4.5c2.1 0 3.6 1.2 4.3 2.4h2c.7-1.2 2.2-2.4 4.3-2.4 3.7 0 5.8 3.9 4.3 7.3C19.5 16.4 12 21 12 21z" /></svg></span>
              <span class="a-text"><strong>Symptom assessment</strong><small>Answer a few short questions and get possible reasons, urgency and the right doctor</small></span>
              <span class="arrow">→</span>
            </button>
            <button v-if="isPatient" class="action" @click="startBooking()">
              <span class="a-ic"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 2v2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-2V2h-2v2H9V2zm-2 8h14v10H5zm2 2h4v4H7z" /></svg></span>
              <span class="a-text"><strong>Book a doctor appointment</strong><small>Choose a doctor, then a date and time</small></span>
              <span class="arrow">→</span>
            </button>
            <button v-if="isPatient" class="action" @click="startHandoff()">
              <span class="a-ic"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 0 0-9 9v5a3 3 0 0 0 3 3h2v-7H5v-1a7 7 0 0 1 14 0v1h-3v7h3v1h-6v2h6a2 2 0 0 0 2-2v-9a9 9 0 0 0-9-9z" /></svg></span>
              <span class="a-text"><strong>Talk to a person</strong><small>Chat with our clinic team or ask for a callback</small></span>
              <span class="arrow">→</span>
            </button>
          </div>

          <p class="chips-label">Or ask about</p>
          <div class="chips">
            <button v-for="s in suggestions" :key="s.question" class="chip" :title="s.question" @click="send(s.question)">
              {{ s.label }}
            </button>
          </div>
        </div>

        <TransitionGroup name="msg">
          <div v-for="(m, i) in messages" :key="i" :class="['row', m.role, { err: m.error }]">
            <p v-if="m.role === 'notice'" class="notice-line"><span>{{ m.text }}</span><small>{{ m.time }}</small></p>
            <template v-else>
            <div v-if="m.role === 'bot'" class="badge" aria-hidden="true">
              <svg viewBox="0 0 24 24"><path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z" /></svg>
            </div>
            <div v-if="m.role === 'staff'" class="badge staff" aria-hidden="true">{{ initialsOf(m.staff?.name?.replace('Dr. ', '') || 'CT') }}</div>
            <div :class="['content', { wide: m.kind || m.assessment || m.emergency }]">
              <div v-if="m.role === 'staff'" class="staff-name">{{ m.staff?.name || 'Clinic team' }}</div>
              <div v-if="(!m.assessment || m.assessment.emergency === false) && !m.emergency" class="bubble">{{ m.text }}</div>

              <!-- guided intake: the current question's answer controls -->
              <div v-if="m.kind === 'intake' && !m.done" class="panel intake">
                <div class="step-meta">
                  <span>Question {{ m.n }} of {{ m.total }}</span>
                  <span class="step-bar"><span :style="{ width: (m.n / m.total) * 100 + '%' }"></span></span>
                  <button v-if="!m.done" class="link small" @click="cancelIntake(m)">Cancel</button>
                </div>
                <template v-if="!m.done">
                  <div v-if="m.remembered" class="remember">
                    <span>Last time you told me: <b>{{ m.remembered === 'none' ? 'none' : m.remembered }}</b></span>
                    <button class="mini primary" :disabled="loading" @click="answerStep(m, m.step === 'age' ? Number(m.remembered) : m.remembered, m.step === 'age' ? `${m.remembered} years old` : `Same as before: ${m.remembered}`)">
                      Still the same
                    </button>
                  </div>

                  <div v-if="STEPS[m.n - 1].chips" class="sym-chips">
                    <button v-for="c in STEPS[m.n - 1].chips" :key="c" :class="['sym-chip', { on: m.picked.includes(c) }]" @click="togglePick(m, c)">
                      {{ m.picked.includes(c) ? '✓ ' : '' }}{{ c }}
                    </button>
                  </div>

                  <div v-if="STEPS[m.n - 1].options" class="seg">
                    <button v-for="d in STEPS[m.n - 1].options" :key="d.v" :disabled="loading" @click="answerStep(m, d.v, d.l)">{{ d.l }}</button>
                  </div>

                  <div v-if="STEPS[m.n - 1].scale" class="scale" role="group" aria-label="Severity from 1 to 10">
                    <button v-for="n in 10" :key="n" :class="['sc', n <= 3 ? 'lo' : n <= 6 ? 'mid' : 'hi']" :disabled="loading" @click="answerStep(m, n, `${n} out of 10`)">{{ n }}</button>
                    <span class="scale-ends"><small>Barely noticeable</small><small>Worst imaginable</small></span>
                  </div>

                  <p v-if="STEPS[m.n - 1].text || STEPS[m.n - 1].number" class="type-hint">
                    {{ STEPS[m.n - 1].chips ? 'Tap all that apply, and/or type below, then continue.' : 'Type your answer in the box below.' }}
                  </p>
                  <div class="intake-btns">
                    <button v-if="STEPS[m.n - 1].chips" class="mini primary" :disabled="loading || (!m.picked.length && !input.trim())" @click="continueChips(m)">Continue →</button>
                    <button v-if="STEPS[m.n - 1].none" class="mini" :disabled="loading" @click="answerStep(m, 'none', STEPS[m.n - 1].none)">{{ STEPS[m.n - 1].none }}</button>
                    <button v-if="STEPS[m.n - 1].skip" class="mini" :disabled="loading" @click="answerStep(m, null, STEPS[m.n - 1].skip)">{{ STEPS[m.n - 1].skip }}</button>
                  </div>
                </template>
              </div>

              <!-- red flags found: the normal flow stops here -->
              <div v-if="m.emergency" class="panel assess emergency">
                <div class="em-banner">
                  <span class="em-ic">!</span>
                  <div>
                    <strong>This may be an emergency</strong>
                    <p>Please stop here and call your local emergency number now. If you can't call, ask someone near you to help.</p>
                    <ul v-if="m.emergency.red_flags?.length">
                      <li v-for="f in m.emergency.red_flags" :key="f">{{ f }}</li>
                    </ul>
                  </div>
                </div>
                <div class="em-calls">
                  <a href="tel:1122" class="em-call"><b>1122</b><small>Pakistan</small></a>
                  <a href="tel:911" class="em-call"><b>911</b><small>United States</small></a>
                  <a href="tel:112" class="em-call"><b>112</b><small>Europe</small></a>
                </div>
                <p class="disclaimer">I flagged this because of the words you used, using fixed safety rules. If I got it wrong and you are safe, you can start a new check.</p>
              </div>

              <!-- request a person -->
              <div v-if="m.kind === 'handoff-form'" :class="['panel', 'handoff-form', { done: m.done }]">
                <div class="ho-kinds">
                  <button :class="['ho-kind', { on: m.form.kind === 'chat' }]" :disabled="m.done" @click="m.form.kind = 'chat'">
                    <strong>💬 Chat with our team</strong><small>A team member joins this chat</small>
                  </button>
                  <button :class="['ho-kind', { on: m.form.kind === 'callback' }]" :disabled="m.done" @click="m.form.kind = 'callback'">
                    <strong>📞 Call me back</strong><small>We phone you at a time you choose</small>
                  </button>
                </div>
                <label class="field-label">What do you need help with?</label>
                <textarea v-model="m.form.reason" rows="2" :disabled="m.done" placeholder="A sentence or two is enough"></textarea>
                <template v-if="m.form.kind === 'callback'">
                  <label class="field-label">Phone number</label>
                  <input v-model="m.form.phone" class="ho-phone" type="tel" :disabled="m.done" />
                  <label class="field-label">Best time to call</label>
                  <div class="seg">
                    <button v-for="t in PREFERRED_TIMES" :key="t" :class="{ on: m.form.preferred_time === t }" :disabled="m.done" @click="m.form.preferred_time = t">{{ t }}</button>
                  </div>
                </template>
                <button v-if="!m.done" class="cta" :disabled="loading || m.form.reason.trim().length < 3" @click="submitHandoff(m)">
                  {{ m.form.kind === 'callback' ? 'Request a callback' : 'Connect me to a person' }} →
                </button>
                <p class="fine">In an emergency, don't wait. Call 1122, 911 or 112.</p>
              </div>

              <!-- a request was sent -->
              <div v-if="m.handoff?.id" class="appt-card handoff-card">
                <span class="appt-ic">{{ m.handoff.kind === 'callback' ? '📞' : '💬' }}</span>
                <span>
                  <strong>Request #{{ m.handoff.id }} · {{ m.handoff.kind === 'callback' ? 'Callback' : 'Chat with our team' }}</strong>
                  <small>{{ m.handoff.kind === 'callback' ? `${m.handoff.phone || ''} · ${m.handoff.preferred_time || ''}` : 'Keep writing here, the team will see it' }}</small>
                </span>
              </div>

              <!-- the documents don't cover it: offer a human -->
              <div v-if="m.handoff_offer && isPatient" class="offer">
                <button class="mini primary" :disabled="loading" @click="startHandoff('chat', m.asked || '')">💬 Talk to a person</button>
                <button class="mini" :disabled="loading" @click="startHandoff('callback', m.asked || '')">📞 Request a callback</button>
              </div>

              <!-- assessment result -->
              <div v-if="m.assessment" :class="['panel', 'assess', { emergency: m.assessment.emergency }]">
                <div v-if="m.assessment.emergency" class="em-banner">
                  <span class="em-ic">!</span>
                  <div>
                    <strong>This may be an emergency</strong>
                    <p>Call your local emergency number now: <b>1122</b> (Pakistan), <b>911</b> (US) or <b>112</b> (Europe). Don't wait for an appointment.</p>
                    <ul v-if="m.assessment.red_flags.length">
                      <li v-for="f in m.assessment.red_flags" :key="f">{{ f }}</li>
                    </ul>
                  </div>
                </div>

                <div class="as-head">
                  <span class="as-title">Triage result<template v-if="m.assessment.score"> · severity {{ m.assessment.score }}/10</template></span>
                  <span :class="['urg', m.assessment.urgency]">
                    {{ URGENCY[m.assessment.urgency].icon }} {{ URGENCY[m.assessment.urgency].label }}
                  </span>
                </div>
                <p class="urg-note">{{ URGENCY[m.assessment.urgency].note }}</p>

                <div v-if="m.assessment.conditions.length" class="conds">
                  <div class="as-sub">Possible reasons</div>
                  <div v-for="(c, ci) in m.assessment.conditions" :key="c.name" class="cond">
                    <div class="cond-top">
                      <span class="cond-name"><span class="rank">{{ ci + 1 }}</span>{{ c.name }}</span>
                      <span class="cond-pct">{{ c.confidence }}%</span>
                    </div>
                    <div class="bar" role="img" :aria-label="`${c.name}: ${c.confidence}% confidence`">
                      <span :style="{ width: c.confidence + '%' }"></span>
                    </div>
                    <p v-if="c.reason" class="cond-why">{{ c.reason }}</p>
                  </div>
                </div>

                <div v-if="m.assessment.advice" class="advice">
                  <strong>What you can do now</strong>
                  <p>{{ m.assessment.advice }}</p>
                </div>

                <div class="as-sub">
                  Recommended: {{ m.assessment.specialty }}
                  <small v-if="m.assessment.doctors.length && !m.assessment.specialty_matched">
                    · no {{ m.assessment.specialty.toLowerCase() }} specialist yet, these doctors can see you first
                  </small>
                </div>
                <p v-if="!m.assessment.doctors.length" class="fine">No doctors are registered yet.</p>
                <div v-for="d in m.assessment.doctors" :key="d.id" class="doc-row">
                  <img v-if="avatarUrl(d)" :src="avatarUrl(d)" alt="" class="doc-av" />
                  <span v-else class="doc-av initials">{{ initialsOf(d.name) }}</span>
                  <span class="doc-info">
                    <strong>Dr. {{ d.name }}</strong>
                    <small>{{ d.specialty }}{{ d.next_slot ? ` · next free ${fmtShort(d.next_slot)}` : ' · fully booked' }}</small>
                  </span>
                  <span v-if="isPatient" class="doc-btns">
                    <button v-if="d.next_slot" class="mini primary" :disabled="loading" @click="bookFromAssessment(d)">
                      Book {{ d.next_slot.slice(11) }}
                    </button>
                    <button class="mini" :disabled="loading" @click="otherTimes(d)">Other times</button>
                  </span>
                </div>

                <div v-if="isPatient && !m.assessment.emergency" class="offer">
                  <span>Prefer to speak to someone?</span>
                  <button class="mini" :disabled="loading" @click="startHandoff('callback', `About my symptom check: ${m.assessment.symptoms}`)">📞 Request a callback</button>
                  <button class="mini" :disabled="loading" @click="startHandoff('chat', `About my symptom check: ${m.assessment.symptoms}`)">💬 Talk to a person</button>
                </div>

                <p class="disclaimer">
                  <b>This is not a diagnosis.</b>
                  {{ m.assessment.source === 'ai' ? 'An AI estimate' : 'An estimate from common symptom patterns' }} of possible reasons;
                  the percentages compare them with each other. Only a doctor who examines you can tell what you have.
                </p>
              </div>

              <!-- booking: doctor list -->
              <div v-if="m.kind === 'doctors'" class="doc-list">
                <button
                  v-for="d in m.doctors"
                  :key="d.id"
                  :class="['doc-card', { picked: m.chosen === d.id }]"
                  :disabled="m.done || loading"
                  @click="chooseDoctor(m, d)"
                >
                  <img v-if="avatarUrl(d)" :src="avatarUrl(d)" alt="" class="doc-av" />
                  <span v-else class="doc-av initials">{{ initialsOf(d.name) }}</span>
                  <span class="doc-info">
                    <strong>Dr. {{ d.name }}</strong>
                    <small>{{ d.specialty || 'General medicine' }} · {{ hoursLabel(d.hours) }}</small>
                  </span>
                </button>
              </div>

              <!-- booking: slot picker -->
              <div v-if="m.kind === 'slots'" class="panel slot-picker">
                <div class="day-tabs">
                  <button
                    v-for="(d, di) in m.days"
                    :key="d.date"
                    :class="{ on: di === m.dayIdx }"
                    :disabled="m.done"
                    @click="m.dayIdx = di"
                  >
                    {{ fmtDay(d.date) }}
                  </button>
                </div>
                <div v-if="m.days[m.dayIdx]" class="slot-grid">
                  <button
                    v-for="t in m.days[m.dayIdx].slots"
                    :key="t"
                    :class="['slot', { picked: m.chosen === `${m.days[m.dayIdx].date} ${t}` }]"
                    :disabled="m.done || loading"
                    @click="chooseSlot(m, m.days[m.dayIdx].date, t)"
                  >
                    {{ t }}
                  </button>
                </div>
                <button v-if="!m.done" class="link" :disabled="loading" @click="(m.done = true), startBooking(false)">
                  ← Choose another doctor
                </button>
              </div>

              <!-- booking confirmation -->
              <div v-if="m.appointment" :class="['appt-card', m.appointment.status]">
                <span class="appt-ic">✓</span>
                <span>
                  <strong>Dr. {{ m.appointment.doctor.name }}</strong>
                  <small>{{ fmtLong(m.appointment.start_at) }} · Booking #{{ m.appointment.id }}</small>
                </span>
              </div>

              <!-- answers from documents -->
              <div v-if="m.confidence" :class="['conf', m.confidence.level.toLowerCase()]">
                <span class="conf-level" title="How well the best document passage matches your question">
                  <span class="conf-dot"></span>
                  {{ m.confidence.level }} confidence · {{ m.confidence.percent }}%
                </span>
              </div>
              <div v-if="m.suggestions?.length" class="chips inline">
                <button
                  v-for="s in m.suggestions"
                  :key="s.question"
                  class="chip"
                  :title="s.question"
                  :disabled="loading"
                  @click="send(s.question)"
                >
                  {{ s.label }}
                </button>
              </div>
              <div v-if="m.sources?.length" class="sources">
                <details v-for="(s, j) in m.sources" :key="j" class="src">
                  <summary>
                    <span class="src-name">📄 {{ s.source }}</span>
                    <span class="src-score">{{ relevance(s) }}% match</span>
                  </summary>
                  <p>{{ s.text }}</p>
                </details>
              </div>
              <span class="time">{{ m.time }}</span>
            </div>
            </template>
          </div>
        </TransitionGroup>

        <div v-if="loading" class="row bot">
          <div class="badge" aria-hidden="true">
            <svg viewBox="0 0 24 24"><path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z" /></svg>
          </div>
          <div class="bubble typing"><span></span><span></span><span></span></div>
        </div>
      </div>

      <div v-if="activeHandoff" :class="['staff-bar', activeHandoff.status]">
        <span class="sb-dot"></span>
        <span class="sb-text">
          <template v-if="activeHandoff.staff">You're talking with <b>{{ activeHandoff.staff.type === 'doctor' ? 'Dr. ' : '' }}{{ activeHandoff.staff.name }}</b></template>
          <template v-else-if="activeHandoff.kind === 'callback'">Callback requested · we'll call {{ activeHandoff.phone }}</template>
          <template v-else>Waiting for a team member to join…</template>
          <small> · Request #{{ activeHandoff.id }}</small>
        </span>
        <button class="link small" @click="endHandoff">{{ activeHandoff.kind === 'callback' && !activeHandoff.staff ? 'Cancel request' : 'End chat' }}</button>
      </div>
      <form class="composer" @submit.prevent="send()">
        <textarea
          ref="inputEl"
          v-model="input"
          rows="1"
          :placeholder="composerHint"
          :disabled="loading"
          @input="autoGrow"
          @keydown="onKey"
        ></textarea>
        <button class="send" :disabled="loading || !input.trim()" :aria-label="staffMode ? 'Send to our team' : 'Send'">
          <svg viewBox="0 0 24 24"><path d="M3 11.5 21 3l-8.5 18-2.2-7.3L3 11.5z" /></svg>
        </button>
      </form>
      <p class="foot">Dr. Liam is an AI and can make mistakes. Always confirm with a healthcare professional.</p>
    </section>

    <!-- ---------- right: assistant profile ---------- -->
    <aside v-if="!props.embedded" class="assistant">
      <div class="avatar-stage">
        <span class="pulse"></span>
        <span class="pulse delay"></span>
        <div class="avatar"><DoctorAvatar :mood="mood" /></div>
      </div>
      <h1>{{ assistantName }}</h1>
      <p class="role">AI health assistant</p>
      <p class="status"><span class="online"></span>{{ mood === 'thinking' ? 'Reviewing…' : 'Online · ready to help' }}</p>

      <svg class="ecg" viewBox="0 0 300 60" preserveAspectRatio="none" aria-hidden="true">
        <path class="ecg-base" d="M0 30 H90 L100 30 L108 12 L116 48 L124 6 L132 54 L140 30 H300" />
        <path class="ecg-pulse" pathLength="400" d="M0 30 H90 L100 30 L108 12 L116 48 L124 6 L132 54 L140 30 H300" />
      </svg>

      <ul class="features">
        <li><span class="ic">✓</span> Symptom assessment with urgency</li>
        <li><span class="ic">✓</span> Book the right doctor in the chat</li>
        <li><span class="ic">✓</span> Answers from clinic-approved documents</li>
        <li><span class="ic">✓</span> A real person whenever you need one</li>
      </ul>

      <div class="side-sos">
        <strong>Emergency?</strong>
        <span>Call <b>1122</b> · <b>911</b> · <b>112</b></span>
      </div>
    </aside>
  </div>
</template>

<style scoped>
/* Light clinical theme (matches the home page). Colors live in variables so the dashboard can swap them. */
.shell {
  --navy: #0b2545;
  --text: #1f3550;
  --body: #4a5d73;
  --muted: #6b7f95;
  --primary: #0d8a8a;
  --primary-dark: #0a6f70;
  --primary-soft: #e3f4f3;
  --panel: #ffffff;
  --panel-2: #f4f8fb;
  --line: #e1e9f1;
  --user-bubble: linear-gradient(135deg, #0d8a8a, #0b6f8f);
  --bot-bubble: #f1f6fa;
  --coral: #e5484d;
  --shadow: 0 18px 40px -24px rgba(11, 37, 69, 0.28);

  position: relative; display: grid; grid-template-columns: 280px minmax(0, 1fr) 300px; gap: 20px;
  max-width: 1480px; margin: 0 auto; padding: 20px 24px; height: calc(100vh - 68px); color: var(--text);
}
button { font-family: inherit; }

/* ---------- shared bits ---------- */
.icon-btn { background: transparent; border: 0; color: var(--muted); padding: 4px 8px; border-radius: 8px; cursor: pointer; font-size: 12px; }
.icon-btn:hover { color: var(--coral); background: rgba(229, 72, 77, 0.08); }
.online { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #22b07d; box-shadow: 0 0 0 3px rgba(34, 176, 125, 0.2); margin-right: 6px; }
.error { color: var(--coral); font-size: 13px; }
.empty { text-align: center; margin-top: 28px; color: var(--muted); font-size: 13.5px; }

/* ---------- history ---------- */
.history {
  display: flex; flex-direction: column; min-height: 0; padding: 16px; overflow: hidden;
  background: var(--panel); border: 1px solid var(--line); border-radius: 20px; box-shadow: var(--shadow);
}
.new-chat {
  display: flex; align-items: center; justify-content: center; gap: 8px; padding: 12px; border: 0; border-radius: 12px;
  font-weight: 700; font-size: 14.5px; color: #fff; background: var(--primary); cursor: pointer;
  box-shadow: 0 10px 20px -12px rgba(13, 138, 138, 0.9); transition: background 0.2s;
}
.new-chat:hover { background: var(--primary-dark); }
.new-chat svg { width: 18px; fill: #fff; }
.my-appts { margin-top: 14px; padding: 12px; border-radius: 14px; background: var(--primary-soft); }
.my-appts h3 { display: flex; align-items: center; gap: 6px; margin: 0 0 8px; font-size: 12px; font-weight: 800; letter-spacing: 0.06em; text-transform: uppercase; color: var(--primary-dark); }
.my-appts h3 svg { width: 14px; fill: currentColor; }
.my-appt { display: flex; align-items: center; gap: 10px; padding: 8px; border-radius: 10px; background: var(--panel); }
.my-appt + .my-appt { margin-top: 6px; }
.ma-date { width: 40px; flex: none; text-align: center; font-size: 10.5px; font-weight: 700; text-transform: uppercase; color: var(--primary); line-height: 1.1; }
.ma-date b { display: block; font-size: 17px; color: var(--navy); }
.ma-info { display: flex; flex-direction: column; flex: 1; min-width: 0; }
.ma-info strong { font-size: 13px; color: var(--navy); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ma-info small { color: var(--muted); font-size: 11.5px; }
.history-list { flex: 1; overflow-y: auto; margin: 12px -6px 0; padding: 0 6px; }
.group h3 { font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); margin: 14px 8px 6px; font-weight: 700; }
.conv {
  display: flex; align-items: center; gap: 10px; padding: 9px 10px; border-radius: 10px; cursor: pointer;
  font-size: 13.5px; color: var(--body); transition: background 0.15s;
}
.conv:hover { background: var(--panel-2); }
.conv.active { background: var(--primary-soft); color: var(--navy); font-weight: 600; }
.conv-ic { width: 15px; flex: none; fill: none; stroke: var(--muted); stroke-width: 2; stroke-linejoin: round; }
.conv.active .conv-ic { stroke: var(--primary); }
.conv-title { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.conv-del { opacity: 0; }
.conv:hover .conv-del, .conv.active .conv-del { opacity: 1; }
.menu { display: none; }
.menu svg { width: 20px; fill: var(--navy); }
.scrim { display: none; }

/* ---------- chat panel ---------- */
.chat {
  display: flex; flex-direction: column; min-height: 0; overflow: hidden;
  background: var(--panel); border: 1px solid var(--line); border-radius: 20px; box-shadow: var(--shadow);
}
.chat-head { display: flex; align-items: center; gap: 12px; padding: 12px 18px; border-bottom: 1px solid var(--line); }
.mini-avatar { width: 40px; height: 44px; flex: none; }
.who strong { display: block; font-size: 15.5px; color: var(--navy); }
.who .sub { display: inline-flex; align-items: center; font-size: 12.5px; color: var(--muted); }
.head-actions { margin-left: auto; display: flex; gap: 8px; }
.pill {
  display: inline-flex; align-items: center; gap: 6px; padding: 8px 14px; border-radius: 999px; cursor: pointer;
  font-size: 13px; font-weight: 700; color: var(--primary-dark); background: var(--primary-soft); border: 1px solid transparent; transition: all 0.15s;
}
.pill svg { width: 15px; fill: currentColor; }
.pill:hover:not(:disabled) { border-color: var(--primary); }
.pill:disabled { opacity: 0.5; cursor: default; }
.pill.ghost { background: transparent; border-color: var(--line); color: var(--body); }

.messages { flex: 1; overflow-y: auto; padding: 24px; scroll-behavior: smooth; background: linear-gradient(180deg, var(--panel), var(--panel-2)); }

/* welcome */
.welcome { max-width: 620px; margin: 2vh auto 0; text-align: center; animation: rise 0.5s ease both; }
.welcome-avatar {
  width: 96px; height: 104px; margin: 0 auto 14px; padding: 8px 6px 0; border-radius: 50px 50px 18px 18px; overflow: hidden;
  background: linear-gradient(170deg, #fff, var(--primary-soft)); border: 1px solid var(--line); display: flex; align-items: flex-end;
}
.welcome h2 { margin: 0 0 8px; font-size: 24px; letter-spacing: -0.02em; color: var(--navy); }
.welcome > p { color: var(--body); margin: 0 0 22px; line-height: 1.55; font-size: 15px; }
.actions { display: flex; flex-direction: column; gap: 10px; }
.action {
  display: flex; align-items: center; gap: 14px; padding: 14px 18px; border-radius: 16px; cursor: pointer; text-align: left;
  background: var(--panel); border: 1.5px solid var(--line); color: var(--text); transition: all 0.2s;
}
.action:hover { border-color: var(--primary); transform: translateY(-2px); box-shadow: var(--shadow); }
.action.primary { background: linear-gradient(120deg, #0d8a8a, #0b6f8f); border-color: transparent; color: #fff; box-shadow: 0 16px 30px -18px rgba(13, 138, 138, 0.9); }
.a-ic { width: 46px; height: 46px; flex: none; border-radius: 14px; display: grid; place-items: center; background: var(--primary-soft); }
.a-ic svg { width: 22px; fill: var(--primary); }
.action.primary .a-ic { background: rgba(255, 255, 255, 0.18); }
.action.primary .a-ic svg { fill: #fff; }
.a-text { display: flex; flex-direction: column; gap: 2px; flex: 1; }
.a-text strong { font-size: 15.5px; color: inherit; }
.a-text small { font-size: 13px; color: var(--muted); }
.action.primary .a-text small { color: rgba(255, 255, 255, 0.85); }
.arrow { font-size: 20px; color: var(--primary); }
.action.primary .arrow { color: #fff; }
.welcome > .chips-label { margin: 26px 0 10px; font-size: 12px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
.chips { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; }
.chip {
  background: var(--panel); color: var(--body); border: 1px solid var(--line); border-radius: 999px; cursor: pointer;
  padding: 8px 15px; font-size: 13.5px; font-weight: 600; transition: all 0.15s;
}
.chip:disabled { opacity: 0.5; cursor: default; }
.chip:not(:disabled):hover { border-color: var(--primary); color: var(--primary); }
.chips.inline { justify-content: flex-start; margin-top: 10px; }

/* messages */
.row { display: flex; gap: 10px; margin-bottom: 18px; align-items: flex-start; }
.row.user { justify-content: flex-end; }
.content { display: flex; flex-direction: column; max-width: 76%; min-width: 0; }
.content.wide { width: min(100%, 600px); }
.user .content { align-items: flex-end; }
.badge { width: 34px; height: 34px; flex: none; border-radius: 11px; display: grid; place-items: center; background: var(--primary); }
.badge svg { width: 16px; fill: #fff; }
.bubble { padding: 12px 16px; border-radius: 18px; line-height: 1.6; white-space: pre-wrap; font-size: 14.5px; }
.user .bubble { background: var(--user-bubble); color: #fff; border-bottom-right-radius: 6px; box-shadow: 0 8px 18px -10px rgba(13, 138, 138, 0.7); }
.bot .bubble { background: var(--bot-bubble); color: var(--text); border-top-left-radius: 6px; }
.err .bubble { background: #fff0f0; color: #b4262b; border: 1px solid #f6cfd0; }
.time { font-size: 11px; color: var(--muted); margin-top: 4px; padding: 0 4px; }
.panel { margin-top: 10px; padding: 16px; border-radius: 16px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 10px 26px -22px rgba(11, 37, 69, 0.5); }

/* guided intake + request forms */
.intake.done, .handoff-form.done { opacity: 0.6; }
.field-label { display: block; font-size: 13px; font-weight: 700; color: var(--navy); margin: 4px 0 8px; }
.field-label small { font-weight: 500; color: var(--muted); margin-left: 4px; }
.sym-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
.sym-chip {
  padding: 6px 12px; border-radius: 999px; font-size: 13px; font-weight: 600; cursor: pointer;
  background: var(--panel-2); color: var(--body); border: 1px solid var(--line); transition: all 0.15s;
}
.sym-chip:hover:not(:disabled) { border-color: var(--primary); }
.sym-chip.on { background: var(--primary); color: #fff; border-color: var(--primary); }
.handoff-form textarea, .ho-phone {
  width: 100%; resize: vertical; font: inherit; font-size: 14px; color: var(--text); background: var(--panel-2);
  border: 1.5px solid var(--line); border-radius: 12px; padding: 10px 12px; outline: 0; margin-bottom: 12px;
}
.handoff-form textarea:focus, .ho-phone:focus { border-color: var(--primary); box-shadow: 0 0 0 4px rgba(13, 138, 138, 0.12); }
.seg { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
.seg button {
  flex: 1; min-width: 84px; padding: 8px 6px; border-radius: 10px; font-size: 13px; font-weight: 600; cursor: pointer;
  background: var(--panel-2); color: var(--body); border: 1px solid var(--line);
}
.seg button.on { background: var(--navy); color: #fff; border-color: var(--navy); }
.cta {
  width: 100%; padding: 12px; border: 0; border-radius: 12px; cursor: pointer; font-size: 15px; font-weight: 700;
  background: var(--primary); color: #fff; box-shadow: 0 10px 22px -12px rgba(13, 138, 138, 0.9); transition: background 0.2s;
}
.cta:hover:not(:disabled) { background: var(--primary-dark); }
.cta:disabled { background: #a9bcc8; box-shadow: none; cursor: not-allowed; }
.fine { font-size: 12px; color: var(--muted); margin: 10px 0 0; text-align: center; }
.intake { padding: 12px 14px; }
.intake.done { padding: 8px 14px; }
.step-meta { display: flex; align-items: center; gap: 10px; font-size: 11.5px; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
.step-bar { flex: 1; height: 4px; border-radius: 4px; background: var(--panel-2); overflow: hidden; }
.step-bar span { display: block; height: 100%; background: var(--primary); border-radius: 4px; transition: width 0.4s; }
.intake:not(.done) .step-meta { margin-bottom: 12px; }
.link.small { padding: 0; font-size: 12px; text-transform: none; letter-spacing: 0; }
.remember { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; padding: 10px 12px; border-radius: 12px; background: var(--primary-soft); font-size: 13px; color: var(--text); }
.type-hint { margin: 2px 0 10px; font-size: 12.5px; color: var(--muted); }
.intake-btns { display: flex; flex-wrap: wrap; gap: 8px; }
.intake-btns:empty { display: none; }
.intake .seg { margin-bottom: 0; }
.intake .seg button:hover:not(:disabled), .scale .sc:hover:not(:disabled) { border-color: var(--primary); color: var(--primary-dark); }
.scale { display: grid; grid-template-columns: repeat(10, 1fr); gap: 6px; margin-bottom: 4px; }
.sc {
  aspect-ratio: 1; max-height: 44px; border-radius: 10px; font-weight: 800; font-size: 14px; cursor: pointer; color: var(--text);
  background: color-mix(in srgb, var(--c) 10%, var(--panel)); border: 1.5px solid color-mix(in srgb, var(--c) 40%, var(--line));
}
.sc.lo { --c: #22b07d; }
.sc.mid { --c: #d18a00; }
.sc.hi { --c: var(--coral); }
.sc:hover:not(:disabled) { background: var(--c); color: #fff; }
.scale-ends { grid-column: 1 / -1; display: flex; justify-content: space-between; font-size: 11.5px; color: var(--muted); margin-bottom: 8px; }
.em-calls { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 12px; }
.em-call { display: flex; flex-direction: column; align-items: center; padding: 10px; border-radius: 12px; text-decoration: none; background: var(--coral); color: #fff; box-shadow: 0 10px 20px -12px rgba(229, 72, 77, 0.9); }
.em-call b { font-size: 20px; letter-spacing: 0.02em; }
.em-call small { font-size: 11.5px; opacity: 0.9; }
.em-call:hover { filter: brightness(1.08); }
.ho-kinds { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 12px; }
.ho-kind {
  display: flex; flex-direction: column; gap: 3px; text-align: left; padding: 12px; border-radius: 12px; cursor: pointer;
  background: var(--panel-2); border: 1.5px solid var(--line); color: var(--text); font: inherit;
}
.ho-kind strong { font-size: 13.5px; }
.ho-kind small { font-size: 12px; color: var(--muted); }
.ho-kind.on { border-color: var(--primary); background: var(--primary-soft); }
.ho-phone { display: block; resize: none; }
.handoff-card { background: var(--primary-soft); border-color: color-mix(in srgb, var(--primary) 30%, transparent); }
.handoff-card .appt-ic { background: var(--panel); font-size: 15px; }
.offer { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 10px; font-size: 12.5px; color: var(--muted); }
.assess .offer { padding-top: 12px; border-top: 1px solid var(--line); }
.row.notice { justify-content: center; }
.notice-line { margin: 0 auto; display: flex; align-items: center; gap: 8px; padding: 6px 14px; border-radius: 999px; background: var(--panel-2); border: 1px solid var(--line); font-size: 12.5px; color: var(--body); }
.notice-line small { color: var(--muted); font-size: 11px; }
.badge.staff { background: var(--navy); color: #fff; font-weight: 800; font-size: 12px; }
.staff-name { font-size: 12px; font-weight: 700; color: var(--primary-dark); margin: 0 0 4px 4px; }
.staff .bubble { background: var(--panel); color: var(--text); border: 1.5px solid var(--primary); border-top-left-radius: 6px; }
.staff-bar {
  display: flex; align-items: center; gap: 10px; margin: 10px 18px 0; padding: 9px 14px; border-radius: 12px; font-size: 13px;
  background: var(--primary-soft); color: var(--text); border: 1px solid color-mix(in srgb, var(--primary) 30%, transparent);
}
.staff-bar.open { background: #fff8e6; border-color: #f3d99a; }
.sb-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--primary); flex: none; animation: pulse 1.6s infinite; }
.staff-bar.open .sb-dot { background: #d18a00; }
.sb-text { flex: 1; min-width: 0; }
.sb-text small { color: var(--muted); }

/* assessment */
.em-banner {
  display: flex; gap: 12px; padding: 14px; margin: -2px -2px 14px; border-radius: 12px; background: #fff0f0; border: 1px solid #f3b4b6; color: #7f1d1d;
}
.em-ic { width: 32px; height: 32px; flex: none; border-radius: 50%; display: grid; place-items: center; background: var(--coral); color: #fff; font-weight: 800; font-size: 18px; animation: pulse 1.6s infinite; }
@keyframes pulse { 0% { box-shadow: 0 0 0 0 rgba(229, 72, 77, 0.5); } 70%, 100% { box-shadow: 0 0 0 10px rgba(229, 72, 77, 0); } }
.em-banner strong { font-size: 15.5px; color: #991b1b; }
.em-banner p { margin: 4px 0 0; font-size: 13.5px; line-height: 1.5; }
.em-banner ul { margin: 8px 0 0; padding-left: 18px; font-size: 13px; }
.assess.emergency { border-color: #f3b4b6; }
.as-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.as-title { font-size: 12px; font-weight: 800; letter-spacing: 0.1em; text-transform: uppercase; color: var(--muted); }
.urg { --c: #22b07d; font-size: 12.5px; font-weight: 800; padding: 4px 10px; border-radius: 999px; color: var(--c); background: color-mix(in srgb, var(--c) 12%, var(--panel)); border: 1px solid color-mix(in srgb, var(--c) 40%, transparent); }
.urg.soon, .urg.urgent { --c: #c27c00; }
.urg.emergency { --c: var(--coral); }
.urg-note { margin: 6px 0 14px; font-size: 13.5px; color: var(--body); }
.as-sub { font-size: 13px; font-weight: 800; color: var(--navy); margin: 14px 0 8px; }
.as-sub small { font-weight: 500; color: var(--muted); }
.cond + .cond { margin-top: 12px; }
.cond-top { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; }
.cond-name { display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 14.5px; color: var(--navy); }
.rank { width: 20px; height: 20px; border-radius: 6px; display: grid; place-items: center; font-size: 11px; background: var(--primary-soft); color: var(--primary-dark); }
.cond-pct { font-weight: 800; font-size: 14px; color: var(--navy); font-variant-numeric: tabular-nums; }
.bar { height: 8px; border-radius: 99px; background: var(--panel-2); margin-top: 6px; overflow: hidden; }
.bar span { display: block; height: 100%; border-radius: 99px; background: var(--primary); animation: grow 0.8s ease both; }
@keyframes grow { from { width: 0 !important; } }
.cond-why { margin: 5px 0 0; font-size: 12.5px; color: var(--muted); line-height: 1.45; }
.advice { margin-top: 14px; padding: 12px 14px; border-radius: 12px; background: var(--primary-soft); }
.advice strong { font-size: 13px; color: var(--primary-dark); }
.advice p { margin: 4px 0 0; font-size: 13.5px; line-height: 1.55; color: var(--text); }
.doc-row { display: flex; align-items: center; gap: 12px; padding: 10px 0; border-top: 1px solid var(--line); }
.doc-av { width: 40px; height: 40px; border-radius: 50%; object-fit: cover; flex: none; }
.doc-av.initials { display: grid; place-items: center; font-weight: 800; font-size: 13px; color: #fff; background: linear-gradient(135deg, #12a5a0, #0b6f8f); }
.doc-info { display: flex; flex-direction: column; flex: 1; min-width: 0; }
.doc-info strong { font-size: 14px; color: var(--navy); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.doc-info small { font-size: 12px; color: var(--muted); }
.doc-btns { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.mini { padding: 7px 12px; border-radius: 9px; font-size: 12.5px; font-weight: 700; cursor: pointer; background: var(--panel); color: var(--primary-dark); border: 1px solid var(--line); white-space: nowrap; }
.mini.primary { background: var(--primary); color: #fff; border-color: var(--primary); }
.mini:disabled { opacity: 0.5; cursor: default; }
.disclaimer { margin: 12px 0 0; padding-top: 10px; border-top: 1px dashed var(--line); font-size: 11.5px; line-height: 1.5; color: var(--muted); }

/* booking */
.doc-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 8px; margin-top: 10px; }
.doc-card {
  display: flex; align-items: center; gap: 12px; text-align: left; padding: 10px 12px; border-radius: 14px; cursor: pointer;
  background: var(--panel); border: 1.5px solid var(--line); color: var(--text); transition: all 0.15s;
}
.doc-card:not(:disabled):hover { border-color: var(--primary); transform: translateY(-1px); }
.doc-card:disabled { opacity: 0.5; cursor: default; }
.doc-card.picked { opacity: 1; border-color: var(--primary); background: var(--primary-soft); }
.day-tabs { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 10px; }
.day-tabs button {
  flex: none; padding: 7px 12px; border-radius: 999px; font-size: 12.5px; font-weight: 600; cursor: pointer;
  background: var(--panel-2); color: var(--body); border: 1px solid var(--line);
}
.day-tabs button.on { background: var(--navy); color: #fff; border-color: var(--navy); }
.slot-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(72px, 1fr)); gap: 6px; }
.slot {
  padding: 8px 0; border-radius: 10px; font-size: 13px; font-weight: 600; cursor: pointer; font-variant-numeric: tabular-nums;
  background: var(--panel); color: var(--text); border: 1.5px solid var(--line); transition: all 0.15s;
}
.slot:not(:disabled):hover { border-color: var(--primary); color: var(--primary); }
.slot:disabled { opacity: 0.5; cursor: default; }
.slot.picked { opacity: 1; background: var(--primary); color: #fff; border-color: var(--primary); }
.link { background: transparent; border: 0; color: var(--primary); padding: 10px 0 0; font-size: 13px; font-weight: 700; cursor: pointer; }
.appt-card { display: flex; align-items: center; gap: 12px; margin-top: 10px; padding: 12px 14px; border-radius: 14px; background: #ecfaf3; border: 1px solid #b7e9cf; }
.appt-card strong { display: block; font-size: 14px; color: var(--navy); }
.appt-card small { color: var(--muted); font-size: 12.5px; }
.appt-ic { width: 30px; height: 30px; flex: none; border-radius: 50%; display: grid; place-items: center; background: #22b07d; color: #fff; font-weight: 800; }
.appt-card.cancelled { background: var(--panel-2); border-color: var(--line); }
.appt-card.cancelled .appt-ic { background: var(--muted); }

/* document answers */
.sources { display: flex; flex-direction: column; gap: 6px; margin-top: 8px; }
.src { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; font-size: 13px; }
.src summary { display: flex; justify-content: space-between; gap: 12px; padding: 8px 12px; cursor: pointer; list-style: none; }
.src summary::-webkit-details-marker { display: none; }
.src-name { font-weight: 700; color: var(--primary-dark); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.src-score { color: var(--muted); flex: none; font-size: 12px; }
.src p { margin: 0; padding: 0 12px 10px; color: var(--body); white-space: pre-wrap; line-height: 1.5; }
.conf { margin-top: 8px; font-size: 12.5px; }
.conf-level {
  --c: #22b07d; display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; font-weight: 700;
  color: var(--c); border: 1px solid color-mix(in srgb, var(--c) 40%, transparent); background: color-mix(in srgb, var(--c) 10%, var(--panel));
}
.conf.medium .conf-level { --c: #c27c00; }
.conf.low .conf-level { --c: var(--coral); }
.conf-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--c); }

.typing { display: flex; gap: 5px; align-items: center; padding: 14px 16px; background: var(--bot-bubble); }
.typing span { width: 7px; height: 7px; border-radius: 50%; background: var(--primary); animation: dots 1.2s infinite ease-in-out; }
.typing span:nth-child(2) { animation-delay: 0.15s; }
.typing span:nth-child(3) { animation-delay: 0.3s; }
@keyframes dots { 0%, 80%, 100% { transform: translateY(0); opacity: 0.4; } 40% { transform: translateY(-6px); opacity: 1; } }
.msg-enter-active { transition: all 0.35s ease; }
.msg-enter-from { opacity: 0; transform: translateY(10px); }
@keyframes rise { from { opacity: 0; transform: translateY(12px); } }

.composer {
  display: flex; align-items: flex-end; gap: 10px; margin: 12px 18px 0; padding: 8px 8px 8px 16px;
  background: var(--panel); border: 1.5px solid var(--line); border-radius: 16px; transition: border-color 0.2s, box-shadow 0.2s;
}
.composer:focus-within { border-color: var(--primary); box-shadow: 0 0 0 4px rgba(13, 138, 138, 0.12); }
.composer textarea {
  flex: 1; border: 0; outline: 0; resize: none; font: inherit; font-size: 14.5px; padding: 8px 0;
  background: transparent; max-height: 140px; color: var(--text);
}
.composer textarea::placeholder { color: var(--muted); }
.send { width: 42px; height: 42px; padding: 0; border: 0; border-radius: 12px; display: grid; place-items: center; cursor: pointer; background: var(--primary); transition: transform 0.15s, background 0.2s; }
.send:not(:disabled):hover { transform: scale(1.06); background: var(--primary-dark); }
.send:disabled { background: #b5c6d2; cursor: default; }
.send svg { width: 18px; fill: #fff; }
.foot { text-align: center; font-size: 11.5px; color: var(--muted); margin: 8px 18px 12px; }

/* ---------- right: assistant profile ---------- */
.assistant {
  position: relative; display: flex; flex-direction: column; align-items: center; text-align: center; padding: 26px 22px; overflow: hidden;
  border-radius: 20px; color: #fff; background: linear-gradient(160deg, #0d8a8a 0%, #0b6f8f 55%, #0b2545 100%); box-shadow: var(--shadow);
}
.assistant::before { content: ''; position: absolute; width: 300px; height: 300px; border-radius: 50%; right: -120px; top: -120px; background: rgba(255, 255, 255, 0.07); }
.avatar-stage { position: relative; width: 180px; height: 190px; display: grid; place-items: center; }
.avatar { width: 170px; height: 188px; position: relative; z-index: 2; filter: drop-shadow(0 12px 24px rgba(0, 0, 0, 0.25)); }
.pulse { position: absolute; width: 166px; height: 166px; top: 12px; border-radius: 50%; border: 2px solid rgba(255, 255, 255, 0.5); animation: ring 3s ease-out infinite; }
.pulse.delay { animation-delay: 1.5s; }
@keyframes ring { from { transform: scale(0.95); opacity: 0.8; } to { transform: scale(1.35); opacity: 0; } }
.assistant h1 { margin: 12px 0 2px; font-size: 24px; letter-spacing: -0.02em; }
.role { margin: 0; opacity: 0.85; font-size: 14px; }
.status { display: inline-flex; align-items: center; margin: 12px 0 0; padding: 6px 12px; border-radius: 999px; font-size: 13px; background: rgba(255, 255, 255, 0.15); }
.ecg { width: 100%; height: 46px; margin: 16px 0 4px; }
.ecg path { fill: none; stroke-linecap: round; stroke-linejoin: round; }
.ecg-base { stroke: rgba(255, 255, 255, 0.2); stroke-width: 2; }
.ecg-pulse { stroke: #7ee3da; stroke-width: 2.5; stroke-dasharray: 90 310; animation: ecg 2.4s linear infinite; }
@keyframes ecg { from { stroke-dashoffset: 400; } to { stroke-dashoffset: 0; } }
.features { list-style: none; padding: 0; margin: 6px 0 0; width: 100%; text-align: left; font-size: 13.5px; }
.features li { display: flex; gap: 10px; align-items: center; padding: 9px 0; border-bottom: 1px solid rgba(255, 255, 255, 0.14); }
.ic { width: 22px; height: 22px; flex: none; border-radius: 50%; display: grid; place-items: center; font-size: 12px; background: rgba(255, 255, 255, 0.2); }
.side-sos { margin-top: auto; width: 100%; padding: 12px; border-radius: 12px; background: rgba(0, 0, 0, 0.2); font-size: 13px; display: flex; flex-direction: column; gap: 2px; }
.side-sos strong { color: #ffb4b6; }

/* ---------- inside the doctor/admin dashboard: dark variant, two columns ---------- */
.shell.embedded {
  --navy: #e6eef7; --text: #dbe7f3; --body: #b6c4d4; --muted: #7b8ba3;
  --primary: #14b8a6; --primary-dark: #0d9488; --primary-soft: rgba(20, 184, 166, 0.12);
  --panel: #0c1522; --panel-2: #0a111c; --line: rgba(34, 211, 238, 0.14);
  --bot-bubble: #111e30; --user-bubble: linear-gradient(135deg, #0d9488, #0e7490); --shadow: none;
  grid-template-columns: 240px minmax(0, 1fr); max-width: none; padding: 0; height: calc(100vh - 64px - 48px);
}
.embedded .seg button.on, .embedded .day-tabs button.on { background: var(--primary); border-color: var(--primary); color: #04121a; }
.embedded .welcome-avatar { background: #fff; }
.embedded .staff-bar.open { background: rgba(209, 138, 0, 0.12); border-color: rgba(209, 138, 0, 0.4); }

/* ---------- responsive ---------- */
@media (max-width: 1200px) {
  .shell { grid-template-columns: 260px minmax(0, 1fr); }
  .assistant { display: none; }
}
@media (max-width: 900px) {
  .shell, .shell.embedded { grid-template-columns: 1fr; padding: 12px; gap: 12px; height: calc(100vh - 68px); }
  .shell.embedded { padding: 0; height: calc(100vh - 64px - 32px); }
  .history {
    position: fixed; z-index: 40; top: 0; left: 0; bottom: 0; width: 290px; border-radius: 0 20px 20px 0;
    transform: translateX(-100%); transition: transform 0.25s ease;
  }
  .history.open { transform: none; }
  .scrim { display: block; position: fixed; inset: 0; z-index: 35; background: rgba(11, 37, 69, 0.35); }
  .menu { display: grid; place-items: center; }
  .mini-avatar { display: none; }
  .pill span { display: none; }
  .content { max-width: 90%; }
  .content.wide { width: 100%; }
  .messages { padding: 16px; }
  .composer { margin: 10px 12px 0; }
  .sev { grid-template-columns: 1fr; }
  .doc-row { flex-wrap: wrap; }
  .doc-btns { width: 100%; justify-content: flex-start; padding-left: 52px; }
}
</style>
