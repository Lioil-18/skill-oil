<template>
  <div class="task-progress" v-if="app.processingJob">
    <div class="tp-row">
      <span class="tp-stage">{{ app.processingJob.stage || '处理中...' }}</span>
      <span class="tp-pct">{{ app.processingJob.progress || 0 }}%</span>
      <span v-if="countdown && !isRealProgress" class="tp-eta">预估剩余 {{ countdown }}</span>
      <span v-if="countdown && isRealProgress" class="tp-eta">剩余 {{ countdown }}</span>
      <span v-if="totalEst && !isRealProgress" class="tp-total"> / 预估总时长 {{ totalEst }}</span>
      <span v-if="totalEst && isRealProgress" class="tp-total"> / 预计 {{ totalEst }}</span>
      <div style="flex:1"></div>
      <template v-if="confirmingAbort">
        <span class="tp-confirm-text">确认中止?</span>
        <n-button size="tiny" type="error" @click="doAbort" :loading="app.aborting">确认</n-button>
        <n-button size="tiny" quaternary @click="confirmingAbort = false">取消</n-button>
      </template>
      <n-button v-else size="tiny" type="error" quaternary @click="confirmingAbort = true" :disabled="app.aborting">⏹ 中止</n-button>
    </div>
    <n-progress
      type="line"
      :percentage="app.processingJob.progress || 0"
      :height="4"
      :border-radius="0"
      :color="progressColor"
      indicator-placement="inside"
      processing
    />
  </div>
</template>

<script setup>
import { computed, ref, watch, onUnmounted } from 'vue'
import { NProgress, NButton } from 'naive-ui'
import { useAppStore } from '../stores/app.js'

const app = useAppStore()
const confirmingAbort = ref(false)

// ── ETA Tracking ──
const jobStartedAt = ref(null)
const now = ref(Date.now())
let timer = null

watch(() => app.processingJob, (job) => {
  confirmingAbort.value = false
  if (job) {
    jobStartedAt.value = Date.now()
    now.value = Date.now()
    timer = setInterval(() => { now.value = Date.now() }, 1000)
  } else {
    jobStartedAt.value = null
    if (timer) { clearInterval(timer); timer = null }
  }
}, { immediate: true })

onUnmounted(() => { if (timer) clearInterval(timer) })

const elapsed = computed(() => {
  if (!jobStartedAt.value) return 0
  return (now.value - jobStartedAt.value) / 1000
})

const estimatedTotal = computed(() => {
  const p = app.processingJob?.progress || 0
  if (p <= 0) return null
  return elapsed.value / (p / 100)
})

const remaining = computed(() => {
  if (estimatedTotal.value === null) return null
  return Math.max(0, estimatedTotal.value - elapsed.value)
})

const countdown = computed(() => {
  if (remaining.value === null) return ''
  return toHMS(remaining.value)
})

const totalEst = computed(() => {
  if (estimatedTotal.value === null || estimatedTotal.value < 1) return ''
  return toHMS(estimatedTotal.value)
})

function toHMS(seconds) {
  if (seconds < 0) return '--:--:--'
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  return `${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`
}

const isRealProgress = computed(() => {
  const step = app.processingJob?.step || ''
  return step.startsWith('encoding_')
})

const progressColor = computed(() => {
  const p = app.processingJob?.progress || 0
  if (p >= 90) return '#18a058'
  if (p >= 50) return '#2080f0'
  return '#f0a020'
})

// ── Abort ──
async function doAbort() {
  confirmingAbort.value = false
  const jid = app.processingJob?.jobId
  if (!jid) return
  app.stopPolling()
  await app.abortJob(jid)
}
</script>

<style lang="scss" scoped>
.task-progress { flex-shrink: 0; border-bottom: 1px solid #e8eaed; background: #fff; }
.tp-row { display: flex; align-items: center; gap: 12px; padding: 4px 16px; font-size: 12px; }
.tp-stage { font-weight: 500; color: #333; }
.tp-pct { font-weight: 600; color: #333; min-width: 32px; }
.tp-eta, .tp-total { color: #666; }
.tp-confirm-text { color: #d03050; font-weight: 500; }
</style>