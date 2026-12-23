<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { api } from '../../api'
import { fmtClock, LEVELS } from '../util'

// Live audit feed; refreshes itself every few seconds.
const props = defineProps({ limit: { type: Number, default: 40 }, every: { type: Number, default: 8000 } })
const events = ref([])
const error = ref('')
let timer

async function load() {
  try {
    events.value = (await api.events(props.limit)).events
    error.value = ''
  } catch (e) {
    error.value = e.message
  }
}

onMounted(() => {
  load()
  timer = setInterval(load, props.every)
})
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <div class="feed">
    <p v-if="error" class="err">{{ error }}</p>
    <p v-else-if="!events.length" class="empty">No activity yet.</p>
    <div v-for="e in events" :key="e.id" class="ev" :title="new Date(e.ts * 1000).toLocaleString()">
      <span class="t">{{ fmtClock(e.ts) }}</span>
      <span :class="['lv', e.level]">{{ LEVELS[e.level].icon }} {{ LEVELS[e.level].label }}</span>
      <span class="d">{{ e.detail }} <small v-if="e.ip">· {{ e.ip }}</small></span>
    </div>
  </div>
</template>
