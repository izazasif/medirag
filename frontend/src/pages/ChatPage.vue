<script setup>
import { computed, nextTick, ref, onMounted } from 'vue'
import { api } from '../api'
import DoctorAvatar from '../components/DoctorAvatar.vue'

const messages = ref([]) // { role: 'user' | 'bot', text, sources?, error?, time }
const input = ref('')
const nameIzazInput = ref('')
const loading = ref(false)
const talking = ref(false)
const listEl = ref(null)
const inputEl = ref(null)
let talkTimer

const suggestions = [
  'Summarize the key points in the documents',
  'What services are offered?',
  'Who should I contact for help?',
  'What are the opening hours?',
]

const mood = computed(() => (loading.value ? 'thinking' : talking.value ? 'talking' : 'idle'))

const now = () => new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
const relevance = (d) => Math.max(0, Math.round((1 - d) * 100))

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
  messages.value.push({ role: 'user', text: question, time: now() })
  input.value = ''
  nextTick(autoGrow)
  loading.value = true
  scrollDown()
  try {
    const res = await api.ask(question)
    messages.value.push({ role: 'bot', text: res.answer, sources: res.sources, time: now() })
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
  const res = await api.doctor()
  nameIzazInput.value = res.name
})


function clearChat() {
  messages.value = []
}
</script>

<template>
  <div class="shell">
    <span class="blob b1" aria-hidden="true"></span>
    <span class="blob b2" aria-hidden="true"></span>

    <!-- Assistant profile -->
    <aside class="assistant">
      <div class="avatar-stage">
        <span class="pulse"></span>
        <span class="pulse delay"></span>
        <div class="avatar"><DoctorAvatar :mood="mood" /></div>
        <span class="float f1">+</span>
        <span class="float f2">♥</span>
        <span class="float f3">+</span>
      </div>

      <div class="identity">
        <h1>{{ nameIzazInput }}</h1>
        <p class="role">AI Medical Assistant</p>
        <p class="status">
          <span class="dot"></span>
          {{ mood === 'thinking' ? 'Reviewing documents…' : 'Online · ready to help' }}
        </p>
      </div>

      <svg class="ecg" viewBox="0 0 300 60" preserveAspectRatio="none" aria-hidden="true">
        <path class="ecg-base" d="M0 30 H90 L100 30 L108 12 L116 48 L124 6 L132 54 L140 30 H300" />
        <path class="ecg-pulse" pathLength="400" d="M0 30 H90 L100 30 L108 12 L116 48 L124 6 L132 54 L140 30 H300" />
      </svg>

      <ul class="features">
        <li><span class="ic">✓</span> Answers grounded in verified documents</li>
        <li><span class="ic">✓</span> Sources shown with every answer</li>
        <li><span class="ic">✓</span> Available around the clock</li>
      </ul>

      <p class="disclaimer">
        For information only. Not a substitute for professional medical advice, diagnosis or
        treatment. In an emergency, call your local emergency number.
      </p>
    </aside>

    <!-- Chat -->
    <section class="chat">
      <header class="chat-head">
        <div class="mini-avatar"><DoctorAvatar :mood="mood" /></div>
        <div>
          <strong>Dr. Aria</strong>
          <span class="sub">{{ loading ? 'typing…' : 'Typically replies in a few seconds' }}</span>
        </div>
        <button v-if="messages.length" class="ghost" title="Clear conversation" @click="clearChat">
          New chat
        </button>
      </header>

      <div ref="listEl" class="messages">
        <div v-if="!messages.length" class="welcome">
          <div class="welcome-icon">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.6-9.2C.9 8.4 3 4.5 6.7 4.5c2.1 0 3.6 1.2 4.3 2.4h2c.7-1.2 2.2-2.4 4.3-2.4 3.7 0 5.8 3.9 4.3 7.3C19.5 16.4 12 21 12 21z" /></svg>
          </div>
          <h2>Hello, how can I help you today?</h2>
          <p>Ask me anything about the documents in our knowledge base. I'll answer and show where the information came from.</p>
          <div class="chips">
            <button v-for="s in suggestions" :key="s" class="chip" @click="send(s)">{{ s }}</button>
          </div>
        </div>

        <TransitionGroup name="msg">
          <div v-for="(m, i) in messages" :key="i" :class="['row', m.role, { err: m.error }]">
            <div v-if="m.role === 'bot'" class="badge" aria-hidden="true">
              <svg viewBox="0 0 24 24"><path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z" /></svg>
            </div>
            <div class="content">
              <div class="bubble">{{ m.text }}</div>
              <div v-if="m.sources?.length" class="sources">
                <details v-for="(s, j) in m.sources" :key="j" class="src">
                  <summary>
                    <span class="src-name">📄 {{ s.source }}</span>
                    <span class="src-score">{{ relevance(s.distance) }}% match</span>
                  </summary>
                  <p>{{ s.text }}</p>
                </details>
              </div>
              <span class="time">{{ m.time }}</span>
            </div>
          </div>
        </TransitionGroup>

        <div v-if="loading" class="row bot">
          <div class="badge" aria-hidden="true">
            <svg viewBox="0 0 24 24"><path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z" /></svg>
          </div>
          <div class="bubble typing"><span></span><span></span><span></span></div>
        </div>
      </div>

      <form class="composer" @submit.prevent="send()">
        <textarea
          ref="inputEl"
          v-model="input"
          rows="1"
          placeholder="Describe your question…"
          :disabled="loading"
          @input="autoGrow"
          @keydown="onKey"
        ></textarea>
        <button class="send" :disabled="loading || !input.trim()" aria-label="Send">
          <svg viewBox="0 0 24 24"><path d="M3 11.5 21 3l-8.5 18-2.2-7.3L3 11.5z" /></svg>
        </button>
      </form>
      <p class="foot">Dr. Aria is an AI and can make mistakes. Always confirm with a healthcare professional.</p>
    </section>
  </div>
</template>

<style scoped>
.shell {
  position: relative;
  display: grid;
  grid-template-columns: 340px 1fr;
  gap: 24px;
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px;
  height: calc(100vh - 64px);
}

/* soft background blobs */
.blob { position: fixed; border-radius: 50%; filter: blur(70px); opacity: 0.45; z-index: -1; }
.b1 { width: 420px; height: 420px; background: #99f6e4; top: 80px; left: -120px; animation: drift 18s ease-in-out infinite; }
.b2 { width: 380px; height: 380px; background: #bfdbfe; bottom: -100px; right: -80px; animation: drift 22s ease-in-out infinite reverse; }
@keyframes drift { 50% { transform: translate(40px, -30px) scale(1.08); } }

/* ---------- assistant panel ---------- */
.assistant {
  background: linear-gradient(165deg, #0f766e 0%, #0e7490 55%, #1e40af 100%);
  color: #fff;
  border-radius: var(--radius-lg);
  padding: 28px 24px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  box-shadow: var(--shadow-lg);
  overflow: hidden;
  position: relative;
}
.avatar-stage { position: relative; width: 190px; height: 200px; display: grid; place-items: center; }
.avatar { width: 180px; height: 198px; position: relative; z-index: 2; filter: drop-shadow(0 12px 24px rgba(0, 0, 0, 0.25)); }
.pulse {
  position: absolute; width: 176px; height: 176px; top: 14px; border-radius: 50%;
  border: 2px solid rgba(255, 255, 255, 0.5); animation: ring 3s ease-out infinite;
}
.pulse.delay { animation-delay: 1.5s; }
@keyframes ring { from { transform: scale(0.95); opacity: 0.8; } to { transform: scale(1.35); opacity: 0; } }
.float { position: absolute; z-index: 3; font-weight: 700; color: #fff; opacity: 0.85; animation: float 5s ease-in-out infinite; }
.f1 { top: 10px; left: 0; font-size: 26px; }
.f2 { top: 40px; right: -6px; font-size: 20px; color: #fda4af; animation-delay: 1.2s; }
.f3 { bottom: 30px; left: -4px; font-size: 18px; animation-delay: 2.4s; }
@keyframes float { 50% { transform: translateY(-10px) rotate(10deg); } }

.identity h1 { margin: 14px 0 2px; font-size: 26px; letter-spacing: -0.02em; }
.role { margin: 0; opacity: 0.85; font-size: 14px; }
.status {
  display: inline-flex; align-items: center; gap: 8px; margin: 12px 0 0;
  background: rgba(255, 255, 255, 0.14); padding: 6px 12px; border-radius: 999px; font-size: 13px;
}
.dot { width: 8px; height: 8px; border-radius: 50%; background: #4ade80; box-shadow: 0 0 0 0 rgba(74, 222, 128, 0.7); animation: online 2s infinite; }
@keyframes online { 70% { box-shadow: 0 0 0 8px rgba(74, 222, 128, 0); } 100% { box-shadow: 0 0 0 0 rgba(74, 222, 128, 0); } }

.ecg { width: 100%; height: 50px; margin: 18px 0 6px; }
.ecg path { fill: none; stroke-linecap: round; stroke-linejoin: round; }
.ecg-base { stroke: rgba(255, 255, 255, 0.18); stroke-width: 2; }
.ecg-pulse { stroke: #5eead4; stroke-width: 2.5; stroke-dasharray: 90 310; animation: ecg 2.4s linear infinite; filter: drop-shadow(0 0 4px #5eead4); }
@keyframes ecg { from { stroke-dashoffset: 400; } to { stroke-dashoffset: 0; } }

.features { list-style: none; padding: 0; margin: 8px 0 0; text-align: left; width: 100%; font-size: 14px; }
.features li { display: flex; gap: 10px; align-items: center; padding: 8px 0; border-bottom: 1px solid rgba(255, 255, 255, 0.12); }
.ic { width: 22px; height: 22px; flex: none; border-radius: 50%; background: rgba(255, 255, 255, 0.18); display: grid; place-items: center; font-size: 12px; }
.disclaimer { margin-top: auto; padding-top: 18px; font-size: 11.5px; line-height: 1.5; opacity: 0.7; }

/* ---------- chat panel ---------- */
.chat {
  display: flex; flex-direction: column; min-height: 0;
  background: rgba(255, 255, 255, 0.82);
  backdrop-filter: blur(14px);
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
  overflow: hidden;
}
.chat-head {
  display: flex; align-items: center; gap: 12px; padding: 14px 20px;
  border-bottom: 1px solid var(--line);
}
.chat-head strong { display: block; font-size: 15px; }
.chat-head .sub { font-size: 12.5px; color: var(--muted); }
.mini-avatar { width: 42px; height: 46px; flex: none; }
.ghost {
  margin-left: auto; background: transparent; color: var(--primary); border: 1px solid var(--line);
  padding: 7px 14px; font-size: 13px;
}
.ghost:hover { background: var(--primary-soft); }

.messages { flex: 1; overflow-y: auto; padding: 24px; scroll-behavior: smooth; }

.welcome { max-width: 520px; margin: 4vh auto 0; text-align: center; animation: rise 0.6s ease both; }
.welcome-icon {
  width: 64px; height: 64px; margin: 0 auto 16px; border-radius: 20px; display: grid; place-items: center;
  background: linear-gradient(135deg, #14b8a6, #3b82f6); box-shadow: 0 10px 24px rgba(20, 184, 166, 0.35);
}
.welcome-icon svg { width: 30px; fill: #fff; animation: beat 1.4s ease-in-out infinite; }
@keyframes beat { 0%, 100% { transform: scale(1); } 15% { transform: scale(1.18); } 30% { transform: scale(1); } 45% { transform: scale(1.12); } }
.welcome h2 { margin: 0 0 8px; font-size: 22px; letter-spacing: -0.01em; }
.welcome p { color: var(--muted); margin: 0 0 22px; line-height: 1.55; }
.chips { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; }
.chip {
  background: #fff; color: var(--text); border: 1px solid var(--line); border-radius: 999px;
  padding: 9px 16px; font-size: 13.5px; transition: all 0.2s;
}
.chip:hover { border-color: var(--primary); color: var(--primary); transform: translateY(-2px); box-shadow: 0 6px 14px rgba(13, 148, 136, 0.15); }

.row { display: flex; gap: 10px; margin-bottom: 18px; align-items: flex-start; }
.row.user { justify-content: flex-end; }
.content { display: flex; flex-direction: column; max-width: 76%; }
.user .content { align-items: flex-end; }
.badge {
  width: 34px; height: 34px; flex: none; border-radius: 12px; display: grid; place-items: center;
  background: linear-gradient(135deg, #14b8a6, #0ea5e9);
}
.badge svg { width: 16px; fill: #fff; }
.bubble { padding: 12px 16px; border-radius: 18px; line-height: 1.6; white-space: pre-wrap; font-size: 14.5px; }
.user .bubble { background: linear-gradient(135deg, #0d9488, #0284c7); color: #fff; border-bottom-right-radius: 6px; box-shadow: 0 6px 16px rgba(2, 132, 199, 0.25); }
.bot .bubble { background: #fff; border: 1px solid var(--line); border-top-left-radius: 6px; box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04); }
.err .bubble { background: #fef2f2; border-color: #fecaca; color: #991b1b; }
.time { font-size: 11px; color: var(--muted); margin-top: 4px; padding: 0 4px; }

.sources { display: flex; flex-direction: column; gap: 6px; margin-top: 8px; }
.src { background: var(--primary-soft); border: 1px solid #ccfbf1; border-radius: 12px; font-size: 13px; }
.src summary { display: flex; justify-content: space-between; gap: 12px; padding: 8px 12px; cursor: pointer; list-style: none; }
.src summary::-webkit-details-marker { display: none; }
.src-name { font-weight: 600; color: #115e59; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.src-score { color: #0f766e; flex: none; font-size: 12px; }
.src p { margin: 0; padding: 0 12px 10px; color: #334155; white-space: pre-wrap; line-height: 1.5; }

.typing { display: flex; gap: 5px; align-items: center; padding: 14px 16px; }
.typing span { width: 7px; height: 7px; border-radius: 50%; background: #14b8a6; animation: dots 1.2s infinite ease-in-out; }
.typing span:nth-child(2) { animation-delay: 0.15s; }
.typing span:nth-child(3) { animation-delay: 0.3s; }
@keyframes dots { 0%, 80%, 100% { transform: translateY(0); opacity: 0.4; } 40% { transform: translateY(-6px); opacity: 1; } }

.msg-enter-active { transition: all 0.35s ease; }
.msg-enter-from { opacity: 0; transform: translateY(10px); }
@keyframes rise { from { opacity: 0; transform: translateY(12px); } }

.composer {
  display: flex; align-items: flex-end; gap: 10px; margin: 0 20px; padding: 8px 8px 8px 16px;
  background: #fff; border: 1.5px solid var(--line); border-radius: 18px; transition: border-color 0.2s, box-shadow 0.2s;
}
.composer:focus-within { border-color: var(--primary); box-shadow: 0 0 0 4px rgba(20, 184, 166, 0.12); }
.composer textarea {
  flex: 1; border: 0; outline: 0; resize: none; font: inherit; font-size: 14.5px;
  padding: 8px 0; background: transparent; max-height: 140px; color: var(--text);
}
.send {
  width: 42px; height: 42px; padding: 0; border-radius: 13px; display: grid; place-items: center;
  background: linear-gradient(135deg, #0d9488, #0284c7); transition: transform 0.15s;
}
.send:not(:disabled):hover { transform: scale(1.06); }
.send svg { width: 18px; fill: #fff; }
.foot { text-align: center; font-size: 11.5px; color: var(--muted); margin: 8px 20px 12px; }

/* ---------- responsive ---------- */
@media (max-width: 900px) {
  .shell { grid-template-columns: 1fr; grid-template-rows: auto 1fr; padding: 12px 16px; gap: 12px; height: calc(100vh - 64px); }
  .assistant { flex-direction: row; text-align: left; padding: 14px 16px; gap: 14px; }
  .avatar-stage { width: 76px; height: 80px; flex: none; }
  .avatar { width: 72px; height: 80px; }
  .pulse { width: 70px; height: 70px; top: 4px; }
  .float, .ecg, .features, .disclaimer { display: none; }
  .identity h1 { margin: 0; font-size: 19px; }
  .status { margin-top: 6px; }
  .chat-head .mini-avatar { display: none; }
  .content { max-width: 88%; }
  .messages { padding: 16px; }
  .composer { margin: 0 12px; }
}
</style>
