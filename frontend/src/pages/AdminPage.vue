<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'

const files = ref([])
const uploading = ref(false)
const results = ref([]) // { name, ok, msg }
const sources = ref([])
const totalChunks = ref(0)
const dragging = ref(false)
const fileInput = ref(null)
const loadError = ref('')

async function refresh() {
  loadError.value = ''
  try {
    const [s, st] = await Promise.all([api.sources(), api.stats()])
    sources.value = s.sources
    totalChunks.value = st.chunks_indexed
  } catch (e) {
    loadError.value = e.message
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
      results.value.push({ name: f.name, ok: true, msg: `${r.chunks_added} chunks added` })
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
  if (!confirm(`Delete all chunks from "${name}"?`)) return
  try {
    await api.deleteSource(name)
  } catch (e) {
    loadError.value = e.message
  }
  refresh()
}

onMounted(refresh)
</script>

<template>
  <div class="card">
    <h2>Upload documents</h2>
    <p class="muted">Supported: .pdf, .txt, .md</p>
    <label
      :class="['drop', { dragging }]"
      @dragover.prevent="dragging = true"
      @dragleave="dragging = false"
      @drop.prevent="drop"
    >
      <input ref="fileInput" type="file" multiple accept=".pdf,.txt,.md" @change="pick" hidden />
      <span v-if="!files.length">Drag files here or click to choose</span>
      <span v-else>{{ files.map((f) => f.name).join(', ') }}</span>
    </label>
    <button :disabled="!files.length || uploading" @click="upload">
      {{ uploading ? 'Uploading…' : `Upload ${files.length || ''} file(s)` }}
    </button>
    <div v-for="r in results" :key="r.name" :class="r.ok ? 'ok' : 'error'">
      {{ r.name }}: {{ r.msg }}
    </div>
  </div>

  <div class="card">
    <div class="row">
      <h2>Indexed documents</h2>
      <span class="muted">{{ totalChunks }} chunks total</span>
    </div>
    <p v-if="loadError" class="error">{{ loadError }}</p>
    <table v-if="sources.length">
      <thead><tr><th>Source</th><th>Chunks</th><th></th></tr></thead>
      <tbody>
        <tr v-for="s in sources" :key="s.source">
          <td>{{ s.source }}</td>
          <td>{{ s.chunks }}</td>
          <td class="right"><button class="danger" @click="remove(s.source)">Delete</button></td>
        </tr>
      </tbody>
    </table>
    <p v-else-if="!loadError" class="muted">No documents yet.</p>
  </div>
</template>

<style scoped>
h2 { margin: 0 0 4px; font-size: 18px; }
.drop {
  display: block; border: 2px dashed #cbd5e1; border-radius: 10px; padding: 32px;
  text-align: center; color: #475569; cursor: pointer; margin: 12px 0;
}
.drop.dragging { border-color: #2563eb; background: #eff6ff; }
.row { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 12px; }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; padding: 8px; border-bottom: 1px solid #e5e7eb; }
.right { text-align: right; }
</style>
