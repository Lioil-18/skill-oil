import { defineStore } from 'pinia'
import { ref } from 'vue'

function nowStamp() {
  const n = new Date()
  const pad = v => String(v).padStart(2, '0')
  return `VBT_${n.getFullYear()}${pad(n.getMonth()+1)}${pad(n.getDate())}_${pad(n.getHours())}${pad(n.getMinutes())}${pad(n.getSeconds())}`
}

export const useMergeStore = defineStore('merge', () => {
  const files = ref([])
  const sortOrder = ref([])
  const mergeConfig = ref({ crf: 23, preset: 'veryfast', outputName: nowStamp() })
  const jobId = ref(null)
  const mergeProgress = ref(0)
  const mergeStatus = ref('idle')
  const mergeResult = ref(null)
  const stage = ref('')
  const dedupRemoved = ref(new Set())

  const presets = ['ultrafast','superfast','veryfast','faster','fast','medium','slow','slower','veryslow']

  function addFiles(newFiles) {
    for (const f of newFiles) {
      if (!files.value.find(x => x.path === f.path)) {
        files.value.push(f)
        sortOrder.value.push(f.path)
      }
    }
  }

  function removeFile(path) {
    files.value = files.value.filter(f => f.path !== path)
    sortOrder.value = sortOrder.value.filter(p => p !== path)
  }

  function reorder(newOrder) { sortOrder.value = newOrder }
  function moveFile(fromIdx, toIdx) {
    const item = sortOrder.value.splice(fromIdx, 1)[0]
    sortOrder.value.splice(toIdx, 0, item)
  }

  function moveFiles(fromIndices, toIdx) {
    // Move a block of items (indices sorted ascending) to toIdx,
    // preserving their internal order.
    const sorted = [...fromIndices].sort((a, b) => a - b)
    // Don't move if target is within the block
    if (sorted.includes(toIdx)) return
    const items = sorted.map(i => sortOrder.value[i])
    // Remove items (reverse order to preserve index stability)
    for (let i = sorted.length - 1; i >= 0; i--) {
      sortOrder.value.splice(sorted[i], 1)
    }
    // Adjust toIdx: if toIdx falls after any removed item, it shifts left
    let adjusted = toIdx
    for (const fi of sorted) {
      if (fi < toIdx) adjusted--
    }
    adjusted = Math.max(0, adjusted)
    sortOrder.value.splice(adjusted, 0, ...items)
  }

  function reset() {
    jobId.value = null; mergeProgress.value = 0
    mergeStatus.value = 'idle'; mergeResult.value = null; stage.value = ''
  }

  return { files, sortOrder, mergeConfig, jobId, mergeProgress, mergeStatus, mergeResult, stage, dedupRemoved, presets, addFiles, removeFile, reorder, moveFile, moveFiles, reset }
})