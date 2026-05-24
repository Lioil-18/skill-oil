<template>
  <n-modal v-model:show="visible" preset="card" :closable="false" :mask-closable="false"
    style="width:680px;max-width:95vw;max-height:90vh;overflow:auto"
    title=""
  >
    <!-- Hero -->
    <div class="wizard-hero">
      <div class="wizard-logo">🎬</div>
      <h2>欢迎使用 Video Batch Toolkit</h2>
      <p class="wizard-sub">一站式视频批处理工具 · 字幕提取 · AI 文案 · 智能合并</p>
    </div>

    <n-divider />

    <!-- Step 0: System Dependencies -->
    <n-card size="small" title="🔧 0. 系统依赖检查" style="margin-bottom:12px">
      <n-space vertical :size="6">
        <n-text depth="3" style="font-size:13px">
          核心依赖状态检查，确保工具正常运行。
        </n-text>
        <div v-for="item in envItems" :key="item.id" class="wm-row">
          <div class="wm-info">
            <span class="wm-name">{{ item.name }}</span>
            <n-tag :type="item.status === 'ok' ? 'success' : 'error'" size="tiny">
              {{ item.status === 'ok' ? '✓' : '✗' }}
            </n-tag>
            <span class="wm-meta">{{ item.value }}</span>
          </div>
          <n-button v-if="item.action" size="tiny" secondary @click="onInstallDep(item.action)">
            安装
          </n-button>
        </div>
        <n-empty v-if="envItems.length === 0" description="正在检查..." style="padding:8px" />
      </n-space>
    </n-card>

    <!-- Step 1: Whisper Model (mandatory) -->
    <n-card size="small" title="📦 1. 下载 Whisper 语音识别模型" style="margin-bottom:12px">
      <n-space vertical :size="10">
        <n-text depth="3" style="font-size:13px">
          字幕提取需要 Whisper 模型。推荐下载 <b>turbo</b>（速度快、准确率高）。
        </n-text>
        <div v-for="m in sortedModels" :key="m.name" class="wm-row">
          <div class="wm-info">
            <span class="wm-name">{{ m.label || m.name }}</span>
            <n-tag v-if="m.is_builtin" type="warning" size="tiny">内置</n-tag>
            <n-tag v-if="m.is_downloaded" type="success" size="tiny">已下载</n-tag>
            <span class="wm-meta">{{ formatSize(m.size_mb) }} · VRAM ~{{ m.vram_gb }}GB</span>
            <span class="wm-desc">{{ modelDetailDescriptions[m.name] || '' }}</span>
          </div>
          <n-space :size="6">
            <n-progress v-if="downloadingId === m.name" type="line" :percentage="downloadProgress" style="width:70px" />
            <n-button v-if="!m.is_downloaded" size="small" type="primary" secondary
              :loading="downloadingId === m.name" @click="onDownload(m.name)">
              下载
            </n-button>
            <n-tag v-else type="success" size="small">✓</n-tag>
          </n-space>
        </div>
        <n-empty v-if="models.length === 0" description="正在加载模型列表..." style="padding:10px" />
      </n-space>
    </n-card>

    <!-- Step 2: HF Token -->
    <n-card size="small" title="🔑 2. HuggingFace Token（可选）" style="margin-bottom:12px">
      <n-space vertical :size="8">
        <n-text depth="3" style="font-size:13px">
          pyannote.audio 说话人识别需要 HF Token。暂不配置也可以跳过。
        </n-text>
        <n-input v-model:value="hfToken" type="password" show-password-on="click"
          placeholder="hf_xxxxxxxxxxxxxxxxxxxxx" :disabled="hfTesting" />
        <n-space>
          <n-button size="small" secondary @click="onTestHf" :loading="hfTesting" :disabled="!hfToken.trim()">
            验证
          </n-button>
          <n-button size="small" quaternary @click="onGetToken">获取 Token →</n-button>
        </n-space>
        <n-alert v-if="hfResult" :type="hfResult.ok ? 'success' : 'error'" style="margin-top:4px">
          <template #header>{{ hfResult.ok ? '✅ Token 有效' : '❌ ' + hfResult.error }}</template>
          <n-text v-if="!hfResult.ok && hfResult.solution" depth="3" style="font-size:11px">💡 {{ hfResult.solution }}</n-text>
        </n-alert>
        <!-- Agreement status (shown after successful verify) -->
        <n-alert v-if="hfResult?.ok && hfResult?.agreements" type="warning" :show-icon="false" style="margin-top:4px">
          <template #header>📋 pyannote 模型协议</template>
          <n-space vertical :size="2">
            <n-text v-for="(accepted, modelId) in hfResult.agreements" :key="modelId" :type="accepted ? 'success' : 'error'" style="font-size:11px">
              {{ accepted ? '✅' : '❌' }} {{ modelId }}
            </n-text>
          </n-space>
          <n-button v-if="Object.values(hfResult.agreements).some(v => v === false)" size="tiny" type="warning" secondary style="margin-top:4px" @click="onOpenAgreements">
            查看接受协议步骤
          </n-button>
        </n-alert>
      </n-space>
    </n-card>

    <!-- Step 3: LLM -->
    <n-card size="small" title="🤖 3. LLM 配置（可选）" style="margin-bottom:12px">
      <n-space vertical :size="8">
        <n-text depth="3" style="font-size:13px">
          用于 AI 文案润色和智能排序。不配置则使用默认算法。
        </n-text>
        <n-input-group>
          <n-select v-model:value="llmProvider" :options="llmProviders" placeholder="提供商" style="width:140px" />
          <n-input v-model:value="llmApiKey" type="password" show-password-on="click" placeholder="API Key" />
        </n-input-group>
        <n-input v-model:value="llmModel" placeholder="模型名（如 gpt-4o-mini）" style="max-width:300px" />
      </n-space>
    </n-card>

    <!-- Actions -->
    <n-divider />
    <n-space justify="end" :size="12">
      <n-button size="large" quaternary @click="onSkip">跳过，稍后配置</n-button>
      <n-button size="large" type="primary" @click="onDone" :loading="saving">
        完成设置 🚀
      </n-button>
    </n-space>
  </n-modal>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import {
  NModal, NCard, NButton, NSpace, NTag, NInput, NInputGroup, NSelect,
  NProgress, NDivider, NAlert, NEmpty, NText, useMessage
} from 'naive-ui'

const emit = defineEmits(['done'])
const message = useMessage()

const visible = ref(true)
const saving = ref(false)

// ── Whisper models ──
const models = ref([])
const downloadingId = ref(null)
const downloadProgress = ref(0)
let progressTimer = null

const modelOrder = ['tiny', 'base', 'small', 'medium', 'turbo', 'large-v3']
const sortedModels = computed(() => [...models.value].sort((a, b) => {
  return modelOrder.indexOf(a.name) - modelOrder.indexOf(b.name)
}))

const modelDetailDescriptions = {
  tiny: '极速轻量，适合短音频、低配设备',
  base: '基本精度，资源消耗低',
  small: '平衡之选，日常使用',
  medium: '中文识别优秀，支持长视频、嘈杂环境',
  turbo: '默认选项，长视频批量处理，兼顾速度与质量',
  'large-v3': '准确率天花板，支持多语言、方言、超长音频',
}

function formatSize(mb) { return mb >= 1000 ? `${(mb / 1000).toFixed(1)}GB` : `${mb}MB` }

// ── System Dependencies ──
const envItems = ref([])
const installingDep = ref(null)

async function loadEnvCheck() {
  try {
    const r = await window.vbt?.api?.envCheck?.()
    if (r?.ok) {
      envItems.value = (r.items || []).filter(i => ['python', 'ffmpeg'].includes(i.id))
    }
  } catch { /* silent */ }
}

const installActionMap = {
  'install-ffmpeg': 'installFfmpeg',
  'install-python': 'installPython',
  'install-node': 'installNode',
  'install-vc-redist': 'installVcRedist',
}

async function onInstallDep(action) {
  const method = installActionMap[action]
  if (!method) return
  installingDep.value = action
  try {
    await window.vbt?.api?.[method]?.()
    await new Promise(r => setTimeout(r, 2000))
    await loadEnvCheck()
  } catch { /* silent */ }
  finally { installingDep.value = null }
}

async function loadModels() {
  try {
    const r = await window.vbt?.api.whisperModels()
    if (r?.ok) models.value = r.models || []
  } catch { /* silent */ }
}

async function onDownload(name) {
  downloadingId.value = name
  downloadProgress.value = 0
  try {
    const r = await window.vbt?.api.whisperDownload(name)
    if (!r?.ok) { message.error(r?.error || '下载失败'); return }
    pollProgress()
  } catch (e) { message.error('下载异常: ' + e.message) }
}

function pollProgress() {
  if (progressTimer) clearInterval(progressTimer)
  progressTimer = setInterval(async () => {
    try {
      const r = await window.vbt?.api.whisperProgress()
      if (r?.ok) {
        downloadProgress.value = Math.min(r.progress || 0, 100)
        if (r.progress >= 100) {
          clearInterval(progressTimer)
          progressTimer = null
          downloadingId.value = null
          downloadProgress.value = 0
          await loadModels()
        }
      }
    } catch { /* ignore */ }
  }, 500)
}

// ── HF Token ──
const hfToken = ref('')
const hfTesting = ref(false)
const hfResult = ref(null)

async function onTestHf() {
  if (!hfToken.value.trim()) return
  hfTesting.value = true
  hfResult.value = null
  try {
    const r = await window.vbt?.api?.configTestHf?.({ token: hfToken.value.trim() })
    hfResult.value = r
  } catch (e) { hfResult.value = { ok: false, error: e.message } }
  finally { hfTesting.value = false }
}

function onGetToken() {
  window.vbt?.shell?.openExternal('https://huggingface.co/settings/tokens')
}

function onOpenAgreements() {
  window.vbt?.shell?.openExternal('https://huggingface.co/pyannote/speaker-diarization-3.1')
  window.vbt?.shell?.openExternal('https://huggingface.co/pyannote/segmentation-3.0')
}

// ── LLM ──
const llmProvider = ref('')
const llmApiKey = ref('')
const llmModel = ref('')
const llmProviders = [
  { label: 'OpenAI', value: 'openai' },
  { label: 'DeepSeek', value: 'deepseek' },
  { label: 'Custom', value: 'custom' },
]

// ── Actions ──
async function onSkip() {
  // Mark wizard as seen
  try { await window.vbt?.api?.configUpdate?.({ wizard_seen: true }) } catch {}
  visible.value = false
  emit('done')
}

async function onDone() {
  saving.value = true
  try {
    // Save HF token if verified
    if (hfResult.value?.ok && hfToken.value.trim()) {
      await window.vbt?.api?.configUpdate?.({ subtitle: { hf_token: hfToken.value.trim() } })
    } else if (hfToken.value.trim() && !hfResult.value) {
      // Not verified, still save token
      await window.vbt?.api?.configUpdate?.({ subtitle: { hf_token: hfToken.value.trim() } })
    }
    // Save LLM if configured
    if (llmProvider.value && llmApiKey.value.trim()) {
      const llmCfg = { provider: llmProvider.value, api_key: llmApiKey.value.trim() }
      if (llmModel.value.trim()) llmCfg.model = llmModel.value.trim()
      await window.vbt?.api?.configUpdate?.({ llm: llmCfg })
      // Also save to localStorage for backward compat
      try {
        const app = (await import('../stores/app.js')).useAppStore()
        app.llmConfig.provider = llmProvider.value
        app.llmConfig.apiKey = llmApiKey.value.trim()
        if (llmModel.value.trim()) app.llmConfig.model = llmModel.value.trim()
        await app.persistLlmConfig?.()
      } catch {}
    }
    // Mark wizard as seen
    await window.vbt?.api?.configUpdate?.({ wizard_seen: true })
    message.success('设置完成！')
  } catch (e) { message.error('保存失败: ' + e.message) }
  finally { saving.value = false; visible.value = false; emit('done') }
}

// ── Lifecycle ──
onMounted(() => { loadEnvCheck(); loadModels() })
onBeforeUnmount(() => { if (progressTimer) { clearInterval(progressTimer); progressTimer = null } })
</script>

<style scoped>
.wizard-hero { text-align: center; padding: 16px 0 8px; }
.wizard-logo { font-size: 56px; margin-bottom: 8px; }
.wizard-hero h2 { margin: 0 0 4px; font-size: 22px; color: #333; }
.wizard-sub { margin: 0; color: #999; font-size: 14px; }
.wm-row { display: flex; align-items: center; justify-content: space-between; padding: 6px 0; border-bottom: 1px solid #f5f5f5; }
.wm-row:last-child { border-bottom: none; }
.wm-info { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; flex: 1; min-width: 0; }
.wm-name { font-weight: 600; font-size: 14px; color: #333; }
.wm-meta { font-size: 12px; color: #999; }
.wm-desc { font-size: 11px; color: #bbb; width: 100%; }
</style>