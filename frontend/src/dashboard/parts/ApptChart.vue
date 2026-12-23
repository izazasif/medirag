<script setup>
import { computed, ref } from 'vue'
import { fmtDay, todayKey } from '../util'

// Stacked bars: booked + cancelled appointments per day. days = [{date, booked, cancelled}]
const props = defineProps({ days: { type: Array, required: true } })
const hover = ref(null)
const showTable = ref(false)

const max = computed(() => Math.max(1, ...props.days.map((d) => d.booked + d.cancelled)))
// a round axis top: 1, 2, 4, 5, 10, 20 ...
const top = computed(() => {
  const m = max.value
  const step = [1, 2, 4, 5, 10, 20, 25, 50, 100].find((s) => s >= m) ?? Math.ceil(m / 100) * 100
  return step
})
const today = todayKey()
const pct = (n) => `${(n / top.value) * 100}%`
// Label today, both ends and every 7th day, skipping any that would crowd today's label.
const todayIdx = computed(() => props.days.findIndex((d) => d.date === today))
const showLabel = (d, i) =>
  d.date === today ||
  ((i === 0 || i === props.days.length - 1 || i % 7 === 0) && (todayIdx.value < 0 || Math.abs(i - todayIdx.value) > 2))
</script>

<template>
  <div class="chart-wrap">
    <div class="legend">
      <span><i class="sw booked"></i>Booked</span>
      <span><i class="sw cancelled"></i>Cancelled</span>
      <span class="spacer"></span>
      <button class="sm" @click="showTable = !showTable">{{ showTable ? 'Chart' : 'Table' }}</button>
    </div>

    <div v-if="!showTable" class="plot">
      <div class="yaxis mono">
        <span>{{ top }}</span><span>{{ top / 2 }}</span><span>0</span>
      </div>
      <div class="area">
        <div class="gl" style="top: 0"></div>
        <div class="gl" style="top: 50%"></div>
        <div class="gl base" style="top: 100%"></div>
        <div
          v-for="(d, i) in days"
          :key="d.date"
          :class="['col', { today: d.date === today, future: d.date > today }]"
          @mouseenter="hover = i"
          @mouseleave="hover = null"
        >
          <div class="stack">
            <div v-if="d.cancelled" class="bar cancelled" :style="{ height: pct(d.cancelled) }"></div>
            <div v-if="d.booked" class="bar booked" :style="{ height: pct(d.booked) }"></div>
          </div>
          <span v-if="showLabel(d, i)" class="xl mono">{{ d.date === today ? 'TODAY' : fmtDay(d.date) }}</span>
          <div v-if="hover === i" class="tip" :class="{ left: i > days.length * 0.7 }">
            <strong>{{ fmtDay(d.date) }}</strong>
            <span><i class="sw booked"></i>Booked <b>{{ d.booked }}</b></span>
            <span><i class="sw cancelled"></i>Cancelled <b>{{ d.cancelled }}</b></span>
          </div>
        </div>
      </div>
    </div>

    <div v-else class="table-wrap tbl">
      <table>
        <thead><tr><th>Day</th><th class="num">Booked</th><th class="num">Cancelled</th></tr></thead>
        <tbody>
          <tr v-for="d in days" :key="d.date">
            <td>{{ fmtDay(d.date) }}{{ d.date === today ? ' (today)' : '' }}</td>
            <td class="num">{{ d.booked }}</td>
            <td class="num">{{ d.cancelled }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.legend { display: flex; align-items: center; gap: 16px; font-size: 12.5px; color: var(--d-text); margin-bottom: 12px; }
.legend .spacer { flex: 1; }
.sw { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 6px; vertical-align: -1px; }
.sw.booked { background: var(--s-booked); }
.sw.cancelled { background: var(--s-cancelled); }

.plot { display: grid; grid-template-columns: 28px 1fr; gap: 8px; height: 220px; padding-bottom: 22px; }
.yaxis { display: flex; flex-direction: column; justify-content: space-between; align-items: flex-end; font-size: 11px; color: var(--d-muted); margin: -7px 0; }
.area { position: relative; display: flex; align-items: stretch; gap: 2px; }
.gl { position: absolute; left: 0; right: 0; border-top: 1px dashed rgba(123, 139, 163, 0.18); }
.gl.base { border-top: 1px solid rgba(123, 139, 163, 0.45); }
.col { position: relative; flex: 1; display: flex; flex-direction: column; justify-content: flex-end; cursor: default; }
.col:hover { background: rgba(34, 211, 238, 0.05); }
.col.today { background: rgba(34, 211, 238, 0.07); box-shadow: inset 0 0 0 1px var(--d-line-strong); }
.stack { display: flex; flex-direction: column-reverse; gap: 2px; height: 100%; justify-content: flex-start; padding: 0 18%; }
.bar { width: 100%; min-height: 3px; }
.stack .bar:last-child { border-radius: 4px 4px 0 0; }
.bar.booked { background: var(--s-booked); }
.bar.cancelled { background: var(--s-cancelled); }
.col.future .bar { opacity: 0.85; }
.xl { position: absolute; top: 100%; left: 50%; transform: translateX(-50%); margin-top: 6px; font-size: 10.5px; color: var(--d-muted); white-space: nowrap; }
.col.today .xl { color: var(--d-cyan); font-weight: 700; }
.tip {
  position: absolute; bottom: calc(100% - 30px); left: calc(100% + 6px); z-index: 5; min-width: 140px;
  display: flex; flex-direction: column; gap: 3px; padding: 8px 10px; font-size: 12px; pointer-events: none;
  background: #0b1524; border: 1px solid var(--d-line-strong); border-radius: 4px; box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
}
.tip.left { left: auto; right: calc(100% + 6px); }
.tip b { font-family: var(--mono); margin-left: auto; padding-left: 10px; }
.tip span { display: flex; align-items: center; }
.tbl { max-height: 240px; overflow-y: auto; }
</style>
