<template>
  <n-drawer v-model:show="visible" :width="460" placement="right">
    <n-drawer-content title="🎙️ pyannote.audio" closable>
      <n-space vertical size="medium">
        <!-- Status Display -->
        <n-descriptions :column="1" bordered size="small">
          <n-descriptions-item label="状态">
            <n-space :size="6" align="center">
              <n-tag :type="statusTag" size="small">{{ statusText }}</n-tag>
              <n-spin v-if="statusState === 'installing' || statusState === 'checking'" size="small" />
            </n-space>
          </n-descriptions-item>
          <n-descriptions-item v-if="installed && version" label="版本">
            {{ version }}
            <n-tag v-if="updatable" type="warning" size="tiny" style="margin-left:6px">有更新</n-tag>
          </n-descriptions-item>
          <n-descriptions-item v-if="statusState === 'installing' || statusState === 'updating'" label="进度">
            <n-space vertical :size="4" style="width:100%">
              <n-progress type="line" :percentage="installProgress" :status="installProgressStatus"
                :indicator-placement="'inside'" />
              <n-text depth="3" style="font-size:11px; word-break: break-all">{{ installMessage }}</n-text>
            </n-space>
          </n-descriptions-item>
        </n-descriptions>

        <!-- Dynamic Action Buttons -->
        <n-space justify="start">
          <!-- State: not installed -->
          <n-button v-if="statusState === 'not_installed'" type="primary" @click="onInstall" :loading="false">
            📦 安装 pyannote.audio
          </n-button>
          <!-- State: checking -->
          <n-button v-if="statusState === 'checking'" disabled secondary>
            ⏳ 检查中...
          </n-button>
          <!-- State: installing -->
          <template v-if="statusState === 'installing' || statusState === 'updating'">
            <n-button type="warning" secondary @click="onCancel">
              🛑 取消
            </n-button>
          </template>
          <!-- State: installed -->
          <template v-if="statusState === 'installed'">
            <n-button v-if="updatable" type="info" @click="onUpdate">
              🔄 更新至最新
            </n-button>
            <n-button type="error" secondary @click="showUninstallConfirm = true">
              🗑 卸载
            </n-button>
            <n-button quaternary size="small" @click="showClearConfirm = true">
              🧹 清除缓存
            </n-button>
          </template>
          <!-- State: failed -->
          <template v-if="statusState === 'failed'">
            <n-button type="primary" @click="onRetry">
              🔄 重试
            </n-button>
            <n-button quaternary size="small" @click="showClearConfirm = true">
              🧹 清除缓存
            </n-button>
          </template>
        </n-space>

        <!-- Model Cache & Offline -->
        <n-divider />
        <n-text depth="3" style="font-size:12px;font-weight:600;margin-bottom:8px;display:block">💾 模型离线缓存</n-text>

        <n-descriptions :column="1" bordered size="small">
          <n-descriptions-item label="缓存状态">
            <n-tag :type="modelCached ? 'success' : 'warning'" size="small">
              {{ modelCached ? '已缓存' : '未缓存' }}
            </n-tag>
          </n-descriptions-item>
          <n-descriptions-item v-if="modelCached && modelCachePath" label="缓存路径">
            <n-text depth="3" style="font-size:11px; word-break: break-all">{{ modelCachePath }}</n-text>
          </n-descriptions-item>
          <n-descriptions-item label="运行模式">
            <n-tag :type="offlineMode === 'offline' ? 'warning' : 'info'" size="small">
              {{ offlineMode === 'offline' ? '🔒 离线' : offlineMode === 'online' ? '🌐 强制在线' : '🔄 自动' }}
            </n-tag>
            <n-text depth="3" style="font-size:11px;margin-left:4px">
              {{ offlineMode === 'offline' ? '仅用本地缓存' : offlineMode === 'online' ? '每次从网络下载' : '缓存优先，自动回退' }}
            </n-text>
          </n-descriptions-item>
        </n-descriptions>

        <n-space justify="start" style="margin-top:8px">
          <n-button v-if="!modelCached && installed"
            type="primary" size="small" @click="onDownloadModel"
            :loading="modelDownloading">
            📥 预下载模型 (~500MB)
          </n-button>
        </n-space>

        <!-- Model download progress -->
        <n-space v-if="modelDownloading" vertical :size="4" style="margin-top:8px;width:100%">
          <n-progress type="line" :percentage="modelDownloadProgress"
            :status="modelDownloadProgress === 100 ? 'success' : undefined"
            :indicator-placement="'inside'" />
          <n-text depth="3" style="font-size:11px">{{ modelDownloadMessage }}</n-text>
          <n-button size="tiny" quaternary @click="stopModelDownloadPoll">取消</n-button>
        </n-space>

        <!-- Result Alert -->
        <n-alert v-if="lastResult" :type="lastResult.ok ? 'success' : 'error'" :show-icon="false">
          <template #header>{{ lastResult.ok ? '✅ 操作成功' : '❌ 操作失败' }}</template>
          <n-text v-if="lastResult.note" depth="3" style="font-size:12px; display:block; margin-top:4px">
            {{ lastResult.note }}
          </n-text>
          <n-text v-if="lastResult.error" depth="3" style="font-size:11px; color:#d03050">
            {{ lastResult.error }}
          </n-text>
        </n-alert>

        <n-divider />

        <n-text depth="3" style="font-size:12px">
          pyannote.audio 提供说话人分离（Speaker Diarization）能力。
          安装后模型文件（~500MB）将在首次使用时自动下载到 HuggingFace 缓存目录。
          <br/><br/>
          使用前需接受两个模型协议：
          <n-button text type="info" @click="openUrl('https://huggingface.co/pyannote/speaker-diarization-3.1')" size="tiny">
            speaker-diarization-3.1
          </n-button>
          ·
          <n-button text type="info" @click="openUrl('https://huggingface.co/pyannote/segmentation-3.0')" size="tiny">
            segmentation-3.0
          </n-button>
        </n-text>
      </n-space>
    </n-drawer-content>

    <!-- Uninstall Confirm Modal -->
    <n-modal v-model:show="showUninstallConfirm" preset="dialog" type="warning" title="确认卸载"
      content="卸载将移除 pyannote.audio Python 包。模型缓存文件不受影响。确定继续？"
      positive-text="确认卸载" negative-text="取消"
      @positive-click="onUninstall" />

    <!-- Clear Cache Confirm Modal -->
    <n-modal v-model:show="showClearConfirm" preset="dialog" type="warning" title="确认清除缓存"
      content="清除将删除 HuggingFace 缓存中的 pyannote 模型文件（~500MB）。需要时可重新下载。确定继续？"
      positive-text="确认清除" negative-text="取消"
      @positive-click="onClearCache" />
  </n-drawer>
</template>

<script setup>
import { ref, watch, computed, onBeforeUnmount } from 'vue'
import {
  NDrawer, NDrawerContent, NButton, NSpace, NDescriptions, NDescriptionsItem,
  NTag, NText, NAlert, NDivider, NProgress, NSpin, NModal, useMessage
} from 'naive-ui'
import { useAppStore } from '../stores/app.js'

const props = defineProps({ show: Boolean })
const emit = defineEmits(['update:show', 'updated'])
const app = useAppStore()
const message = useMessage()

const visible = ref(false)
// 6 states: not_installed, checking, installing, installed, updating, failed
const statusState = ref('not_installed')
const installed = ref(false)
const version = ref('')
const updatable = ref(false)
const installProgress = ref(0)
const installMessage = ref('')
const lastResult = ref(null)
const showUninstallConfirm = ref(false)
const showClearConfirm = ref(false)

// Model download state
const modelCached = ref(false)
const modelCachePath = ref('')
const offlineMode = ref('auto')
const modelDownloading = ref(false)
const modelDownloadProgress = ref(0)
const modelDownloadMessage = ref('')
let modelDownloadPollTimer = null
let modelJobId = null

let progressTimer = null
let currentJobId = null

const statusTag = computed(() => {
  switch (statusState.value) {
    case 'installed': return 'success'
    case 'installing': case 'updating': return 'info'
    case 'failed': return 'error'
    case 'checking': return 'warning'
    default: return 'default'
  }
})
const statusText = computed(() => {
  switch (statusState.value) {
    case 'not_installed': return '未安装'
    case 'checking': return '检查中...'
    case 'installing': return '安装中...'
    case 'updating': return '更新中...'
    case 'installed': return updatable.value ? `已安装 v${version.value}（有更新）` : `已安装 v${version.value}`
    case 'failed': return '安装失败'
    default: return '未知'
  }
})
const installProgressStatus = computed(() =>
  statusState.value === 'failed' ? 'error' : undefined
)

watch(() => props.show, async (v) => {
  visible.value = v
  if (v) {
    lastResult.value = null
    installProgress.value = 0
    installMessage.value = ''
    statusState.value = 'checking'
    await checkStatus()
    if (statusState.value === 'installing') startPolling()
  }
})
watch(visible, (v) => { if (!v) { stopPolling(); stopModelDownloadPoll(); emit('update:show', false) } })

onBeforeUnmount(() => { stopPolling(); stopModelDownloadPoll() })

async function checkStatus() {
  try {
    const r = await app.getPyannoteStatus()
    installed.value = r?.installed || false
    version.value = r?.version || ''
    updatable.value = r?.updatable || false
    modelCached.value = r?.model_cached || false
    modelCachePath.value = r?.cache_path || ''
    offlineMode.value = r?.offline_mode || 'auto'
    if (installed.value) {
      statusState.value = 'installed'
    } else {
      statusState.value = 'not_installed'
      installProgress.value = 0
      installMessage.value = ''
    }
  } catch {
    statusState.value = 'not_installed'
  }
}

async function onInstall() {
  lastResult.value = null
  installProgress.value = 0
  installMessage.value = '开始安装...'
  statusState.value = 'installing'
  try {
    const r = await app.installPyannote()
    if (!r?.ok) {
      lastResult.value = { ok: false, error: r?.error || '安装请求失败' }
      statusState.value = 'failed'
      return
    }
    currentJobId = r.job_id
    lastResult.value = { ok: true, note: r.note || '' }
    startPolling()
  } catch (e) {
    lastResult.value = { ok: false, error: e.message }
    statusState.value = 'failed'
  }
}

async function onRetry() {
  statusState.value = 'not_installed'
  installProgress.value = 0
  installMessage.value = ''
  lastResult.value = null
  await onInstall()
}

async function onUpdate() {
  lastResult.value = null
  installProgress.value = 0
  installMessage.value = '开始更新...'
  statusState.value = 'updating'
  try {
    const r = await app.updatePyannote()
    if (!r?.ok) {
      lastResult.value = { ok: false, error: r?.error || '更新请求失败' }
      statusState.value = 'installed'
      return
    }
    currentJobId = r.job_id
    startPolling()
  } catch (e) {
    lastResult.value = { ok: false, error: e.message }
    statusState.value = 'installed'
  }
}

async function onCancel() {
  stopPolling()
  try {
    await app.cancelPyannote(currentJobId)
  } catch { /* ignore */ }
  message.info('已取消操作')
  statusState.value = installed.value ? 'installed' : 'not_installed'
  installProgress.value = 0
}

async function onUninstall() {
  showUninstallConfirm.value = false
  lastResult.value = null
  try {
    const r = await window.vbt?.api?.pyannoteUninstall?.()
    lastResult.value = r
    await checkStatus()
    emit('updated')
  } catch (e) {
    lastResult.value = { ok: false, error: e.message }
  }
}

async function onClearCache() {
  showClearConfirm.value = false
  lastResult.value = null
  try {
    const r = await app.clearPyannoteCache()
    lastResult.value = r
    if (r?.ok) {
      message.success(`已清除 ${r.deleted_repos || 0} 个缓存仓库`)
    }
  } catch (e) {
    lastResult.value = { ok: false, error: e.message }
  }
}

function startPolling() {
  stopPolling()
  progressTimer = setInterval(pollProgress, 1000)
}

function stopPolling() {
  if (progressTimer) { clearInterval(progressTimer); progressTimer = null }
}

async function pollProgress() {
  try {
    const r = await app.pollPyannoteProgress(currentJobId)
    if (!r?.ok || !r.job) return
    const job = r.job
    installMessage.value = job.message || ''
    if (job.status === 'running') {
      installProgress.value = Math.min((job.progress || 0) + 5, 95) // simulate gradual fill
    } else if (job.status === 'completed') {
      installProgress.value = 100
      stopPolling()
      statusState.value = 'installing' ? 'installed' : 'installed'
      lastResult.value = { ok: true, note: '安装完成！' }
      await checkStatus()
      emit('updated')
    } else if (job.status === 'failed') {
      stopPolling()
      statusState.value = 'failed'
      lastResult.value = { ok: false, error: job.message || '安装失败' }
    } else if (job.status === 'cancelled') {
      stopPolling()
      statusState.value = installed.value ? 'installed' : 'not_installed'
      installProgress.value = 0
    }
  } catch { /* ignore */ }
}

async function onDownloadModel() {
  if (modelDownloading.value) return
  if (offlineMode.value === 'offline') {
    message.warning('当前为离线模式，请切换到自动或强制在线后重试')
    return
  }
  modelDownloading.value = true
  modelDownloadProgress.value = 0
  modelDownloadMessage.value = '开始下载模型...'
  lastResult.value = null
  try {
    const r = await app.downloadPyannoteModel()
    if (!r?.ok) {
      lastResult.value = { ok: false, error: r?.error || '下载请求失败' }
      modelDownloading.value = false
      return
    }
    modelJobId = r.job_id
    lastResult.value = { ok: true, note: r.note || '' }
    startModelDownloadPoll()
  } catch (e) {
    lastResult.value = { ok: false, error: e.message }
    modelDownloading.value = false
  }
}

function startModelDownloadPoll() {
  stopModelDownloadPoll()
  modelDownloadPollTimer = setInterval(pollModelDownloadProgress, 1500)
}

function stopModelDownloadPoll() {
  if (modelDownloadPollTimer) { clearInterval(modelDownloadPollTimer); modelDownloadPollTimer = null }
}

async function pollModelDownloadProgress() {
  try {
    const r = await app.pollDownloadModelProgress(modelJobId)
    if (!r?.ok || !r.job) return
    const job = r.job
    modelDownloadMessage.value = job.message || ''
    if (job.status === 'running') {
      modelDownloadProgress.value = Math.min((job.progress || 0) + 3, 95)
    } else if (job.status === 'completed') {
      modelDownloadProgress.value = 100
      modelDownloading.value = false
      stopModelDownloadPoll()
      lastResult.value = { ok: true, note: '模型下载完成！' }
      await checkStatus()
      emit('updated')
    } else if (job.status === 'failed') {
      modelDownloading.value = false
      stopModelDownloadPoll()
      lastResult.value = { ok: false, error: job.message || '下载失败' }
    } else if (job.status === 'cancelled') {
      modelDownloading.value = false
      stopModelDownloadPoll()
      modelDownloadProgress.value = 0
    }
  } catch { /* ignore */ }
}

function openUrl(url) {
  window.vbt?.shell?.openExternal(url)
}
</script>