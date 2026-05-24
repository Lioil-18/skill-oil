<template>
  <div class="app-shell">
    <n-message-provider>
      <div class="top-bar" ref="topBarRef">
        <span class="logo">VBT</span>
        <span class="title">Video Batch Toolkit</span>
        <div style="flex:1"></div>
        <span class="cuda-label" :class="{ disabled: !cudaAvailable }">CUDA</span>
        <n-switch
          v-model:value="cudaEnabled"
          size="small"
          :disabled="!cudaAvailable"
          :loading="cudaChecking"
          @update:value="toggleCuda"
        />
        <n-tooltip trigger="hover" placement="bottom">
          <template #trigger>
            <n-button size="tiny" quaternary @click="showNewMedia = true">📱 新媒体</n-button>
          </template>
          新媒体视频下载 · 功能即将上线
        </n-tooltip>
        <n-button size="tiny" quaternary @click="showCloudModal = true">☁️ 云盘</n-button>
        <n-button size="tiny" quaternary @click="showDataRelation = true">🔗 数据关系</n-button>
        <n-button size="tiny" secondary @click="showRecordsModal = true">
          <template #icon><n-icon><time-outline /></n-icon></template>
          操作记录
        </n-button>
        <n-button size="tiny" secondary @click="openSettings">⚙️ 设置</n-button>
      </div>
      <TaskProgressBar v-if="app.processingJob" />
      <!-- 顶部常驻日志栏 -->
      <div class="log-zone" ref="logZoneRef">
      <div class="log-bar">
        <div class="log-bar-title" @click="showLogBar = !showLogBar">
          {{ showLogBar ? '▼' : '▶' }} 日志
        </div>
        <span class="log-toggle-text" @click="showLogBar = !showLogBar">
          {{ showLogBar ? '收回' : '展开' }}
        </span>
        <div v-if="!showLogBar" class="log-bar-preview">
          <span v-for="entry in app.logs.slice(-3)" :key="entry.time" class="log-preview-item">
            <span class="log-preview-date">{{ entry.dateStr || '' }}</span>
            <span class="log-preview-msg">{{ entry.msg }}</span>
          </span>
        </div>
        <span v-else class="log-placeholder"></span>
        <span class="log-count-text">{{ app.logs.length }}条</span>
      </div>
      <Transition name="log-slide">
      <div v-if="showLogBar" class="log-expanded">
        <div class="log-expanded-controls">
          <n-button size="tiny" text @click="copyLogs">复制</n-button>
          <n-button size="tiny" text @click="saveLogs">保存</n-button>
        </div>
        <div class="log-expanded-entries" ref="logExpandedRef" @scroll="onLogScroll">
          <div v-for="entry in app.logs" :key="entry.time" :class="['log-expanded-entry', 'log-' + entry.type]">
            <span class="log-expanded-time">{{ formatLogTime(entry.time) }}</span>
            <span class="log-expanded-msg">{{ entry.msg }}</span>
          </div>
        </div>
      </div>
      </Transition>
      </div>
      <div class="tab-bar">
        <button
          v-for="t in app.tabs"
          :key="t.id"
          :class="['tab-btn', { active: app.activeTab === t.id }]"
          @click="app.activeTab = t.id"
        >{{ t.label }}</button>
      </div>
      <div class="content">
        <MergeTab v-if="app.activeTab === 'merge'" />
        <SubtitleTab v-if="app.activeTab === 'subtitle'" />
      </div>

      <!-- 云盘面板 -->
      <n-drawer v-model:show="showCloudModal" placement="right" :width="680">
        <n-drawer-content title="☁️ 云盘" closable>
          <CloudDriveTab />
        </n-drawer-content>
      </n-drawer>

      <!-- 记录面板 -->
      <n-drawer v-model:show="showRecordsModal" placement="right" :width="780">
        <n-drawer-content title="📋 处理记录" closable>
          <FileRecordsTab />
        </n-drawer-content>
      </n-drawer>

      <NewMediaModal v-model:show="showNewMedia" />
      <DataRelationDrawer v-model:show="showDataRelation" />
      <WelcomeWizard v-if="app.showWelcomeWizard" @done="app.dismissWizard" />
      <SettingsModal
        :show="showSettingsModal"
        @close="showSettingsModal = false"
      />

      <!-- 左下角开发者联系信息 -->
      <div class="dev-info">
        <span class="dev-info-text">开发者：lio</span>
        <span class="dev-info-sep">|</span>
        <span class="dev-info-text">wx: offon-ai01</span>
        <n-button size="tiny" text class="dev-copy-btn" @click="copyDevInfo('wx: offon-ai01')"><n-icon :size="12"><CopyOutline /></n-icon></n-button>
        <span class="dev-info-sep">|</span>
        <span class="dev-info-text">Tel: 18610989273</span>
        <n-button size="tiny" text class="dev-copy-btn" @click="copyDevInfo('Tel: 18610989273')"><n-icon :size="12"><CopyOutline /></n-icon></n-button>
        <span class="dev-info-sep">|</span>
        <span class="dev-info-text">Email: 20.lioilioil.08@gmail.com</span>
        <n-button size="tiny" text class="dev-copy-btn" @click="copyDevInfo('Email: 20.lioilioil.08@gmail.com')"><n-icon :size="12"><CopyOutline /></n-icon></n-button>
        <span class="dev-info-sep">|</span>
        <n-button size="tiny" text class="dev-copy-all-btn" @click="copyAllDevInfo">复制全部</n-button>
      </div>

      <!-- 右下角窗口控制图标 -->
      <div class="win-controls">
        <n-tooltip trigger="hover" placement="left">
          <template #trigger>
            <n-button size="tiny" quaternary @click="newWindow">
              <template #icon><n-icon :size="16"><DuplicateOutline /></n-icon></template>
            </n-button>
          </template>
          新建窗口
        </n-tooltip>
        <n-tooltip trigger="hover" placement="left">
          <template #trigger>
            <n-button size="tiny" quaternary @click="reloadPage">
              <template #icon><n-icon :size="16"><RefreshOutline /></n-icon></template>
            </n-button>
          </template>
          刷新页面
        </n-tooltip>
        <n-tooltip trigger="hover" placement="left">
          <template #trigger>
            <n-button size="tiny" quaternary @click="forceReloadPage">
              <template #icon><n-icon :size="16"><RefreshCircleOutline /></n-icon></template>
            </n-button>
          </template>
          强制刷新页面
        </n-tooltip>
        <n-tooltip trigger="hover" placement="left">
          <template #trigger>
            <n-button size="tiny" quaternary @click="openDevTools">
              <template #icon><n-icon :size="16"><BugOutline /></n-icon></template>
            </n-button>
          </template>
          打开开发者工具
        </n-tooltip>
      </div>
    </n-message-provider>
  </div>
</template>

<script setup>
import { ref, onMounted, watch, nextTick } from 'vue'
import { NButton, NDrawer, NDrawerContent, NMessageProvider, NSwitch, NTooltip, NIcon, createDiscreteApi } from 'naive-ui'
import { DuplicateOutline, RefreshOutline, RefreshCircleOutline, BugOutline, CopyOutline, TimeOutline } from '@vicons/ionicons5'
import { useAppStore } from './stores/app.js'
import MergeTab from './components/MergeTab.vue'
import SubtitleTab from './components/SubtitleTab.vue'
import CloudDriveTab from './components/CloudDriveTab.vue'
import FileRecordsTab from './components/FileRecordsTab.vue'
import TaskProgressBar from './components/TaskProgressBar.vue'
import SettingsModal from './components/SettingsModal.vue'
import NewMediaModal from './components/NewMediaModal.vue'
import DataRelationDrawer from './components/DataRelationDrawer.vue'
import WelcomeWizard from './components/WelcomeWizard.vue'

const app = useAppStore()
const showCloudModal = ref(false)
const showRecordsModal = ref(false)
const showNewMedia = ref(false)
const showDataRelation = ref(false)
const showSettingsModal = ref(false)
const cudaAvailable = ref(false)
const cudaEnabled = ref(false)
const cudaChecking = ref(false)

async function checkCuda() {
  cudaChecking.value = true
  try {
    const r = await window.vbt?.api.cudaStatus()
    if (r?.ok) cudaAvailable.value = !!r.cuda_available
  } catch { cudaAvailable.value = false }
  cudaChecking.value = false
}

async function toggleCuda(v) {
  cudaEnabled.value = v
  try { await window.vbt?.api.cudaSwitch(v ? 'cuda' : 'cpu') }
  catch { app.addLog('CUDA 切换失败', 'error'); cudaEnabled.value = !v }
}

onMounted(() => { checkCuda(); app.checkFirstRun(); app.silentEnvCheck() })

const showLogBar = ref(false)
const logExpandedRef = ref(null)
const logAtBottom = ref(true)
const topBarRef = ref(null)
const logZoneRef = ref(null)

function onDocumentClick(e) {
  const log = logZoneRef.value
  const bar = topBarRef.value
  if ((log && log.contains(e.target)) || (bar && bar.contains(e.target))) return
  showLogBar.value = false
}

function scrollLogToBottom(behavior = 'smooth') {
  const el = logExpandedRef.value
  if (!el || el.scrollHeight <= el.clientHeight + 1) return
  el.scrollTo({ top: el.scrollHeight, behavior })
}

function onLogScroll() {
  const el = logExpandedRef.value
  if (!el) return
  logAtBottom.value = (el.scrollHeight - el.scrollTop - el.clientHeight) <= 5
}

watch(showLogBar, (v) => {
  if (v) {
    logAtBottom.value = true
    nextTick(() => { scrollLogToBottom('smooth'); document.addEventListener('click', onDocumentClick) })
  } else {
    document.removeEventListener('click', onDocumentClick)
  }
})

watch(() => app.logs.length, () => {
  if (showLogBar.value && logAtBottom.value) nextTick(() => scrollLogToBottom('smooth'))
})

function formatLogTime(ts) {
  const d = new Date(ts)
  return `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}:${String(d.getSeconds()).padStart(2,'0')}`
}

function copyLogs() {
  const text = app.logs.map(e => `[${formatLogTime(e.time)}] ${e.msg}`).join('\n')
  navigator.clipboard.writeText(text).then(
    () => app.addLog('日志已复制到剪贴板', 'info'),
    () => app.addLog('日志复制失败', 'error')
  )
}

function saveLogs() {
  const text = app.logs.map(e => `[${formatLogTime(e.time)}] ${e.msg}`).join('\n')
  const blob = new Blob([text], { type: 'text/plain' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = `vbt_log_${Date.now()}.txt`; a.click()
  URL.revokeObjectURL(url)
  app.addLog('日志已保存', 'info')
}

function openSettings() {
  showSettingsModal.value = true
}
async function newWindow() { try { await window.vbt?.window?.newWindow() } catch {} }
async function reloadPage() { try { await window.vbt?.window?.reload() } catch {} }
async function forceReloadPage() { try { await window.vbt?.window?.forceReload() } catch {} }
async function openDevTools() { try { await window.vbt?.window?.openDevTools() } catch {} }

const { message } = createDiscreteApi(['message'])
function copyDevInfo(text) {
  navigator.clipboard.writeText(text).then(
    () => message.success('复制成功'),
    () => message.error('复制失败')
  )
}
function copyAllDevInfo() {
  const all = '开发者：lio\nwx: offon-ai01\nTel: 18610989273\nEmail: 20.lioilioil.08@gmail.com'
  navigator.clipboard.writeText(all).then(
    () => message.success('复制成功'),
    () => message.error('复制失败')
  )
}
</script>

<style lang="scss" scoped>
.app-shell { display: flex; flex-direction: column; height: 100vh; background: #f7f8fa; }
.top-bar { display: flex; align-items: center; height: 48px; padding: 0 16px; background: #fff; border-bottom: 1px solid #e8eaed; flex-shrink: 0; gap: 6px; }
.logo { font-size: 18px; font-weight: 800; color: #18a058; }
.title { font-size: 15px; font-weight: 600; color: #333; }
.tab-bar { display: flex; flex-shrink: 0; background: #fff; border-bottom: 1px solid #e8eaed; padding: 0 16px; gap: 0; }
.tab-btn { padding: 8px 20px; border: none; background: transparent; font-size: 13px; color: #666; cursor: pointer; border-bottom: 2px solid transparent; transition: all 0.15s; }
.tab-btn:hover { color: #18a058; }
.tab-btn.active { color: #18a058; border-bottom-color: #18a058; font-weight: 600; }
.content { flex: 1; overflow: auto; padding: 16px; }
.cuda-label { font-size: 11px; color: #666; flex-shrink: 0; &.disabled { color: #bbb; } }
.dev-info { position: fixed; left: 16px; bottom: 16px; display: flex; align-items: center; gap: 2px; font-size: 12px; color: #999; opacity: 0.6; z-index: 100; transition: opacity 0.2s; user-select: none; }
.dev-info:hover { opacity: 0.9; }
.dev-info-text { flex-shrink: 0; }
.dev-info-sep { color: #ccc; flex-shrink: 0; }
.dev-copy-btn { padding: 0 2px !important; min-width: 16px; }
.dev-copy-all-btn { padding: 0 4px !important; font-size: 11px; color: #18a058; }
.win-controls { position: fixed; right: 8px; bottom: 12px; display: flex; flex-direction: column; gap: 4px; z-index: 100; }
/* ── 日志区域 ── */
.log-zone { flex-shrink: 0; position: relative; z-index: 50; }
.log-bar { display:flex; align-items:center; gap:8px; padding:6px 16px; background:#fafbfc; border-bottom:1px solid #e8eaed; font-size:12px; min-height:32px; }
.log-bar-title { font-weight:600; color:#18a058; flex-shrink:0; font-size:12px; cursor:pointer; user-select:none; }
.log-toggle-text { flex-shrink:0; cursor:pointer; color:#999; font-size:12px; &:hover { color:#18a058; } }
.log-bar-preview { flex:1; overflow:hidden; display:flex; gap:12px; align-items:center; min-width:0; mask-image:linear-gradient(90deg, #000 85%, transparent); -webkit-mask-image:linear-gradient(90deg, #000 85%, transparent); }
.log-preview-item { display:inline-flex; gap:6px; align-items:center; white-space:nowrap; flex-shrink:0; }
.log-preview-date { color:#bbb; font-size:11px; }
.log-preview-msg { color:#666; overflow:hidden; text-overflow:ellipsis; max-width:250px; white-space:nowrap; }
.log-placeholder { flex:1; }
.log-count-text { flex-shrink:0; background:#e8eaed; color:#666; font-size:11px; padding:0 6px; border-radius:10px; line-height:18px; }
.log-expanded { position: absolute; top: 100%; left: 0; right: 0; max-height: 260px; display: flex; flex-direction: column; overflow: hidden; background: #fafbfc; border-bottom: 1px solid #e8eaed; box-shadow: 0 4px 16px rgba(0,0,0,0.08); transition: opacity 0.2s ease, transform 0.2s ease; }
.log-expanded-controls { display:flex; gap:8px; padding:4px 16px; border-bottom:1px solid #f0f0f0; flex-shrink:0; }
.log-expanded-entries { overflow-y: auto; padding: 6px 16px; font-family: 'Consolas','Courier New',monospace; font-size: 12px; line-height: 1.8; }
.log-expanded-entry { display:flex; gap:8px; }
.log-expanded-time { color:#999; flex-shrink:0; }
.log-expanded-msg { color:#333; word-break:break-all; }
.log-info .log-expanded-msg { color:#333; }
.log-error .log-expanded-msg { color:#d03050; }
.log-warning .log-expanded-msg { color:#f0a500; }

/* 日志展开/收起过渡动画 */
.log-slide-enter-active,
.log-slide-leave-active { transition: all 0.25s ease; }
.log-slide-enter-from,
.log-slide-leave-to { opacity: 0; transform: translateY(-12px); }
</style>