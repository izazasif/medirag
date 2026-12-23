<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../../api'

// Chatbot training files: the documents the assistant answers from.
const files = ref([])
const uploading = ref(false)
const results = ref([]) // { name, ok, msg }
const sources = ref([])
const totalChunks = ref(0)
const dragging = ref(false)
const fileInput = ref(null)
const error = ref('')
const rebuilding = ref(false)
const rebuildMsg = ref('')

async function refresh() {
  error.value = ''
  try {
    const [s, st] = await Promise.all([api.sources(), api.stats()])
    sources.value = s.sources
    totalChunks.value = st.chunks_indexed
  } catch (e) {
    error.value = e.message
  }
}

function pick(e) {
  files.value = [...(e.target.files || [])]
}

function drop(e) {
  dragging.value = false
  files.value = [...e.dataTransfer.files]
}

async function upload() {
  uploading.value = true
  results.value = []
  for (const f of files.value) {
    try {
      const r = await api.upload(f)
      results.value.push({ name: f.name, ok: true, msg: `${r.chunks_added} chunks indexed` })
    } catch (e) {
      results.value.push({ name: f.name, ok: false, msg: e.message })
    }
  }
  files.value = []
  if (fileInput.value) fileInput.value.value = ''
  uploading.value = false
  refresh()
}

async function remove(name) {
  if (!confirm(`Remove "${name}" from the chatbot? It will stop answering from this file.`)) return
  try {
    await api.deleteSource(name)
  } catch (e) {
    error.value = e.message
  }
  refresh()
}

async function rebuild() {
  rebuilding.value = true
  rebuildMsg.value = ''
  try {
    const r = await api.rebuildSuggestions()
    rebuildMsg.value = `Topic chips rebuilt for ${Object.keys(r).length} file(s).`
  } catch (e) {
    error.value = e.message
  } finally {
    rebuilding.value = false
  }
}

onMounted(refresh)
</script>

<template>
  <div class="page-title">
    <div>
      <h1>Chatbot training files</h1>
      <p>The assistant answers only from these documents. {{ sources.length }} files · {{ totalChunks }} chunks indexed.</p>
    </div>
    <span class="spacer"></span>
    <button :disabled="rebuilding || !sources.length" @click="rebuild">{{ rebuilding ? 'Rebuilding…' : 'Rebuild topic chips' }}</button>
  </div>
  <p v-if="rebuildMsg" class="okmsg">{{ rebuildMsg }}</p>
  <p v-if="error" class="err">{{ error }}</p>

  <section class="panel block">
    <div class="panel-head"><h2>Upload</h2></div>
    <label :class="['drop', { dragging }]" @dragover.prevent="dragging = true" @dragleave="dragging = false" @drop.prevent="drop">
      <input ref="fileInput" type="file" multiple accept=".pdf,.txt,.md" hidden @change="pick" />
      <span class="mono">{{ files.length ? files.map((f) => f.name).join(', ') : '[ drop .pdf / .txt / .md files here, or click to choose ]' }}</span>
    </label>
    <button class="solid" :disabled="!files.length || uploading" @click="upload">
      {{ uploading ? 'Indexing…' : `Train on ${files.length || ''} file(s)` }}
    </button>
    <div v-for="r in results" :key="r.name" :class="r.ok ? 'okmsg' : 'err'">{{ r.name }}: {{ r.msg }}</div>
  </section>

  <section class="panel">
    <div class="panel-head"><h2>Indexed files</h2></div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>File</th><th class="num">Chunks</th><th class="num">Share</th><th></th></tr></thead>
        <tbody>
          <tr v-for="s in sources" :key="s.source">
            <td class="mono">{{ s.source }}</td>
            <td class="num">{{ s.chunks }}</td>
            <td class="num">{{ totalChunks ? Math.round((s.chunks / totalChunks) * 100) : 0 }}%</td>
            <td class="num"><button class="sm danger" @click="remove(s.source)">Remove</button></td>
          </tr>
        </tbody>
      </table>
      <p v-if="!sources.length && !error" class="empty">No training files yet. Upload one above.</p>
    </div>
  </section>
</template>

<style scoped>
.block { margin-bottom: 16px; }
.drop {
  display: block; border: 1px dashed var(--d-line-strong); border-radius: 4px; padding: 34px; text-align: center;
  color: var(--d-muted); cursor: pointer; margin-bottom: 12px; font-size: 13px; transition: all 0.15s;
}
.drop:hover, .drop.dragging { border-color: var(--d-cyan); background: var(--d-cyan-soft); color: var(--d-cyan); }
</style>
