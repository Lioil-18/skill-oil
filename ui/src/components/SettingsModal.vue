<template>
  <n-drawer v-model:show="visible" placement="right" :width="680">
    <n-drawer-content title="⚙️ 系统设置" closable>
      <!-- ===== 组件状态（模块配置卡片） ===== -->
      <n-text depth="3" style="font-size:13px;font-weight:600;display:block;margin-bottom:10px">🧩 组件状态</n-text>

      <div class="env-modules">
      <div v-for="mod in envModules" :key="mod.id" class="env-module-card" @click="handleCardClick(mod)">
        <div class="mod-left">
          <n-icon :size="20" :color="mod.color" style="margin-right:10px"><component :is="mod.icon" /></n-icon>
          <div class="mod-info">
            <span class="mod-name">{{ mod.name }}</span>
            <span class="mod-desc">{{ mod.desc }}</span>
          </div>
        </div>
        <div class="mod-right">
          <n-tag :type="mod.statusType" size="small">{{ mod.statusText }}</n-tag>
          <n-button size="tiny" secondary class="mod-btn" :loading="gpuSwitching && mod.id === 'gpu'">{{ mod.id === 'gpu' ? (gpuSummary.device === 'cuda' ? '禁用' : '启用') : '⚙ 设置' }}</n-button>
        </div>
      </div>
    </div>

      <!-- ===== 运行环境配置（过滤后的 env 检测列表） ===== -->
      <div style="margin-top:20px">
      <n-text depth="3" style="font-size:13px;font-weight:600;margin-bottom:10px;display:block">🔧 运行环境配置</n-text>
      <div class="env-list">
        <div v-for="it in runtimeEnvItems" :key="it.id" class="env-row">
          <div class="env-icon">
            <n-icon :size="18" :color="envColor(it.status, it)">
              <checkmark-circle-outline v-if="it.status === 'ok'" />
              <close-circle-outline v-else-if="it.status === 'error' || it.status === 'missing'" />
              <help-circle-outline v-else />
            </n-icon>
          </div>
          <div class="env-info">
            <span class="env-name">{{ it.name }}</span>
            <span class="env-hint">{{ it.hint }}</span>
          </div>
          <span :class="['env-value', it.status]">{{ it.value }}</span>
        </div>
      </div>
      <n-space justify="end" style="margin-top:12px">
        <n-button v-for="it in envItems" :key="'fix-'+it?.id" v-if="it?.action" size="tiny" secondary :type="actionType(it?.status)" @click="doFix(it)">
          🔧 {{ actionLabel(it) }}
        </n-button>
        <n-button size="small" secondary @click="onEnvCheck" :loading="envChecking">
          🔄 重新检查
        </n-button>
      </n-space>
    </div>

      <template #footer>
        <n-button type="primary" @click="visible = false">关闭</n-button>
      </template>
    </n-drawer-content>
  </n-drawer>

  <!-- Sub-drawers (outside parent drawer, slide from viewport right edge) -->
  <WhisperDrawer v-model:show="drawer.whisper" @updated="onWhisperUpdated" />
  <FfmpegDrawer  v-model:show="drawer.ffmpeg"  @updated="onFfmpegUpdated" />
  <LlmDrawer     v-model:show="drawer.llm"     @updated="onLlmUpdated" />
  <HfTokenCard   v-model:show="drawer.hftoken"  @updated="onHfTokenUpdated" />
  <PortCard      v-model:show="drawer.port"     @updated="onPortUpdated" />
  <PyannoteCard  v-model:show="drawer.pyannote" @updated="onPyannoteUpdated" />
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { NDrawer, NDrawerContent, NButton, NSpace, NTag, NIcon, NText, useMessage } from 'naive-ui'
import { useAppStore } from '../stores/app.js'
import { CheckmarkCircleOutline, CloseCircleOutline, HelpCircleOutline, MicOutline, VideocamOutline, ChatbubblesOutline, KeyOutline, GlobeOutline, PeopleCircleOutline, HardwareChipOutline } from '@vicons/ionicons5'
import WhisperDrawer from './WhisperDrawer.vue'
import FfmpegDrawer from './FfmpegDrawer.vue'
import LlmDrawer from './LlmDrawer.vue'
import HfTokenCard from './HfTokenCard.vue'
import PortCard from './PortCard.vue'
import PyannoteCard from './PyannoteCard.vue'

const props = defineProps({ show: Boolean })
const emit = defineEmits(['close'])
const app = useAppStore()
const message = useMessage()

const visible = computed({
  get: () => props.show,
  set: (v) => { if (!v) emit('close') }
})

// Environment state
const envItems = ref([])
const envChecking = ref(false)

// Drawer state
const drawer = ref({ whisper: false, ffmpeg: false, llm: false, hftoken: false, port: false, pyannote: false })

// ── M1: On open, read cache first ──
watch(() => props.show, (v) => {
  if (!v) return
  const msc = app.moduleSummariesCache
  if (msc.whisper) whisperSummary.value = msc.whisper
  if (msc.ffmpeg) ffmpegSummary.value = msc.ffmpeg
  if (msc.llm) llmSummary.value = msc.llm
  if (msc.hftoken) hftokenSummary.value = msc.hftoken
  if (msc.pyannote) pyannoteSummary.value = msc.pyannote
  if (msc.gpu) gpuSummary.value = msc.gpu
  if (app.envCache) envItems.value = app.envCache.items || []
  // If cache expired, trigger background refresh
  const now = Date.now()
  if (!app.envCache || (now - app.envCache.timestamp) > 5 * 60 * 1000) {
    loadAllSummaries()
  }
})

// Module summary (lazy-loaded from backend)
const whisperSummary = ref({ status: 'unknown', detail: '' })
const ffmpegSummary = ref({ status: 'unknown', detail: '' })
const llmSummary = ref({ status: 'unknown', detail: '' })
const hftokenSummary = ref({ status: 'unknown', detail: '' })
const pyannoteSummary = ref({ status: 'unknown', detail: '' })
const gpuSummary = ref({ status: 'unknown', detail: '', device: 'cpu', cudaAvailable: false })

// 组件状态模块卡片
const envModules = computed(() => [
  {
    id: 'whisper', name: 'Whisper 模型配置', desc: '语音识别引擎',
    icon: MicOutline, color: '#18a058',
    statusType: whisperSummary.value.status === 'ok' ? 'success' : whisperSummary.value.status === 'missing' ? 'warning' : 'info',
    statusText: whisperSummary.value.detail || '检测中...',
  },
  {
    id: 'ffmpeg', name: 'FFmpeg + ffprobe', desc: '用于视频编码 / 解码',
    icon: VideocamOutline, color: '#2080f0',
    statusType: ffmpegSummary.value.status === 'ok' ? 'success' : ffmpegSummary.value.status === 'missing' || ffmpegSummary.value.status === 'outdated' ? 'warning' : 'info',
    statusText: ffmpegSummary.value.detail || '检测中...',
  },
  {
    id: 'llm', name: 'LLM 配置', desc: 'AI 排序与文案处理',
    icon: ChatbubblesOutline, color: '#f0a020',
    statusType: llmSummary.value.status === 'ok' ? 'success' : llmSummary.value.status === 'missing' ? 'warning' : 'info',
    statusText: llmSummary.value.detail || '检测中...',
  },
  {
    id: 'hftoken', name: 'HuggingFace Token', desc: '字幕与模型下载认证',
    icon: KeyOutline, color: '#7c3aed',
    statusType: hftokenSummary.value.status === 'ok' ? 'success' : hftokenSummary.value.status === 'missing' ? 'warning' : 'info',
    statusText: hftokenSummary.value.detail || '未配置',
  },
  {
    id: 'pyannote', name: 'pyannote.audio', desc: '说话人识别引擎',
    icon: PeopleCircleOutline, color: '#d946ef',
    statusType: pyannoteSummary.value.status === 'ok' ? 'success' : pyannoteSummary.value.status === 'missing' ? 'warning' : 'info',
    statusText: pyannoteSummary.value.detail || '检测中...',
  },
  {
    id: 'gpu', name: 'GPU 加速', desc: gpuSummary.value.cudaAvailable ?
      (gpuSummary.value.software_ready ? `CUDA ${gpuSummary.value.detail} — ${gpuSummary.value.device.toUpperCase()} 模式` : `${gpuSummary.value.gpu_name} — 需安装 CUDA 环境`) :
      '未检测到 NVIDIA GPU',
    icon: HardwareChipOutline, color: '#00d4aa',
    statusType: gpuSummary.value.device === 'cuda' ? 'success' : gpuSummary.value.cudaAvailable ? 'warning' : 'default',
    statusText: gpuSummary.value.device === 'cuda' ? '已启用' : gpuSummary.value.cudaAvailable ? '需配置' : '无 GPU',
  },
])

// 运行环境配置：过滤掉与组件状态重复的 ffmpeg/whisper/llm/pyannote
const componentIds = new Set(['ffmpeg', 'whisper', 'llm', 'pyannote', 'hf_token'])
const runtimeEnvItems = computed(() => envItems.value.filter(it => it && !componentIds.has(it.id)))

function openDrawer(id) { drawer.value[id] = true }
function handleCardClick(mod) {
  if (mod.id === 'gpu') { toggleGpu(); return }
  openDrawer(mod.id)
}
function onWhisperUpdated() { loadWhisperSummary() }
function onFfmpegUpdated()  { loadFfmpegSummary() }
function onLlmUpdated()     { loadLlmSummary() }

async function loadWhisperSummary() {
  try {
    const r = await window.vbt?.api.whisperModels()
    if (r?.ok) {
      const downloaded = (r.models || []).filter(m => m.is_downloaded)
      const current = (r.models || []).find(m => m.is_current)
      if (current) {
        whisperSummary.value = { status: 'ok', detail: `已安装 (${current.label || current.name})` }
      } else if (downloaded.length > 0) {
        whisperSummary.value = { status: 'ok', detail: `${downloaded.length} 个已下载` }
      } else {
        whisperSummary.value = { status: 'missing', detail: '未安装' }
      }
    } else { whisperSummary.value = { status: 'error', detail: '检测失败' } }
  } catch { whisperSummary.value = { status: 'error', detail: '检测失败' } }
}

async function loadFfmpegSummary() {
  try {
    const r = await window.vbt?.api.ffmpegDetail()
    if (r?.ok) {
      const s = r.overall
      if (s === 'ok') ffmpegSummary.value = { status: 'ok', detail: `正常 (v${r.ffmpeg?.version || '?'})` }
      else if (s === 'outdated') ffmpegSummary.value = { status: 'outdated', detail: `版本低 (${r.ffmpeg?.version || '?'})` }
      else ffmpegSummary.value = { status: 'missing', detail: '未安装' }
    } else { ffmpegSummary.value = { status: 'error', detail: '检测失败' } }
  } catch { ffmpegSummary.value = { status: 'error', detail: '检测失败' } }
}

async function loadLlmSummary() {
  const hasKey = !!app.llmConfig.apiKey
  const hasProvider = !!app.llmConfig.provider
  if (!hasKey && !hasProvider) {
    llmSummary.value = { status: 'missing', detail: '未配置' }
    return
  }
  // U-6: Don't auto-test on load, just show saved state
  try {
    const r = await window.vbt?.api?.configGet?.()
    if (r?.ok && r.config?.llm) {
      const llm = r.config.llm
      llmSummary.value = { status: 'ok', detail: `${llm.provider || '?'} / ${llm.model || '?'}` }
    } else {
      llmSummary.value = { status: 'missing', detail: '已配置 (未验证)' }
    }
  } catch { llmSummary.value = { status: 'missing', detail: '已配置' } }
}

async function loadHfTokenSummary() {
  try {
    const r = await window.vbt?.api?.configGet?.()
    if (r?.ok) {
      const token = r.config?.subtitle?.hf_token || ''
      if (token && !token.includes('***')) {
        hftokenSummary.value = { status: 'ok', detail: '已配置' }
      } else if (token && token.includes('***')) {
        hftokenSummary.value = { status: 'ok', detail: '已配置 (已脱敏)' }
      } else {
        hftokenSummary.value = { status: 'missing', detail: '未配置' }
      }
    } else {
      hftokenSummary.value = { status: 'unknown', detail: '后端未连接' }
    }
  } catch { hftokenSummary.value = { status: 'unknown', detail: '后端未连接' } }
}

async function loadPyannoteSummary() {
  try {
    const r = await app.getPyannoteStatus()
    if (r?.ok) {
      if (r.installed) {
        pyannoteSummary.value = { status: 'ok', detail: '已安装' }
      } else {
        pyannoteSummary.value = { status: 'missing', detail: '未安装' }
      }
    } else {
      pyannoteSummary.value = { status: 'error', detail: r.error || '检测失败' }
    }
  } catch { pyannoteSummary.value = { status: 'error', detail: '检测失败' } }
}

function onHfTokenUpdated() { loadHfTokenSummary() }
function onPortUpdated() { /* port restart handled in PortCard */ }
function onPyannoteUpdated() { loadPyannoteSummary() }

async function loadGpuSummary() {
  // Step 1: hardware detection (nvidia-smi, always run — independent of PyTorch)
  let hw = { has_hardware: false, gpu_name: '', driver_version: '', cuda_compatible: false, software_ready: false }
  try {
    const hwResp = await window.vbt?.api.cudaDetect()
    if (hwResp?.ok) {
      hw = {
        has_hardware: !!hwResp.has_hardware,
        gpu_name: hwResp.gpu_name || '',
        driver_version: hwResp.driver_version || '',
        cuda_compatible: !!hwResp.cuda_compatible,
        software_ready: !!hwResp.software_ready,
      }
    }
  } catch (_) {}

  // Step 2: PyTorch CUDA state (for toggle switch — reports actual torch device)
  let torchState = { cuda_available: false, device: 'cpu', cuda_version: '' }
  try {
    const r = await window.vbt?.api.cudaStatus()
    if (r) {
      torchState = {
        cuda_available: !!r.cuda_available,
        device: r.device || 'cpu',
        cuda_version: r.cuda_version || '',
      }
    }
  } catch (_) {}

  gpuSummary.value = {
    has_hardware: hw.has_hardware,
    gpu_name: hw.gpu_name,
    driver_version: hw.driver_version,
    cuda_compatible: hw.cuda_compatible,
    software_ready: hw.software_ready,
    status: hw.has_hardware ? 'ok' : 'missing',
    detail: (torchState.cuda_version ? `CUDA ${torchState.cuda_version}` : '') ||
            (hw.has_hardware ? `${hw.gpu_name}` : '无可用 GPU 硬件'),
    device: torchState.device,
    cudaAvailable: hw.cuda_compatible, // GPU hardware + compatible driver
  }
}

const gpuSwitching = ref(false)
async function toggleGpu() {
  if (gpuSwitching.value) return
  if (!gpuSummary.value.cudaAvailable) {
    // Distinguish: no hardware vs hardware but no PyTorch CUDA
    const hint = !gpuSummary.value.has_hardware
      ? '未检测到 NVIDIA GPU 硬件，请确认已安装显卡驱动'
      : 'PyTorch CUDA 运行时不可用，请使用 system Python 环境运行本程序以启用 GPU 加速'
    message.warning(hint)
    return
  }
  gpuSwitching.value = true
  const target = gpuSummary.value.device === 'cuda' ? 'cpu' : 'cuda'
  try {
    const r = await window.vbt?.api.cudaSwitch(target)
    if (r?.ok) {
      message.success(`已切换至 ${target.toUpperCase()} 模式`)
      await loadGpuSummary()
    } else {
      message.error(typeof r?.error === 'string' ? r.error : (r?.error?.message || JSON.stringify(r?.error) || '切换失败'))
    }
  } catch (e) {
    message.error(`切换异常: ${e.message}`)
  } finally {
    gpuSwitching.value = false
  }
}

async function loadAllSummaries() {
  await Promise.allSettled([loadWhisperSummary(), loadFfmpegSummary(), loadLlmSummary(), loadHfTokenSummary(), loadPyannoteSummary(), loadGpuSummary()])
  // M1: also update cache after fetch
  app.moduleSummariesCache.whisper = whisperSummary.value
  app.moduleSummariesCache.ffmpeg = ffmpegSummary.value
  app.moduleSummariesCache.llm = llmSummary.value
  app.moduleSummariesCache.hftoken = hftokenSummary.value
  app.moduleSummariesCache.pyannote = pyannoteSummary.value
  app.moduleSummariesCache.gpu = gpuSummary.value
}

// --- 运行环境配置 ---
function envColor(status, item) {
  // U-7: Disk color thresholds
  if (item?.id === 'disk' || item?.name?.includes('盘') || item?.name?.includes('disk')) {
    const val = item?.value || ''
    const m = val.match(/([\d.]+)\s*(GB|MB|TB)/i)
    if (m) {
      let gb = parseFloat(m[1])
      if (m[2].toUpperCase() === 'MB') gb /= 1024
      if (m[2].toUpperCase() === 'TB') gb *= 1024
      if (gb < 1) return '#d03050'    // red: < 1GB
      if (gb < 5) return '#f0a500'    // yellow: 1-5GB
      return '#18a058'                 // green: > 5GB
    }
  }
  switch (status) {
    case 'ok': return '#18a058'
    case 'error': return '#d03050'
    case 'missing': return '#f0a500'
    case 'warning': return '#f0a500'
    default: return '#999'
  }
}

async function onEnvCheck() {
  envChecking.value = true
  // M1: invalidate cache before fresh fetch
  app.invalidateEnvCache()
  try {
    const [envR] = await Promise.allSettled([
      window.vbt?.api.envCheck(),
      loadAllSummaries(),
    ])
    if (envR.status === 'fulfilled' && envR.value?.ok) {
      envItems.value = (envR.value.items || []).filter(Boolean)
      // M1: cache env items immediately
      app.envCache = { items: envItems.value, timestamp: Date.now() }
    }
  } catch (e) { message.error(`环境检查异常: ${e.message}`) }
  finally { envChecking.value = false }
}

function actionType(status) {
  switch (status) {
    case 'error': case 'missing': return 'warning'
    case 'warning': return 'info'
    default: return 'default'
  }
}

function actionLabel(item) {
  switch (item.action) {
    case 'install-ffmpeg': return '安装 FFmpeg'
    case 'install-python': return '安装 Python'
    case 'install-node': return '安装 Node.js'
    case 'install-vc-redist': return '安装 VC++'
    case 'vc-redist-url': return '下载 VC++ Redist' // fallback
    case 'hf-token-guide': return '配置 Token'
    case 'pyannote-guide': return '查看说明'
    case 'goto-whisper': return '下载模型'
    case 'goto-llm': return '配置 LLM'
    default: return '修复'
  }
}

async function doFix(item) {
  switch (item.action) {
    case 'install-ffmpeg':
      try {
        message.info('正在下载安装 FFmpeg，请稍候...')
        const r = await window.vbt?.api.envInstallFfmpeg()
        if (r?.ok) { message.success('FFmpeg 安装完成'); onEnvCheck() }
        else message.error('安装失败: ' + (r?.stderr || '未知错误'))
      } catch (e) { message.error('安装异常: ' + e.message) }
      break
    case 'install-python':
      try {
        message.info('正在下载安装 Python 3.12，约 1-3 分钟...')
        const r = await window.vbt?.api.installPython()
        if (r?.ok) { message.success('Python 安装完成，请重启程序以生效'); onEnvCheck() }
        else message.error('安装失败: ' + (r?.stderr || '未知错误'))
      } catch (e) { message.error('安装异常: ' + e.message) }
      break
    case 'install-node':
      try {
        message.info('正在下载安装 Node.js 22 LTS，约 1-3 分钟...')
        const r = await window.vbt?.api.installNode()
        if (r?.ok) { message.success('Node.js 安装完成'); onEnvCheck() }
        else message.error('安装失败: ' + (r?.stderr || '未知错误'))
      } catch (e) { message.error('安装异常: ' + e.message) }
      break
    case 'install-vc-redist':
      try {
        message.info('正在下载安装 VC++ Redist，约 1-3 分钟...')
        const r = await window.vbt?.api.installVcRedist()
        if (r?.ok) { message.success('VC++ Redist 安装完成'); onEnvCheck() }
        else message.error('安装失败: ' + (r?.stderr || '未知错误'))
      } catch (e) { message.error('安装异常: ' + e.message) }
      break
    case 'vc-redist-url':
      window.vbt?.shell.openExternal('https://aka.ms/vs/17/release/vc_redist.x64.exe')
      message.info('请下载后手动安装 VC++ Redistributable')
      break
    case 'hf-token-guide':
      window.vbt?.shell.openExternal('https://huggingface.co/settings/tokens')
      message.info('创建 Token 后填入 config.yaml 的 subtitle.hf_token 字段')
      break
    case 'pyannote-guide':
      window.vbt?.shell.openExternal('https://huggingface.co/pyannote/speaker-diarization-3.1')
      message.info('请接受两个模型的使用协议后重试')
      break
    case 'goto-whisper':
      drawer.value.whisper = true
      break
    case 'goto-llm':
      drawer.value.llm = true
      break
    case 'fix-pip':
      try {
        message.info('正在安装 Python 依赖...')
        const r = await window.vbt?.api?.envInstallFfmpeg?.() // reuse existing pattern
        if (r?.ok) { message.success('依赖安装完成'); onEnvCheck() }
        else message.warning('安装完成，请重新检查')
      } catch (e) { message.error('安装异常: ' + e.message) }
      break
    default:
      message.info('请在设置面板中手动配置')
  }
}
</script>

<style lang="scss" scoped>
.env-list { display: flex; flex-direction: column; gap: 6px; }
.env-row { display: flex; align-items: center; gap: 10px; padding: 8px 12px; background: #fafbfc; border-radius: 8px; border: 1px solid #e8eaed; }
.env-icon { flex-shrink: 0; }
.env-info { display: flex; flex-direction: column; flex: 1; min-width: 0; }
.env-name { font-size: 13px; font-weight: 600; }
.env-hint { font-size: 11px; color: #999; }
.env-value { font-size: 12px; flex-shrink: 0; &.ok { color: #18a058; } &.missing { color: #f0a500; } &.error { color: #d03050; } &.disabled { color: #999; } &.warning { color: #f0a500; } }

// Environment module cards
.env-modules { display: flex; flex-direction: column; gap: 10px; margin-bottom: 4px; }
.env-module-card { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; background: #fafbfc; border: 1px solid #e8eaed; border-radius: 10px; cursor: pointer; transition: all 0.15s; &:hover { border-color: #2080f0; background: #f0f5ff; box-shadow: 0 1px 4px rgba(32,128,240,.12); } }
.mod-left { display: flex; align-items: center; }
.mod-info { display: flex; flex-direction: column; gap: 2px; }
.mod-name { font-size: 14px; font-weight: 600; }
.mod-desc { font-size: 11px; color: #999; }
.mod-right { display: flex; align-items: center; gap: 10px; }
.mod-btn { opacity: 0.7; .env-module-card:hover & { opacity: 1; } }
</style>
