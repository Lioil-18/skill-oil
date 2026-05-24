<template>
  <div class="file-source" @drop.prevent="onDrop" @dragover.prevent="dragOver = true" @dragleave="dragOver = false" :class="{ 'has-files': sortOrder.length > 0 }">
    <!-- ============ EMPTY STATE ============ -->
    <div v-if="sortOrder.length === 0" class="empty-state">
      <n-icon size="32" color="#18a058"><cloud-upload-outline /></n-icon>
      <p class="empty-text">拖拽 MP4/MOV/AVI/MKV 视频文件到此处</p>
      <p class="empty-sub">或使用下方按钮选择文件/文件夹</p>
      <div class="empty-btns">
        <n-button size="small" secondary @click.stop="onSelectFiles">📁 选择视频文件</n-button>
        <n-button size="small" secondary @click.stop="onSelectFolder" :loading="folderLoading">📂 选文件夹</n-button>
      </div>
    </div>

    <!-- ============ FILLED STATE ============ -->
    <div v-else class="filled-state">
      <!-- Left: Sortable File List -->
      <div class="sort-area">
        <div v-for="(path, idx) in sortOrder" :key="path"
          class="sort-row"
          :class="{ dragging: dragIdx === idx, 'drag-over-target': dragOverIdx === idx, 'selected': selectedPaths.has(path), 'dedup-removed': isDedupRemoved(path) }"
          draggable="true"
          @click="onRowClick($event, idx, path)"
          @dblclick="onDoubleClick(path)"
          @dragstart="onSortDragStart($event, idx)"
          @dragover.prevent="onSortDragOver($event, idx)"
          @drop.stop="onSortDrop($event, idx)">
          <span class="sort-idx">{{ idx + 1 }}</span>
          <span class="sort-name" @mouseenter="showTooltip($event, path)" @mouseleave="hideTooltip">{{ fileName(path) }}</span>
          <span class="sort-meta">{{ fileMetaLine(path) }}</span>
          <n-icon class="drag-handle" size="16"><menu-outline /></n-icon>
          <span class="thumb-icon" @mouseenter="showThumb($event, path)" @mouseleave="hideThumb">
            <n-icon size="14"><image-outline /></n-icon>
          </span>
          <n-button text size="tiny" type="error" @click.stop="onRemove(path)">
            <template #icon><n-icon><close-outline /></n-icon></template>
          </n-button>
        </div>
        <div class="sort-footer">
          <span class="footer-hint">拖拽排序 · 拖入新文件到此处添加</span>
        </div>
      </div>

      <!-- Right: Action Sidebar -->
      <div class="action-sidebar">
        <n-icon size="22" color="#18a058"><cloud-upload-outline /></n-icon>
        <span class="sidebar-label">视频文件</span>
        <n-button size="tiny" secondary block @click.stop="onSelectFiles">📁 选择文件</n-button>
        <n-button size="tiny" secondary block @click.stop="onSelectFolder" :loading="folderLoading">📂 选文件夹</n-button>
        <n-divider style="margin:4px 0" />
        <n-button size="tiny" secondary block @click="onLoadMeta" :loading="metaLoading" :disabled="metaLoading">📋 元信息</n-button>

        <n-popover trigger="click" :show="audioPopShow" @update:show="audioPopShow = $event" placement="left" :show-arrow="false" :width="240">
          <template #trigger>
            <n-button size="tiny" secondary block :loading="audioExtracting" :disabled="audioExtracting || sortOrder.length === 0">🎵 提取音频</n-button>
          </template>
          <div class="popover-form">
            <div class="popover-title">🎵 提取音频</div>
            <div class="popover-section">
              <span class="popover-label">格式</span>
              <n-radio-group v-model:value="audioFormat" size="small">
                <n-radio value="m4a">M4A</n-radio>
                <n-radio value="mp3">MP3</n-radio>
              </n-radio-group>
            </div>
            <div class="popover-section">
              <span class="popover-label">采样率</span>
              <n-select v-model:value="audioSampleRate" :options="[{label:'48000 Hz',value:48000},{label:'44100 Hz',value:44100},{label:'22050 Hz',value:22050},{label:'16000 Hz',value:16000}]" size="tiny" />
            </div>
            <div class="popover-section">
              <span class="popover-label">声道</span>
              <n-select v-model:value="audioChannels" :options="[{label:'2 立体声',value:2},{label:'1 单声道',value:1},{label:'6 环绕',value:6}]" size="tiny" />
            </div>
            <div class="popover-section">
              <span class="popover-label">码率</span>
              <n-select v-model:value="audioBitrate" :options="[{label:'192k',value:'192k'},{label:'128k',value:'128k'},{label:'256k',value:'256k'}]" size="tiny" />
            </div>
            <div class="popover-foot">
              <n-button size="tiny" text @click="audioPopShow = false">取消</n-button>
              <n-button size="tiny" type="primary" @click="onExtractAudio()">✅ 确定</n-button>
            </div>
          </div>
        </n-popover>

        <n-popover trigger="click" :show="textPopShow" @update:show="textPopShow = $event" placement="left" :show-arrow="false" :width="240">
          <template #trigger>
            <n-button size="tiny" secondary block :loading="textTranscribing" :disabled="textTranscribing || sortOrder.length === 0">📝 提取文案</n-button>
          </template>
          <div class="popover-form">
            <div class="popover-title">📝 提取文案</div>
            <div class="popover-section checkbox-row">
              <n-checkbox v-model:checked="textWithTimestamps">包含时间戳</n-checkbox>
            </div>
            <div class="popover-section checkbox-row">
              <n-checkbox v-model:checked="textRoleDetection">识别角色</n-checkbox>
            </div>
            <div class="popover-foot">
              <n-button size="tiny" text @click="textPopShow = false">取消</n-button>
              <n-button size="tiny" type="primary" @click="onTranscribeText()">✅ 确定</n-button>
            </div>
          </div>
        </n-popover>

        <n-divider style="margin:4px 0" />

        <n-popselect v-model:value="autoSortMode" :options="autoSortModes" @update:value="onAutoSort" trigger="click" :disabled="sortOrder.length < 2" size="small">
          <n-button size="tiny" secondary block :disabled="sortOrder.length < 2">🔄 自动排序</n-button>
        </n-popselect>

        <n-button size="tiny" secondary block @click="onAiSort" :loading="aiSorting" :disabled="aiSorting || sortOrder.length < 2">🤖 AI排序</n-button>
      </div>
    </div>

    <!-- ============ Hover Tooltip (2s delayed close, interactive) ============ -->
    <div v-if="tooltip.visible" class="file-tooltip"
      :style="{ top: tooltip.y + 'px', left: tooltip.x + 'px' }"
      @mouseenter="keepTooltip" @mouseleave="hideTooltip">
      <div class="tooltip-row"><strong>{{ tooltip.name }}</strong></div>
      <div class="tooltip-row path clickable" @click="openTooltipFolder(tooltip.path)" title="点击打开所在文件夹">
        {{ tooltip.path }}
      </div>
      <div v-if="tooltip.audioPath" class="tooltip-row artifact-row">🎵 {{ tooltip.audioName }} <n-button size="tiny" text type="primary" @click="openTooltipFile(tooltip.audioPath)">打开</n-button></div>
      <div v-if="tooltip.textPath" class="tooltip-row artifact-row">📝 {{ tooltip.textName }} <n-button size="tiny" text type="primary" @click="openTooltipFile(tooltip.textPath)">打开</n-button></div>
      <n-button size="tiny" text type="primary" @click="copyTooltip">
        <template #icon><n-icon size="14"><copy-outline /></n-icon></template>
        复制路径
      </n-button>
    </div>

    <!-- ============ Thumbnail Preview Floating ============ -->
    <div v-if="thumbPreview.visible" class="thumb-popover"
      :style="{ top: thumbPreview.y + 'px', left: thumbPreview.x + 'px' }"
      @mouseenter="keepThumb" @mouseleave="hideThumb">
      <img v-if="thumbData[thumbPreview.path]" :src="thumbData[thumbPreview.path]"
        style="width:240px; display:block; border-radius:4px" alt="thumbnail" />
      <div v-else style="padding:16px 24px; text-align:center">
        <n-spin size="small" /><span style="margin-left:8px; font-size:12px; color:#999">提取中...</span>
      </div>
    </div>

    <!-- ============ Metadata Popover Table ============ -->
    <n-modal v-model:show="metaModal" preset="card" title="📋 视频元信息" style="max-width:700px" :mask-closable="true">
      <n-data-table v-if="metaRows.length" :columns="metaColumns" :data="metaRows" size="small" :bordered="false" max-height="400" />
      <n-empty v-else description="暂无元信息数据" />
    </n-modal>
  </div>
</template>

<script setup>
import { ref, computed, onUnmounted } from 'vue'
import { NIcon, NButton, NDivider, NModal, NDataTable, NEmpty, NPopselect, NPopover, NCheckbox, NRadioGroup, NRadio, NSelect, NSpin, useMessage } from 'naive-ui'
import { CloudUploadOutline, CloseOutline, MenuOutline, CopyOutline, ImageOutline } from '@vicons/ionicons5'
import { useMergeStore } from '../stores/merge.js'
import { useAppStore } from '../stores/app.js'
import { debounceMessage, flushAll } from '../utils/debounceMessage.js'

const merge = useMergeStore()
const app = useAppStore()
const message = useMessage()

// ── State ──
const dragOver = ref(false)
const folderLoading = ref(false)
const metaLoading = ref(false)
const metaModal = ref(false)
const metaData = ref({})
const aiSorting = ref(false)
const autoSortMode = ref(null)

// Popover visibility
const audioPopShow = ref(false)
const textPopShow = ref(false)

// Audio extraction
const audioExtracting = ref(false)
const audioFormat = ref('m4a')
const audioSampleRate = ref(48000)
const audioChannels = ref(2)
const audioBitrate = ref('192k')
const audioResults = ref({})

// Text transcription
const textTranscribing = ref(false)
const textWithTimestamps = ref(true)
const textRoleDetection = ref(false)
const textResults = ref({})

const autoSortModes = [
  { label: '📋 常规通用排序（推荐）', value: 'general' },
  { label: '📅 文件名含日期/序号', value: 'filename-date' },
  { label: '⏱️ 强制时间排序', value: 'time-first' },
  { label: '📁 按文件夹归类优先', value: 'folder-first' },
  { label: '🔤 时间缺失，纯文件名排序', value: 'name-only' },
]

// Drag sort
const dragIdx = ref(-1)
const dragOverIdx = ref(-1)

// Multi-select
const selectedPaths = ref(new Set())
const lastClickedIdx = ref(-1)
const multiDragIndices = ref([])

// Tooltip (2s delayed close)
let tooltipTimer = null
const tooltip = ref({ visible: false, x: 0, y: 0, name: '', path: '' })

// Thumbnail preview
const thumbPreview = ref({ visible: false, x: 0, y: 0, path: '' })
const thumbData = ref({})
let thumbTimer = null

// ── Computed ──
const sortOrder = computed(() => merge.sortOrder)

const metaColumns = [
  { title:'文件', key:'name', width:160, ellipsis:{tooltip:true} },
  { title:'分辨率', key:'resolution', width:90 },
  { title:'编码', key:'codec', width:70 },
  { title:'帧率', key:'fps', width:55 },
  { title:'时长', key:'duration', width:65 },
  { title:'初创时间', key:'created', width:140 },
  { title:'音频', key:'audio', width:60 },
]

const metaRows = computed(() => {
  return Object.entries(metaData.value).map(([path, m]) => ({
    name: m.name || path.split(/[\\/]/).pop(),
    resolution: m.width && m.height ? `${m.width}x${m.height}` : '',
    codec: m.codec_name || '',
    fps: m.fps ? `${m.fps}fps` : '',
    duration: m.duration ? toMSS(m.duration) : '',
    created: m.created_time ? fmtISO(m.created_time) : '',
    audio: m.has_audio ? (m.audio_codec || '有') : '无',
  }))
})

// P2-13: O(1) file lookup map instead of O(n) find in fileMetaLine
const filesByPath = computed(() => {
  const map = Object.create(null)
  for (const f of merge.files) map[f.path] = f
  return map
})

// ── Progress simulation (synchronous API calls) ──
function _startProgress(label, estimatedSec = 5) {
  app.processingJob = { stage: label, progress: 0 }
  let cancelled = false
  const start = Date.now()
  const timer = setInterval(() => {
    if (cancelled) return
    const pct = Math.min(85, Math.round(((Date.now() - start) / (estimatedSec * 1000)) * 85))
    if (app.processingJob) app.processingJob.progress = pct
  }, 300)
  return {
    update: (newLabel, pct) => {
      if (cancelled) return
      if (app.processingJob) { app.processingJob.stage = newLabel; app.processingJob.progress = Math.min(99, pct) }
    },
    done: () => {
      cancelled = true; clearInterval(timer)
      if (app.processingJob) app.processingJob.progress = 100
      setTimeout(() => { if (app.processingJob?.progress === 100) app.processingJob = null }, 600)
    },
  }
}

// ── Helpers ──
const VIDEO_EXTS = new Set(['mp4','mov','avi','mkv','webm','flv','wmv','m4v','ts'])

function isVideo(p) { return VIDEO_EXTS.has(p.split('.').pop()?.toLowerCase()) }
function formatFileObj(fp, fs) { const n=fp.split(/[\\/]/).pop(); return {name:n, path:fp, size:fs||0, duration:'', resolution:''} }
function fileName(p) { return p.split('\\').pop() || p.split('/').pop() || p }
function isDedupRemoved(p) {
  if (!merge.dedupRemoved) return false
  if (merge.dedupRemoved instanceof Set) return merge.dedupRemoved.has(p)
  return Array.isArray(merge.dedupRemoved) && merge.dedupRemoved.includes(p)
}
function fileMetaLine(p) {
  const f = filesByPath.value[p]
  if (!f) return ''
  const m = metaData.value[p]
  const parts = []
  if (m?.created_time) parts.push(fmtDateTime(m.created_time))
  if (m?.width && m?.height) parts.push(`${m.width}x${m.height}`)
  if (f.size) parts.push(fmtSize(f.size))
  // MD5 snippet
  if (m?.md5) parts.push('#' + m.md5.slice(0, 8))
  // Audio/text status
  const ar = audioResults.value[p]
  const tr = textResults.value[p]
  if (ar?.success) parts.push('🎵')
  else if (ar && !ar.success) parts.push('🎵⚠️')
  if (tr?.success) parts.push('📝')
  else if (tr && !tr.success) parts.push('📝⚠️')
  return parts.join(' · ')
}
function fmtDateTime(iso) {
  if (!iso) return ''
  try {
    const d = new Date(iso)
    const pad = n => String(n).padStart(2, '0')
    return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
  } catch { return iso }
}
function fmtSize(b) { if(!b) return ''; const u=['B','KB','MB','GB']; let i=0,s=b; while(s>=1024&&i<3){s/=1024;i++}; return `${s.toFixed(i===0?0:1)} ${u[i]}` }
function toMSS(s) { const m=Math.floor(s/60), sec=Math.floor(s%60); return `${m}:${String(sec).padStart(2,'0')}` }
function fmtISO(iso) {
  if (!iso) return ''
  try {
    const d = new Date(iso)
    const pad = n => String(n).padStart(2, '0')
    return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  } catch { return iso }
}

// ── Auto Sort ──
function _dirOf(p) { const parts = p.replace(/\\/g, '/').split('/'); parts.pop(); return parts.join('/') || '.' }
function _nameOf(p) { return p.split(/[\\/]/).pop() || '' }
function _getCreated(p) {
  const m = metaData.value[p]
  if (!m?.created_time) return null
  return new Date(m.created_time).getTime()
}

/** Extract date-like tokens from filename (e.g. 20260517, 2026-05-17, _0517_) */
function _extractFileDate(name) {
  // Pattern: YYYYMMDD or YYYY-MM-DD or YYYY_MM_DD
  const m = name.match(/(\d{4})[\-\_\.](\d{1,2})[\-\_\.](\d{1,2})/)
  if (m) return new Date(+m[1], +m[2]-1, +m[3]).getTime() || null
  // Pattern: YYYYMMDD (8 consecutive digits)
  const m2 = name.match(/(?<![\d])(\d{4})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?![\d])/)
  if (m2) return new Date(+m2[1], +m2[2]-1, +m2[3]).getTime() || null
  return null
}

/** Extract sequence number from filename (e.g. _01_, _001, ep12, 第3集) */
function _extractSeqNum(name) {
  const patterns = [
    /[_\-\s.]?(\d{2,4})[_\-\s.]?(?=\D|$)/,   // _01_, _001_
    /[Ee][Pp]?(\d{1,4})(?![\d])/,                   // ep12, EP3
    /[第\u7B2C](\d{1,4})[\u96C6\u8BDD\u7AE0]/,       // 第3集
  ]
  for (const pat of patterns) {
    const m = name.match(pat)
    if (m) return parseInt(m[1], 10)
  }
  return null
}

async function onAutoSort(mode) {
  if (!mode || sortOrder.value.length < 2) return
  const progress = _startProgress('自动排序', 2)
  app.addLog(`自动排序 (${mode})...`)

  // If no metadata, fetch it first
  if (Object.keys(metaData.value).length === 0) {
    app.addLog('未检测到元信息，自动获取中...')
    await _fetchMetaSilent()
  }

  const paths = [...sortOrder.value]
  let sorted

  switch (mode) {
    case 'general':
      sorted = _sortGeneral(paths)
      break
    case 'filename-date':
      sorted = _sortFilenameDate(paths)
      break
    case 'time-first':
      sorted = _sortTimeFirst(paths)
      break
    case 'folder-first':
      sorted = _sortFolderFirst(paths)
      break
    case 'name-only':
      sorted = _sortNameOnly(paths)
      break
    default:
      return
  }

  merge.reorder(sorted)
  progress.done()
  app.addLog(`自动排序完成，模式: ${mode}`)
  message.success('自动排序完成')
}

async function _fetchMetaSilent() {
  try {
    const r = await window.vbt?.api.videoMeta({ paths: JSON.parse(JSON.stringify(sortOrder.value)) })
    if (r?.ok && r?.meta?.files) {
      const map = {}
      for (const m of r.meta.files) {
        if (m.path) map[m.path] = { ...m, name: fileName(m.path) }
      }
      metaData.value = map
      app.addLog(`元信息已加载: ${r.meta.files.length} 个文件`)
    }
  } catch (e) {
    app.addLog(`元信息获取失败: ${e.message}`, 'error')
  }
}

// Mode 1: 常规通用排序 — 按文件夹分组 → 文件夹内按创建时间 → 缺失则文件名字典序
function _sortGeneral(paths) {
  return paths.slice().sort((a, b) => {
    const da = _dirOf(a), db = _dirOf(b)
    if (da !== db) return da.localeCompare(db)
    const ta = _getCreated(a), tb = _getCreated(b)
    if (ta != null && tb != null && ta !== tb) return ta - tb
    if (ta != null) return -1
    if (tb != null) return 1
    return _nameOf(a).localeCompare(_nameOf(b), 'zh-CN')
  })
}

// Mode 2: 文件名含日期/序号 — 文件名日期优先 → 序号 → 创建时间兜底 → 文件夹分组
function _sortFilenameDate(paths) {
  return paths.slice().sort((a, b) => {
    const na = _nameOf(a), nb = _nameOf(b)
    const da = _extractFileDate(na), db = _extractFileDate(nb)
    if (da != null && db != null && da !== db) return da - db
    const sa = _extractSeqNum(na), sb = _extractSeqNum(nb)
    if (sa != null && sb != null && sa !== sb) return sa - sb
    if (da != null && db == null) return -1
    if (da == null && db != null) return 1
    const ta = _getCreated(a), tb = _getCreated(b)
    if (ta != null && tb != null && ta !== tb) return ta - tb
    const fa = _dirOf(a), fb = _dirOf(b)
    return fa.localeCompare(fb) || _nameOf(a).localeCompare(_nameOf(b), 'zh-CN')
  })
}

// Mode 3: 文件名混乱 — 强制创建时间 → 同时间按文件夹 → 同文件夹按文件名
function _sortTimeFirst(paths) {
  return paths.slice().sort((a, b) => {
    const ta = _getCreated(a), tb = _getCreated(b)
    if (ta != null && tb != null && ta !== tb) return ta - tb
    if (ta != null) return -1
    if (tb != null) return 1
    const da = _dirOf(a), db = _dirOf(b)
    if (da !== db) return da.localeCompare(db)
    return _nameOf(a).localeCompare(_nameOf(b), 'zh-CN')
  })
}

// Mode 4: 按文件夹归类 — 文件夹字典序 → 文件夹内创建时间 → 文件名
function _sortFolderFirst(paths) {
  return paths.slice().sort((a, b) => {
    const da = _dirOf(a), db = _dirOf(b)
    if (da !== db) return da.localeCompare(db)
    const ta = _getCreated(a), tb = _getCreated(b)
    if (ta != null && tb != null && ta !== tb) return ta - tb
    if (ta != null) return -1
    if (tb != null) return 1
    return _nameOf(a).localeCompare(_nameOf(b), 'zh-CN')
  })
}

// Mode 5: 时间缺失/损坏 — 文件夹分组 → 文件名字典序
function _sortNameOnly(paths) {
  return paths.slice().sort((a, b) => {
    const da = _dirOf(a), db = _dirOf(b)
    if (da !== db) return da.localeCompare(db)
    return _nameOf(a).localeCompare(_nameOf(b), 'zh-CN')
  })
}

// ── Tooltip ──
function showTooltip(e, path) {
  clearTimeout(tooltipTimer)  // P2-14: prevent old hide timer from hiding new tooltip
  const f = filesByPath.value[path]
  const ar = audioResults.value[path]
  const tr = textResults.value[path]
  tooltip.value = {
    visible: true, x: e.clientX + 12, y: e.clientY + 8,
    name: f?.name || fileName(path), path,
    audioPath: ar?.audio_path || '', audioName: ar?.audio_path ? fileName(ar.audio_path) : '',
    textPath: tr?.text_path || '', textName: tr?.text_path ? fileName(tr.text_path) : '',
  }
}
function openTooltipFile(p) { if (p) window.vbt?.shell.openPath(p) }
function hideTooltip() {
  clearTimeout(tooltipTimer)
  tooltipTimer = setTimeout(() => { tooltip.value.visible = false }, 2000)
}
function keepTooltip() { clearTimeout(tooltipTimer) }
function openTooltipFolder(p) {
  if (!p) return
  const d = p.replace(/\\/g, '\\').split('\\')
  d.pop()
  window.vbt?.shell.showItemInFolder(d.join('\\'))
}
async function copyTooltip() {
  const t = tooltip.value
  try { await navigator.clipboard.writeText(`文件名: ${t.name}\n路径: ${t.path}`); message.success('已复制') }
  catch { message.error('复制失败') }
  hideTooltip()
}

// ── File Operations ──
async function onSelectFiles() {
  const vbt = window.vbt
  if (!vbt?.dialog) { message.warning('仅 Electron 环境支持'); return }
  const res = await vbt.dialog.selectVideoFiles()
  if (res.canceled || !res.files?.length) return
  addFiles(res.files.map(p => formatFileObj(p)))
}

async function onSelectFolder() {
  const vbt = window.vbt
  if (!vbt?.dialog) { message.warning('仅 Electron 环境支持'); return }
  folderLoading.value = true
  try {
    const res = await vbt.dialog.selectFolder()
    if (res.canceled || !res.path) return
    const listing = await vbt.api.listFiles({ directory: res.path })
    if (!listing?.ok || !listing?.files) { message.warning('无法列出文件夹内容'); return }
    const vids = listing.files.filter(f => isVideo(f.name||f.path||'')).map(f => ({name:f.name,path:f.path,size:f.size||0,duration:'',resolution:''}))
    if (vids.length===0) { message.info('该文件夹中没有视频文件'); return }
    addFiles(vids)
  } catch(e) { message.error(`文件夹加载失败: ${e.message}`) }
  finally { folderLoading.value = false }
}

function onDrop(e) {
  dragOver.value = false
  const dt = e.dataTransfer
  // Distinguish: external files have files; internal sort sets text/plain
  if (dt.files.length > 0) {
    const objs = Array.from(dt.files).filter(f => isVideo(f.path||f.name)).map(f => formatFileObj(f.path||`D:\\${f.name}`, f.size))
    if (objs.length) addFiles(objs)
    return
  }
  // Internal sort drop is handled by onSortDrop
}

// ── Debounced hash compute to prevent request storms ──
let _hashPending = null
let _hashAccum = []

function addFiles(newFiles) {
  const before = merge.files.length
  const paths = newFiles.map(f => f.path)
  merge.addFiles(newFiles)
  const added = merge.files.length - before
  if (added > 0) { app.addLog(`已添加 ${added} 个视频文件`); debounceMessage('addVideo', '添加视频文件', added, `已添加 ${added} 个视频文件`) }
  // Auto-compute hashes + bind metadata with 300ms debounce to prevent request storms
  if (added > 0 && paths.length > 0) {
    _hashAccum = _hashAccum.concat(paths)
    if (_hashPending) clearTimeout(_hashPending)
    _hashPending = setTimeout(() => {
      const uniquePaths = [...new Set(_hashAccum)]
      _hashAccum = []
      window.vbt?.api.computeHashes({ files: uniquePaths }).then(r => {
        if (r?.ok) {
          const ok = Object.values(r.hashes || {}).filter(v => v.md5).length
          if (ok > 0) app.addLog(`已计算 ${ok} 个文件的哈希校验值 (MD5/SHA256)`)
        }
        // Then auto-bind metadata under MD5 key
        return window.vbt?.api.metaBind({ files: uniquePaths })
      }).then(r => {
        if (r?.ok && r.total > 0) {
          const bound = Object.values(r.bound || {}).filter(v => v).length
          if (bound > 0) app.addLog(`已绑定 ${bound} 个文件的元信息`)
        }
      }).catch(() => {})
    }, 300)
  }
}

function onRemove(path) {
  const idx = sortOrder.value.indexOf(path)
  merge.removeFile(path)
  app.addLog(`已移除 #${idx + 1}: ${fileName(path)}`)
  debounceMessage('deleteVideo', '删除视频文件', 1, `已删除: ${fileName(path)}`)
}

// ── Sort Drag ──
function onSortDragStart(e, idx) {
  dragIdx.value = idx
  // P2-12: multi-select drag — include all selected items
  const path = sortOrder.value[idx]
  if (selectedPaths.value.has(path)) {
    const indices = []
    sortOrder.value.forEach((p, i) => { if (selectedPaths.value.has(p)) indices.push(i) })
    multiDragIndices.value = indices
  } else {
    multiDragIndices.value = []
    selectedPaths.value = new Set()  // deselect others on single drag
  }
  e.dataTransfer.effectAllowed = 'move'
  e.dataTransfer.setData('text/plain', String(idx))
}
function onSortDragOver(e, idx) { dragOverIdx.value = idx }
function onSortDrop(e, toIdx) {
  dragOverIdx.value = -1
  const fromIdx = dragIdx.value
  dragIdx.value = -1
  if (fromIdx === toIdx || fromIdx < 0) return
  const multi = multiDragIndices.value
  multiDragIndices.value = []
  if (multi.length > 1) {
    merge.moveFiles(multi, toIdx)
    selectedPaths.value = new Set()
    return
  }
  merge.moveFile(fromIdx, toIdx)
}

// ── Metadata ──
async function onLoadMeta() {
  if (sortOrder.value.length === 0) return
  metaLoading.value = true
  const total = sortOrder.value.length
  const progress = _startProgress('获取元信息', Math.max(3, total * 0.5))
  try {
    const r = await window.vbt?.api.videoMeta({ paths: JSON.parse(JSON.stringify(sortOrder.value)) })
    if (!r?.ok || !r?.meta?.files) { message.error('元信息获取失败'); return }
    const map = {}
    for (const m of r.meta.files) {
      if (m.path) map[m.path] = { ...m, name: fileName(m.path) }
    }
    metaData.value = map
    const loaded = r.meta.files.length
    metaModal.value = true
    if (loaded === total) { message.success('已提交视频文件已完成元信息获取') }
    else if (loaded > 0) { message.warning('仅部分视频文件获取元信息') }
    else { message.error('元信息获取失败') }
    app.addLog(`元信息已读取: ${loaded} / ${total} 个文件`)
  } catch(e) { message.error('元信息获取失败'); app.addLog(`元信息异常: ${e.message}`, 'error') }
  finally { progress.done(); metaLoading.value = false }
}

// ── AI Sort ──
async function onAiSort() {
  if (sortOrder.value.length < 2) return
  const cfg = app.llmConfig
  if (!cfg?.apiKey) { message.warning('请先在设置中配置 LLM API Key'); return }
  aiSorting.value = true
  const progress = _startProgress('AI 排序: 提取音频+转写', Math.max(15, sortOrder.value.length * 5))
  app.addLog('AI 排序: 开始提取音频 + 语音转文字...')
  try {
    const filePaths = JSON.parse(JSON.stringify(sortOrder.value))
    const plainCfg = JSON.parse(JSON.stringify(cfg))
    const res = await window.vbt?.api.llmSort(filePaths, plainCfg)
    if (res?.error?.code === 'TIMEOUT') { message.error('AI 排序超时（处理大量视频需较长时间，请稍后重试）'); app.addLog('AI 排序超时：处理时间较长，请重试', 'error'); return }
    if (res?.error?.code === 'NETWORK') { message.error('AI 排序失败：后端连接中断'); app.addLog('AI 排序失败：后端连接中断', 'error'); return }
    if (!res?.ok || !res?.sorted) { message.error(`AI 排序失败: ${res?.stderr || '未知错误'}`); app.addLog(`AI 排序失败: ${res?.stderr || ''}`, 'error'); return }

    const sortedPaths = res.sorted.map(name => {
      const found = merge.files.find(f => f.path.split(/[\\/]/).pop() === name)
      return found?.path || name
    })
    merge.reorder(sortedPaths)

    // Report phases
    const phases = res.phases?.join(' → ') || ''
    const modeInfo = res.mode === 'content' ? '内容分析排序' : '回退到文件名排序'
    app.addLog(`AI 排序完成 [${modeInfo}] ${phases} | ${sortedPaths.length} 个文件`)
    if (res.fallback_reason) app.addLog(`AI 排序回退原因: ${res.fallback_reason}`, 'warning')
    if (res.audio_errors?.length) app.addLog(`音频提取失败: ${res.audio_errors.join(', ')}`, 'warning')
    if (res.text_errors?.length) app.addLog(`转写失败: ${res.text_errors.join(', ')}`, 'warning')
    message.success(`AI 排序完成 [${modeInfo}]`)
  } catch(e) { message.error(`AI 排序异常: ${e.message}`); app.addLog(`AI 排序异常: ${e.message}`, 'error') }
  finally { progress.done(); aiSorting.value = false }
}

// ── Extract Audio ──
async function onExtractAudio() {
  if (sortOrder.value.length === 0) { message.warning('请先添加视频文件'); return }
  audioExtracting.value = true; audioPopShow.value = false  // close popover immediately on confirm
  const progress = _startProgress('提取音频', Math.max(5, sortOrder.value.length * 3))
  const payload = {
    files: JSON.parse(JSON.stringify(sortOrder.value)),
    format: audioFormat.value,
    sample_rate: audioSampleRate.value,
    channels: audioChannels.value,
    bitrate: audioBitrate.value,
  }
  app.addLog(`🎵 音频提取中... 格式: ${audioFormat.value.toUpperCase()}`)
  try {
    const r = await window.vbt?.api.extractAudio(payload)
    if (!r) { message.error('API 无响应'); return }
    if (!Array.isArray(r.results)) { app.addLog('服务器响应异常：缺少 results 字段', 'error'); message.error('音频提取失败：服务器响应格式错误'); return }
    const map = { ...audioResults.value }
    let okCount = 0; let failCount = 0
    const failNames = []
    for (const item of r.results) {
      map[item.video_path] = { audio_path: item.audio_path, success: item.success, error: item.error || '' }
      if (item.success) {
        okCount++
        app.addLog(`  ✅ ${fileName(item.video_path)} → ${fileName(item.audio_path)}`)
      } else {
        failCount++
        const name = fileName(item.video_path)
        failNames.push(name)
        app.addLog(`  ❌ ${name}: ${item.error || '提取失败'}`, 'error')
        message.warning(`${name} 无有效音频，提取失败，已跳过该文件`)
      }
    }
    audioResults.value = map
    app.addLog(`🎵 音频提取任务已完成: ${okCount} 成功, ${failCount} 失败`)
    debounceMessage('extractAudio', '提取音频', okCount, `音频提取任务已完成: ${okCount} 成功, ${failCount} 失败`)
    // Save record
    await window.vbt?.api.saveRecord({
      task_type: 'audio-extract',
      description: `音频提取: ${okCount} 成功, ${failCount} 失败`,
      input_count: sortOrder.value.length,
      outputs: r.results.filter(x => x.success).map(x => ({ name: fileName(x.audio_path), path: x.audio_path, type: 'audio' })),
      status: okCount > 0 ? 'completed' : 'failed',
    })
  } catch (e) {
    app.addLog(`音频提取异常: ${e.message}`, 'error')
    message.error(`音频提取失败: ${e.message}`)
  } finally { progress.done(); audioExtracting.value = false }
}

// ── Transcribe Text ──
async function onTranscribeText() {
  if (sortOrder.value.length === 0) { message.warning('请先添加视频文件'); return }
  textTranscribing.value = true; textPopShow.value = false  // close popover immediately on confirm
  const progress = _startProgress('提取文案', Math.max(8, sortOrder.value.length * 4))
  const payload = {
    files: JSON.parse(JSON.stringify(sortOrder.value)),
    with_timestamps: textWithTimestamps.value,
    role_detection: textRoleDetection.value,
  }
  const modeText = [textWithTimestamps.value ? '含时间戳' : '无时间戳', textRoleDetection.value ? '角色识别' : ''].filter(Boolean).join(', ')
  app.addLog(`📝 语音转文字中... ${modeText}`)
  try {
    const r = await window.vbt?.api.transcribeText(payload)
    if (!r) { message.error('API 无响应'); return }
    if (r?.error?.code === 'NETWORK') { app.addLog(`后端连接失败: ${r.error.msg || '请确认后端已启动'}`, 'error'); message.error('语音转文字失败：后端连接中断，请重启后端'); return }
    if (r?.error?.code === 'TIMEOUT') { app.addLog(`请求超时: ${r.error.msg || ''}`, 'error'); message.error('语音转文字超时，处理大文件可能需较长时间'); return }
    if (!Array.isArray(r.results)) { app.addLog('服务器响应异常：缺少 results 字段', 'error'); message.error('语音转文字失败：服务器响应格式错误'); return }
    const map = { ...textResults.value }
    let okCount = 0; let failCount = 0
    const failNames = []
    for (const item of r.results) {
      map[item.video_path] = { text_path: item.text_path, audio_path: item.audio_path, success: item.success, error: item.error || '' }
      if (item.success) {
        okCount++
        app.addLog(`  ✅ ${fileName(item.video_path)} → ${fileName(item.text_path)}`)
      } else {
        failCount++
        const name = fileName(item.video_path)
        failNames.push(name)
        app.addLog(`  ❌ ${name}: ${item.error || '转译失败'}`, 'error')
        message.warning(`${name} 无有效声音/声音模糊，转译失败，已跳过该文件`)
      }
    }
    textResults.value = map
    app.addLog(`📝 语音转文字任务已完成: ${okCount} 成功, ${failCount} 失败`)
    debounceMessage('extractText', '提取文案', okCount, `语音转文字任务已完成: ${okCount} 成功, ${failCount} 失败`)
    // Role detection notification
    if (r.role_failed) {
      const warnMsg = r.role_warning || '角色识别功能不可用（需配置 pyannote），已执行无角色标注的文本提取'
      message.warning(warnMsg)
      app.addLog(warnMsg, 'warning')
    }
    // Save record
    await window.vbt?.api.saveRecord({
      task_type: 'text-transcribe',
      description: `语音转文字: ${okCount} 成功, ${failCount} 失败 (${modeText})`,
      input_count: sortOrder.value.length,
      outputs: r.results.filter(x => x.success).map(x => ({ name: fileName(x.text_path), path: x.text_path, type: 'text' })),
      status: okCount > 0 ? 'completed' : 'failed',
    })
  } catch (e) {
    app.addLog(`语音转文字异常: ${e.message}`, 'error')
    message.error(`语音转文字失败: ${e.message}`)
  } finally { progress.done(); textTranscribing.value = false }
}

// ── Multi-select & Double-click ──
function onRowClick(e, idx, path) {
  if (e.ctrlKey || e.metaKey) {
    const s = new Set(selectedPaths.value)
    if (s.has(path)) s.delete(path); else s.add(path)
    selectedPaths.value = s
  } else {
    selectedPaths.value = new Set()
  }
}

function onDoubleClick(path) {
  if (isVideo(path)) window.vbt?.shell.openPath(path)
}

// ── Thumbnail ──
function showThumb(e, path) {
  if (!isVideo(path)) return
  clearTimeout(thumbTimer)
  thumbTimer = setTimeout(async () => {
    try {
      const r = await window.vbt?.api.thumbnailPreview({ file: path, size: 'small' })
      if (r?.ok) {
        thumbData.value[path] = r.base64
        thumbPreview.value = { visible: true, x: e.clientX + 12, y: e.clientY + 8, path }
      }
    } catch {}
  }, 500)
}

function hideThumb() {
  clearTimeout(thumbTimer)
  thumbPreview.value.visible = false
}

function keepThumb() { clearTimeout(thumbTimer) }

// P2-15: cleanup thumb blobs on unmount
onUnmounted(() => {
  flushAll()
  thumbData.value = {}
  metaData.value = {}
  audioResults.value = {}
  textResults.value = {}
})

</script>

<style lang="scss" scoped>
.file-source {
  position: relative; min-height: 120px;
  &.has-files { min-height: auto; }
}

/* ── Empty State ── */
.empty-state {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  padding: 28px; border: 2px dashed #d0d5dd; border-radius: 10px; background: #fafbfc;
  cursor: pointer; transition: all 0.2s;
  &:hover, .file-source:hover & { border-color: #18a058; background: #f6ffed; }
}
.empty-text { margin-top:8px; font-size:14px; color:#333; font-weight:500; }
.empty-sub { font-size:12px; color:#999; margin-top:2px; }
.empty-btns { display:flex; gap:8px; margin-top:8px; }

/* ── Filled State ── */
.filled-state { display:flex; gap:0; min-height:120px; }

.sort-area {
  flex:1; display:flex; flex-direction:column; gap:4px; padding:8px; overflow-y:auto;
  border:1px solid #e8eaed; border-right:none; border-radius:10px 0 0 10px; background:#fafbfc;
  max-height:500px;
}
.sort-row {
  display:flex; align-items:center; gap:10px; padding:7px 10px;
  background:#fff; border:1px solid #e8eaed; border-radius:8px; cursor:grab;
  transition:all 0.15s;
  &:hover { background:#f6ffed; border-color:#b7eb8f; }
  &.dragging { opacity:0.5; }
  &.drag-over-target { border-color:#18a058; border-style:dashed; }
  &.dedup-removed { background:#fff0f1; border-color:#ffa39e; .sort-meta { color:#cf1322; } }
}
.sort-idx { width:22px; height:22px; display:flex; align-items:center; justify-content:center; font-size:12px; font-weight:700; background:#18a058; color:#fff; border-radius:50%; flex-shrink:0; }
.sort-name { flex:0 0 auto; font-size:13px; font-weight:500; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; cursor:default; }
.sort-meta { flex:1; font-size:11px; color:#999; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; flex-shrink:0; }
.drag-handle { color:#ccc; flex-shrink:0; cursor:grab; }
.sort-footer { padding:4px 10px; }
.footer-hint { font-size:11px; color:#bbb; }

/* ── Right Sidebar ── */
.action-sidebar {
  width: 96px; display:flex; flex-direction:column; align-items:center; gap:6px;
  padding:12px 8px; border:1px solid #e8eaed; border-left:none; border-radius:0 10px 10px 0; background:#fafbfc;
  flex-shrink:0;
}
.sidebar-label { font-size:11px; color:#888; text-align:center; }

/* ── Tooltip ── */
.file-tooltip {
  position:fixed; z-index:9999; background:#fff; border:1px solid #d0d5dd; border-radius:8px;
  padding:10px 12px; box-shadow:0 4px 16px rgba(0,0,0,0.12); max-width:400px; font-size:12px;
}
.tooltip-row { margin-bottom:4px; word-break:break-all; &.path { color:#666; font-size:11px; } }

/* ── Popover Form ── */
.popover-form { display: flex; flex-direction: column; gap: 8px; }
.popover-title { font-size: 13px; font-weight: 600; margin-bottom: 4px; }
.popover-section { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.popover-label { font-size: 12px; color: #666; width: 42px; flex-shrink: 0; }
.popover-foot { display: flex; justify-content: flex-end; gap: 8px; margin-top: 4px; }

/* ── Tooltip enhancement ── */
.artifact-row { color: #666; font-size: 11px; display: flex; align-items: center; gap: 4px; }
.artifact-row .n-button { margin-left: 4px; }
</style>